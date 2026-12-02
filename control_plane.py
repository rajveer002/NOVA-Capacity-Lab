"""Durable single-host job control plane. Metadata only; never executes payloads."""
from __future__ import annotations
import math
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL,
 required_vram INTEGER NOT NULL CHECK(required_vram>0),
 priority INTEGER NOT NULL, max_attempts INTEGER NOT NULL CHECK(max_attempts>0),
 attempts INTEGER NOT NULL DEFAULT 0,
 state TEXT NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','leased','succeeded','failed')),
 owner TEXT, token TEXT, lease_until REAL, created REAL NOT NULL,
 CHECK((state='leased' AND owner IS NOT NULL AND token IS NOT NULL AND lease_until IS NOT NULL)
 OR (state<>'leased' AND owner IS NULL AND token IS NULL AND lease_until IS NULL))
);
CREATE INDEX IF NOT EXISTS claim_idx ON jobs(state,priority DESC,created,id);
CREATE INDEX IF NOT EXISTS expiry_idx ON jobs(lease_until) WHERE state='leased';
CREATE UNIQUE INDEX IF NOT EXISTS one_active_lease_per_worker ON jobs(owner) WHERE state='leased';
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id),
 kind TEXT NOT NULL, at REAL NOT NULL, detail TEXT NOT NULL DEFAULT ''
);
"""

class Queue:
    def __init__(self, path: str | Path, clock=time.time):
        self.path = str(Path(path).resolve())
        if str(path) in ('', ':memory:'):
            raise ValueError('Queue requires a persistent database file')
        self.clock = clock
        with self.connection() as db:
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() != "wal":
                raise RuntimeError("WAL mode unavailable")
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def _now(self):
        now=self.clock()
        if type(now) not in (int,float) or not math.isfinite(now) or now < 0:
            raise ValueError('clock must return finite nonnegative seconds')
        return now

    @staticmethod
    def _ttl(ttl):
        if type(ttl) not in (int,float) or not math.isfinite(ttl) or not 0 < ttl <= 86400:
            raise ValueError('lease duration must be >0 and <=86400 seconds')

    def event(self, db, job_id, kind, now, detail=""):
        db.execute("INSERT INTO events(job_id,kind,at,detail) VALUES(?,?,?,?)",
                   (job_id,kind,now,detail))

    def submit(self, request_key: str, required_vram: int, priority=0, max_attempts=3):
        if not isinstance(request_key,str) or not request_key.strip() or len(request_key)>512:
            raise ValueError("request key required")
        if any(type(x) is not int for x in (required_vram,priority,max_attempts)) or not 1 <= required_vram <= 2**31-1 or not 1 <= max_attempts <= 2**31-1 or not -2**31 <= priority <= 2**31-1:
            raise ValueError("invalid job parameters")
        with self.transaction() as db:
            now=self._now()
            old=db.execute("SELECT * FROM jobs WHERE request_key=?",(request_key,)).fetchone()
            if old:
                if (old["required_vram"],old["priority"],old["max_attempts"]) != (required_vram,priority,max_attempts):
                    raise ValueError("idempotency key reused with different parameters")
                return old["id"]
            job_id=uuid.uuid4().hex
            db.execute("INSERT INTO jobs(id,request_key,required_vram,priority,max_attempts,created) VALUES(?,?,?,?,?,?)",
                       (job_id,request_key,required_vram,priority,max_attempts,now))
            self.event(db,job_id,"submitted",now)
            return job_id

    def _reap(self,db,now):
        expired=db.execute("SELECT * FROM jobs WHERE state='leased' AND lease_until<=? ORDER BY id",(now,)).fetchall()
        for j in expired:
            state="failed" if j["attempts"]>=j["max_attempts"] else "queued"
            db.execute("UPDATE jobs SET state=?,owner=NULL,token=NULL,lease_until=NULL WHERE id=?",(state,j["id"]))
            self.event(db,j["id"],"lease_expired",now,state)
        return len(expired)

    def reap(self):
        with self.transaction() as db:
            return self._reap(db,self._now())

    def claim(self, worker: str, vram: int, ttl: float=30):
        self._ttl(ttl)
        if not isinstance(worker,str) or not worker.strip() or len(worker)>256 or type(vram) is not int or not 1 <= vram <= 2**31-1:
            raise ValueError("invalid worker or VRAM")
        with self.transaction() as db:
            now=self._now()
            self._reap(db,now)
            if db.execute("SELECT 1 FROM jobs WHERE state='leased' AND owner=?",(worker,)).fetchone():
                return None
            job=db.execute("SELECT * FROM jobs WHERE state='queued' AND required_vram<=? ORDER BY priority DESC,created,rowid LIMIT 1",(vram,)).fetchone()
            if not job:
                return None
            token=uuid.uuid4().hex
            db.execute("UPDATE jobs SET state='leased',owner=?,token=?,lease_until=?,attempts=attempts+1 WHERE id=?",
                       (worker,token,now+ttl,job["id"]))
            self.event(db,job["id"],"claimed",now,worker)
            return dict(db.execute("SELECT * FROM jobs WHERE id=?",(job["id"],)).fetchone())

    def heartbeat(self,job_id,token,ttl=30):
        self._ttl(ttl)
        with self.transaction() as db:
            now=self._now()
            self._reap(db,now)
            result=db.execute("UPDATE jobs SET lease_until=MAX(lease_until,?) WHERE id=? AND state='leased' AND token=?",(now+ttl,job_id,token))
            return result.rowcount==1

    def finish(self,job_id,token,success: bool):
        if type(success) is not bool:
            raise ValueError("success must be a bool")
        with self.transaction() as db:
            now=self._now()
            self._reap(db,now)
            job=db.execute("SELECT * FROM jobs WHERE id=? AND token=? AND state='leased'",(job_id,token)).fetchone()
            if not job:
                return False
            state="succeeded" if success else ("failed" if job["attempts"]>=job["max_attempts"] else "queued")
            db.execute("UPDATE jobs SET state=?,owner=NULL,token=NULL,lease_until=NULL WHERE id=?",(state,job_id))
            self.event(db,job_id,"completed" if success else "attempt_failed",now,state)
            return True

    def snapshot(self):
        with self.connection() as db:
            db.execute("BEGIN")
            jobs=[dict(r) for r in db.execute("SELECT id,request_key,required_vram,priority,max_attempts,attempts,state,owner,lease_until,created FROM jobs ORDER BY created,rowid")]
            events=[dict(r) for r in db.execute("SELECT * FROM events ORDER BY seq")]
            return {"jobs":jobs,"events":events}
