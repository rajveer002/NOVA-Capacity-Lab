"""Generate a self-contained offline HTML report for an experiment."""
import argparse
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parent
KEYS=("completed","rejected_vram","deadline_misses","mean_wait_minutes",
      "p95_wait_minutes","makespan_minutes","fleet_utilization_pct",
      "active_energy_kwh","modeled_cost_usd")

def validate(bench,recovery):
    if not isinstance(bench,dict) or not bench:
        raise ValueError("benchmark must contain at least one experiment")
    for name,experiment in bench.items():
        if not isinstance(experiment,dict) or set(experiment)!={"fifo","deadline"}:
            raise ValueError(f"{name}: expected fifo and deadline policies")
        for policy,metrics in experiment.items():
            for key in KEYS:
                n=metrics.get(key)
                if type(n) not in (int,float) or not math.isfinite(n) or n<0:
                    raise ValueError(f"{name}/{policy}: invalid {key}")
            if metrics["fleet_utilization_pct"]>100 or metrics["deadline_misses"]>metrics["completed"]:
                raise ValueError(f"{name}/{policy}: inconsistent metrics")
        for key in ("completed","rejected_vram"):
            if experiment["fifo"][key]!=experiment["deadline"][key]:
                raise ValueError(f"{name}: policies must account for same workload")
    if not isinstance(recovery,dict) or any(type(recovery.get(k)) is not bool for k in
        ("stale_completion_rejected","recovered_job_completed")):
        raise ValueError("invalid recovery flags")
    ids={j["id"] for j in recovery["jobs"]}
    if any(e["job_id"] not in ids for e in recovery["events"]):
        raise ValueError("recovery event references unknown job")

def generate(benchmark=ROOT/"benchmark.json", recovery=ROOT/"recovery-demo.json", output=ROOT/"docs"/"index.html"):
    data={"bench":json.loads(Path(benchmark).read_text(encoding="utf-8")),
          "recovery":json.loads(Path(recovery).read_text(encoding="utf-8"))}
    validate(data["bench"],data["recovery"])
    encoded=json.dumps(data,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    template=(ROOT/"dashboard.template.html").read_text(encoding="utf-8")
    if template.count("__DATA__")!=1: raise ValueError("Invalid template")
    dest=Path(output)
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(template.replace("__DATA__",encoded),encoding="utf-8")
    return dest

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark",type=Path,default=ROOT/"benchmark.json")
    parser.add_argument("--recovery",type=Path,default=ROOT/"recovery-demo.json")
    parser.add_argument("--output",type=Path,default=ROOT/"docs"/"index.html")
    args=parser.parse_args()
    try:
        print(generate(args.benchmark,args.recovery,args.output))
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as exc:
        parser.error(str(exc))
