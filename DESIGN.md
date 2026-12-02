# Design notes

## Policies
FIFO uses arrival order and smallest suitable idle GPU. If the head cannot fit, it blocks later work. Deadline-aware policy sorts by estimated slack using the fastest feasible GPU. It considers deadline tardiness, modeled run cost, VRAM fit and duration in that order, and allows later jobs to use otherwise idle resources. Neither policy is optimal; comparisons should expose trade-offs rather than assume the second wins every metric.

## Units and model
Time is in minutes; throughput is work units per minute. Energy includes active GPU watts only. Cost uses hypothetical dollar-per-hour rates. Idle consumption, CPU, networking, cooling, startup latency, actual device benchmarks and failures are excluded. Fleet utilization is busy GPU-minutes divided by GPU count times elapsed simulation time. Rejected jobs are counted separately from completed jobs missing deadlines.

## Invariants
Every input job is completed or rejected exactly once. No job starts before arrival, exceeds assigned VRAM or overlaps another job on the same GPU. Inputs and seeded workload generation are deterministic.

## Next experiments
Trace-driven arrivals, preemption/checkpoint overhead, multi-GPU placement, per-tenant fairness, failure events and measured GPU profiles. Real deployments would also need isolation, authorization, billing integrity and licensing review.

## Interview prompts
Why does strict FIFO block small jobs? When does a slack-based heuristic fail? How could a heap reduce event scheduling complexity? Why is active energy not total facility energy? How would you validate the model against real traces?
