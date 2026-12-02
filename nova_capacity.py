"""Deterministic GPU fleet scheduling simulator (standard library only)."""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter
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
    if any(g.vram <= 0 or g.speed <= 0 or g.watts < 0 or g.hourly_cost < 0 for g in fleet):
        raise ValueError("Invalid GPU")
    if len({j.id for j in jobs}) != len(jobs) or any(j.arrival < 0 or j.work <= 0 or j.vram <= 0 or j.deadline < j.arrival for j in jobs):
        raise ValueError("Invalid jobs")
    rejected = [j for j in jobs if not any(g.vram >= j.vram for g in fleet)]
    incoming = sorted((j for j in jobs if j not in rejected),key=lambda j:(j.arrival,j.id))
    pending = []
    allocations = []
    free_at = {g.name:0.0 for g in fleet}
    now = 0.0
    while incoming or pending:
        while incoming and incoming[0].arrival <= now:
            pending.append(incoming.pop(0))
        idle = [g for g in fleet if free_at[g.name] <= now]
        if policy == "deadline":
            ordered = sorted(pending,key=lambda j:(j.deadline-now-j.work/max(g.speed for g in fleet if g.vram>=j.vram),j.arrival,j.id))
        else:
            ordered = pending[:]
        for j in ordered:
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
    args=parser.parse_args()
    if args.jobs < 1 or args.seeds < 1:
        parser.error("jobs and seeds must be positive")
    result={str(seed):benchmark(seed,args.jobs) for seed in range(args.seed,args.seed+args.seeds)}
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
