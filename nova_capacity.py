"""Deterministic GPU fleet scheduling simulator (standard library only)."""
from __future__ import annotations
from dataclasses import dataclass
from collections import deque
from pathlib import Path
import math
import argparse
import json
import random
import statistics

@dataclass(frozen=True)
class GPU:
    name: str
    vram: int
    speed: float
    watts: int
    hourly_cost: float

@dataclass(frozen=True)
class Job:
    id: int
    arrival: int
    work: int
    vram: int
    deadline: int

@dataclass(frozen=True)
class Allocation:
    job: Job
    gpu: GPU
    start: float
    finish: float

FLEET = (GPU("edge-12",12,1,180,0.20), GPU("worker-24",24,2,350,0.45),
         GPU("worker-48",48,3,450,0.85))

def workload(seed: int, count: int = 100) -> list[Job]:
    if type(count) is not int or count < 0:
        raise ValueError('count must be a nonnegative integer')
    rng = random.Random(seed)
    t = 0
    jobs = []
    for i in range(count):
        t += rng.randint(0, 12)
        work = rng.randint(10, 95)
        vram = rng.choice((8,12,16,24,32,48,64))
        jobs.append(Job(i,t,work,vram,t+rng.randint(20,100)))
    return jobs

def schedule(jobs: list[Job], fleet: tuple[GPU,...], policy: str) -> tuple[list[Allocation],list[Job]]:
    """Non-preemptive event simulation; no real GPU is allocated."""
    if policy not in ("fifo","deadline"):
        raise ValueError("Unknown scheduling policy")
    if not fleet or len({g.name for g in fleet}) != len(fleet):
        raise ValueError("Fleet must contain uniquely named GPUs")
    if any(not isinstance(g.name, str) or not g.name.strip() or type(g.vram) is not int or g.vram <= 0 or not all(type(v) in (int, float) and math.isfinite(v) for v in (g.speed, g.watts, g.hourly_cost)) or g.speed <= 0 or g.watts < 0 or g.hourly_cost < 0 for g in fleet):
        raise ValueError("Invalid GPU")
    if len({j.id for j in jobs}) != len(jobs) or any(any(type(v) is not int for v in (j.id,j.arrival,j.work,j.vram,j.deadline)) or j.arrival < 0 or j.work <= 0 or j.vram <= 0 or j.deadline < j.arrival for j in jobs):
        raise ValueError("Invalid jobs")
    fastest = {v: max((g.speed for g in fleet if g.vram >= v), default=0) for v in {j.vram for j in jobs}}
    rejected = [j for j in jobs if not fastest[j.vram]]
    incoming = deque(sorted((j for j in jobs if fastest[j.vram]),key=lambda j:(j.arrival,j.id)))
    pending = []
    allocations = []
    free_at = {g.name:0.0 for g in fleet}
    now = 0.0
    while incoming or pending:
        while incoming and incoming[0].arrival <= now:
            pending.append(incoming.popleft())
        idle = [g for g in fleet if free_at[g.name] <= now]
        if not idle:
            ordered = []
        elif policy == "deadline":
            ordered = sorted(pending,key=lambda j:(j.deadline-now-j.work/fastest[j.vram],j.arrival,j.id))
        else:
            ordered = pending[:]
        for j in ordered:
            if not idle:
                break
            eligible = [g for g in idle if g.vram >= j.vram]
            if not eligible:
                if policy == "fifo":
                    break
                continue
            if policy == "fifo":
                g = min(eligible,key=lambda g:(g.vram,g.name))
            else:
                def score(g):
                    duration = j.work/g.speed
                    return (max(0,now+duration-j.deadline),duration*g.hourly_cost,
                            g.vram-j.vram,duration,g.name)
                g = min(eligible,key=score)
            finish = now+j.work/g.speed
            allocations.append(Allocation(j,g,now,finish))
            free_at[g.name] = finish
            idle.remove(g)
            pending.remove(j)
        events = ([incoming[0].arrival] if incoming else []) + [t for t in free_at.values() if t > now]
        if incoming or pending:
            if not events:
                raise RuntimeError("Scheduler made no progress")
            now = min(events)
    return allocations,rejected

def metrics(allocations: list[Allocation], rejected: list[Job], fleet: tuple[GPU,...]) -> dict:
    waits = sorted(a.start-a.job.arrival for a in allocations)
    horizon = max((a.finish for a in allocations),default=0)
    busy = sum(a.finish-a.start for a in allocations)
    return {
        "completed":len(allocations),"rejected_vram":len(rejected),
        "deadline_misses":sum(a.finish>a.job.deadline for a in allocations),
        "mean_wait_minutes":round(statistics.mean(waits),2) if waits else 0,
        "p95_wait_minutes":round(waits[(95*len(waits)+99)//100-1],2) if waits else 0,
        "makespan_minutes":round(horizon,2),
        "fleet_utilization_pct":round(100*busy/(horizon*len(fleet)),2) if horizon else 0,
        "active_energy_kwh":round(sum((a.finish-a.start)/60*a.gpu.watts/1000 for a in allocations),3),
        "modeled_cost_usd":round(sum((a.finish-a.start)/60*a.gpu.hourly_cost for a in allocations),3)
    }

def benchmark(seed: int, count: int) -> dict:
    jobs = workload(seed,count)
    return {p:metrics(*schedule(jobs,FLEET,p),FLEET) for p in ("fifo","deadline")}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--jobs",type=int,default=300)
    parser.add_argument("--seeds",type=int,default=1)
    parser.add_argument("--scenario",type=Path,help="JSON file with fleet and jobs arrays; replaces seeded workloads")
    parser.add_argument("--output",type=Path,help="write JSON report to this path")
    args=parser.parse_args()
    if args.jobs < 1 or args.seeds < 1:
        parser.error("jobs and seeds must be positive")
    try:
        if args.scenario:
            scenario=json.loads(args.scenario.read_text(encoding='utf-8'))
            fleet=tuple(GPU(**g) for g in scenario['fleet'])
            jobs=[Job(**j) for j in scenario['jobs']]
            result={'scenario':{p:metrics(*schedule(jobs,fleet,p),fleet) for p in ('fifo','deadline')}}
        else:
            result={str(seed):benchmark(seed,args.jobs) for seed in range(args.seed,args.seed+args.seeds)}
        report=json.dumps(result,indent=2,allow_nan=False)+'\n'
        if args.output:
            args.output.write_text(report,encoding='utf-8')
        else:
            print(report,end='')
    except (ValueError,TypeError,KeyError,OSError,OverflowError) as exc:
        parser.error(str(exc))

if __name__=="__main__":
    main()
