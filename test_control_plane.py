import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from control_plane import Queue

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"queue.db"
        self.now=100
        self.q=Queue(self.path,lambda:self.now)
    def test_idempotency(self):
        self.assertEqual(self.q.submit("same",8),self.q.submit("same",8))
        with self.assertRaises(ValueError): self.q.submit("same",16)
        self.assertEqual(len(self.q.snapshot()["jobs"]),1)
    def test_priority_and_vram(self):
        self.q.submit("large",48,priority=100)
        target=self.q.submit("small",8,priority=10)
        self.q.submit("low",8)
        self.assertEqual(self.q.claim("w",12)["id"],target)
        self.assertIsNone(self.q.claim("w",12))
    def test_lease_expiry_fences_old_token(self):
        jid=self.q.submit("a",8)
        a=self.q.claim("w1",8,5)
        self.now+=5
        b=self.q.claim("w2",8,5)
        self.assertEqual(b["id"],jid)
        self.assertNotEqual(a["token"],b["token"])
        self.assertFalse(self.q.finish(jid,a["token"],True))
        self.assertTrue(self.q.finish(jid,b["token"],True))
        self.assertEqual(self.q.snapshot()["jobs"][0]["state"],"succeeded")
    def test_retry_exhaustion(self):
        jid=self.q.submit("a",8,max_attempts=2)
        a=self.q.claim("w",8,1)
        self.assertTrue(self.q.finish(jid,a["token"],False))
        self.q.claim("w",8,1)
        self.now+=1
        self.assertEqual(self.q.reap(),1)
        self.assertIsNone(self.q.claim("w",8))
        self.assertEqual(self.q.snapshot()["jobs"][0]["state"],"failed")
    def test_heartbeat(self):
        jid=self.q.submit("a",8)
        a=self.q.claim("w",8,5)
        self.now+=4
        self.assertTrue(self.q.heartbeat(jid,a["token"],10))
        self.now+=2
        self.assertEqual(self.q.reap(),0)
        self.assertFalse(self.q.heartbeat(jid,"bad",10))
        self.now+=8
        self.assertFalse(self.q.heartbeat(jid,a["token"],10))
    def test_restart_persistence(self):
        jid=self.q.submit("a",8)
        a=self.q.claim("w",8)
        other=Queue(self.path,lambda:self.now)
        self.assertTrue(other.finish(jid,a["token"],True))
        self.assertEqual([e["kind"] for e in other.snapshot()["events"]],["submitted","claimed","completed"])
    def test_concurrent_claims(self):
        for i in range(40): self.q.submit(str(i),8)
        def claim(i): return self.q.claim("worker"+str(i),8)
        with ThreadPoolExecutor(max_workers=12) as ex:
            results=list(ex.map(claim,range(60)))
        ids=[r["id"] for r in results if r]
        self.assertEqual(len(ids),40)
        self.assertEqual(len(set(ids)),40)
    def test_concurrent_idempotency(self):
        with ThreadPoolExecutor(max_workers=8) as ex:
            ids=list(ex.map(lambda _:self.q.submit("same",8),range(32)))
        self.assertEqual(len(set(ids)),1)
        self.assertEqual(len(self.q.snapshot()["events"]),1)
    def test_no_token_in_snapshot(self):
        self.q.submit("a",8)
        self.q.claim("w",8)
        self.assertNotIn("token",self.q.snapshot()["jobs"][0])
    def test_invalid(self):
        with self.assertRaises(ValueError): self.q.submit("",8)
        with self.assertRaises(ValueError): self.q.submit("a",0)
        with self.assertRaises(ValueError): self.q.claim("w",8,float("nan"))

if __name__=="__main__":
    unittest.main()
