import unittest
from nova_capacity import GPU, Job, FLEET, workload, schedule, metrics, benchmark

class SchedulerTests(unittest.TestCase):
    def test_invariants_many_seeds(self):
        for seed in range(15):
            jobs=workload(seed,200)
            for policy in ("fifo","deadline"):
                allocations,rejected=schedule(jobs,FLEET,policy)
                self.assertCountEqual([a.job.id for a in allocations]+[j.id for j in rejected],[j.id for j in jobs])
                for a in allocations:
                    self.assertGreaterEqual(a.start,a.job.arrival)
                    self.assertGreaterEqual(a.gpu.vram,a.job.vram)
                    self.assertAlmostEqual(a.finish-a.start,a.job.work/a.gpu.speed)
                for gpu in FLEET:
                    times=sorted((a.start,a.finish) for a in allocations if a.gpu==gpu)
                    self.assertTrue(all(a[1]<=b[0] for a,b in zip(times,times[1:])))
                self.assertTrue(all(j.vram>max(g.vram for g in FLEET) for j in rejected))
                self.assertLessEqual(metrics(allocations,rejected,FLEET)["fleet_utilization_pct"],100)
    def test_deterministic(self):
        self.assertEqual(benchmark(42,100),benchmark(42,100))
    def test_empty(self):
        self.assertEqual(schedule([],FLEET,"fifo"),([],[]))
    def test_impossible(self):
        a,r=schedule([Job(1,0,20,100,100)],FLEET,"deadline")
        self.assertFalse(a)
        self.assertEqual(len(r),1)
    def test_backfill(self):
        fleet=(GPU("large",24,1,100,1),GPU("small",8,1,50,1))
        jobs=[Job(0,0,100,24,100),Job(1,1,50,24,200),Job(2,2,2,8,10)]
        a,_=schedule(jobs,fleet,"deadline")
        self.assertEqual(next(x.start for x in a if x.job.id==2),2)
        b,_=schedule(jobs,fleet,"fifo")
        self.assertEqual(next(x.start for x in b if x.job.id==2),100)
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): schedule([],(),"fifo")
        with self.assertRaises(ValueError): schedule([],FLEET,"random")
        with self.assertRaises(ValueError): schedule([Job(1,0,0,8,1)],FLEET,"fifo")
    def test_metric_math(self):
        gpu=GPU("a",8,1,100,2)
        a,r=schedule([Job(0,0,60,8,30)],(gpu,),"fifo")
        m=metrics(a,r,(gpu,))
        self.assertEqual(m["active_energy_kwh"],0.1)
        self.assertEqual(m["modeled_cost_usd"],2)
        self.assertEqual(m["deadline_misses"],1)

if __name__=="__main__":
    unittest.main()
