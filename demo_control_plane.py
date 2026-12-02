"""Reproduce a worker failure and recovery without launching any real workloads."""
import json
import tempfile
from pathlib import Path
from control_plane import Queue

def demo():
    now=[1000.]
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/"demo.db"
        q=Queue(path,lambda:now[0])
        job=q.submit("vision-inference",12,priority=5)
        q.submit("large-model",48)
        a=q.claim("worker-a",24,10)
        now[0]+=11
        q=Queue(path,lambda:now[0])
        b=q.claim("worker-b",24,10)
        stale_rejected=not q.finish(job,a["token"],True)
        completed=q.finish(job,b["token"],True)
        c=q.claim("worker-c",48)
        q.finish(c["id"],c["token"],True)
        return {"scenario":"synthetic worker loss and restart","stale_completion_rejected":stale_rejected,
                "recovered_job_completed":completed,**q.snapshot()}

if __name__=="__main__":
    print(json.dumps(demo(),indent=2))
