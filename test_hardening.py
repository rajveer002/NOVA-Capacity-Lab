"""Regression and process-level durability checks."""
import json
import os
from pathlib import Path
from contextlib import closing
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from control_plane import Queue
from nova_capacity import FLEET, GPU, Job, schedule

ROOT=Path(__file__).resolve().parent

class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/"queue.db"
        self.q=Queue(self.db,lambda:100)
    def test_equal_timestamp_fifo(self):
        ids=[self.q.submit(str(i),8) for i in range(20)]
        for i,jid in enumerate(ids):
            a=self.q.claim("w",8)
            self.assertEqual(a["id"],jid)
            self.assertTrue(self.q.finish(jid,a["token"],True))
    def test_invalid_lease_and_clock(self):
        for ttl in (True,0,-1,86401,float("nan"),float("inf"),"5"):
            with self.assertRaises(ValueError): self.q.claim("w",8,ttl)
        q=Queue(self.db,lambda:float("nan"))
        with self.assertRaises(ValueError): q.submit("a",8)
        self.assertEqual(self.q.snapshot()["jobs"],[])
    def test_db_path_and_limits(self):
        with self.assertRaises(ValueError): Queue(":memory:")
        with self.assertRaises(ValueError): self.q.submit("a",2**64)
        with self.assertRaises(ValueError): self.q.submit("a"*513,8)
    def test_worker_crash_after_committed_claim(self):
        jid=self.q.submit("crash",8)
        code="from control_plane import Queue; import os,sys; q=Queue(sys.argv[1],lambda:100); assert q.claim('lost',8,5); os._exit(77)"
        result=subprocess.run([sys.executable,"-c",code,str(self.db)],cwd=ROOT,timeout=15)
        self.assertEqual(result.returncode,77)
        fresh=Queue(self.db,lambda:106)
        a=fresh.claim("replacement",8,5)
        self.assertEqual(a["id"],jid)
        self.assertEqual(a["attempts"],2)
        self.assertTrue(fresh.finish(jid,a["token"],True))
    def test_uncommitted_crash_rolls_back(self):
        jid=self.q.submit("rollback",8)
        code="import sqlite3,os,sys; db=sqlite3.connect(sys.argv[1]); db.execute('BEGIN IMMEDIATE'); db.execute('UPDATE jobs SET priority=99'); db.execute(\"INSERT INTO events(job_id,kind,at) VALUES(?, 'uncommitted', 100)\",(sys.argv[2],)); os._exit(78)"
        result=subprocess.run([sys.executable,"-c",code,str(self.db),jid],cwd=ROOT,timeout=15)
        self.assertEqual(result.returncode,78)
        snap=self.q.snapshot()
        self.assertEqual(snap["jobs"][0]["priority"],0)
        self.assertEqual([e["kind"] for e in snap["events"]],["submitted"])
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
    def test_nonfinite_gpu_rejected(self):
        for speed in (float("nan"),float("inf"),True,0):
            with self.assertRaises(ValueError):
                schedule([Job(1,0,1,8,10)],(GPU("bad",8,speed,1,1),),"fifo")
    def test_noninteger_job_rejected(self):
        with self.assertRaises(ValueError):
            schedule([Job(1,0,1,8,10.5)],FLEET,"deadline")
    def test_custom_scenario_cli(self):
        dest=Path(self.temp.name)/"report.json"
        subprocess.run([sys.executable,"nova_capacity.py","--scenario","examples/scenario.json","--output",str(dest)],cwd=ROOT,check=True,timeout=15)
        result=json.loads(dest.read_text())["scenario"]
        for policy in ("fifo","deadline"):
            self.assertEqual(result[policy]["completed"],4)
            self.assertEqual(result[policy]["rejected_vram"],1)
    def test_benchmark_reproducible(self):
        out=subprocess.check_output([sys.executable,"nova_capacity.py","--seed","42","--jobs","300","--seeds","5"],cwd=ROOT,timeout=15)
        self.assertEqual(json.loads(out),json.loads((ROOT/"benchmark.json").read_text()))
if __name__=="__main__":
    unittest.main()
