# NOVA Capacity Lab

**Reproducible experiments in heterogeneous GPU scheduling.**

A dependency-free, discrete-event simulator exploring resource allocation for AI infrastructure. It compares strict FIFO against deadline-aware, cost-sensitive backfilling using the same synthetic workloads.

| Implemented | Design constraint |
|---|---|
| Event-driven job arrival and completion | No time-step polling |
| Heterogeneous VRAM, throughput and power | One job per simulated GPU |
| Admission checks and deterministic policy | Impossible workloads rejected |
| Deadline, p95 wait, cost and energy metrics | Synthetic estimates, not measured GPU performance |
| Automated invariant and regression tests | Reproducible seeds |

## Quick start

```bash
python -m unittest -v
python nova_capacity.py --seed 42 --jobs 300 --seeds 5
```

See [benchmark.json](benchmark.json) for raw reproducible output and [DESIGN.md](DESIGN.md) for policy details and limitations.

## Architecture

```mermaid
flowchart LR
 A[Seeded arrivals] --> B[VRAM admission]
 B --> C[Pending queue]
 C --> D[Scheduling policy]
 D --> E[Simulated GPU fleet]
 E --> F[Completion events]
 F --> C
 F --> G[Metrics]
```

## Scope and attribution

This public lab is a separate AI-assisted reference implementation prepared for the portfolio. It does not include NOVA's private source code and is not presented as independent prior professional work. The model uses synthetic arrivals, assumed throughput and active-power estimates. It is not a real GPU provisioning system, cloud service, or proof of production performance. Review the tests and assumptions before drawing conclusions.

## Experimental results

Means over five seeds (42–46), 300 jobs per seed and three simulated GPUs. Reproduce with the command above.

| Metric | FIFO | Deadline-aware |
|---|---:|---:|
| Completed jobs | 255 | 255 |
| Deadline misses | 237.6 | 232.6 |
| Mean wait (min) | 410.17 | 254.80 |
| p95 wait (min) | 813.93 | 472.73 |
| Fleet utilization (%) | 79.29 | 98.13 |
| Active GPU energy (kWh) | 36.34 | 36.85 |
| Modeled cost (USD) | 57.73 | 56.45 |

Under this deliberately overloaded synthetic workload, deadline-aware backfilling reduces waiting and improves utilization, but most admitted jobs still miss their deadlines. Energy increases slightly. This is evidence of a scheduling trade-off, not a production performance claim or guaranteed improvement.

## Reliability lab and operations dashboard

The scheduling simulator is paired with a durable SQLite job-control experiment: idempotent submission, priority/VRAM-aware claims, transactional leases, heartbeat renewal, bounded retries, stale-worker fencing and atomic audit history.

- [Control plane architecture and limitations](CONTROL_PLANE.md)
- [Recorded recovery experiment](recovery-demo.json)
- [Dashboard source](docs/index.html) — download and open locally, or use the hosted report if GitHub Pages is enabled.

```bash
python -m unittest -v
python demo_control_plane.py
python build_dashboard.py
```

The original version contained 17 test methods, including concurrent claims, idempotency races and scheduler invariants over multiple seeded workloads. The recovery demonstration models a lost worker and controller restart, rejects the expired lease's completion and completes the reissued job. It is a local metadata prototype, not a real GPU execution service.

## Use your own workload

Instead of relying on the supplied synthetic benchmark, edit [examples/scenario.json](examples/scenario.json) with your own fleet and job estimates. The model compares identical workloads across both policies. No GPU is actually provisioned.

```bash
python nova_capacity.py --scenario examples/scenario.json --output scenario-report.json
python build_dashboard.py --benchmark scenario-report.json --output scenario-dashboard.html
```

Open the resulting HTML locally; no service, installation or internet connection is required. The included example completes four admitted jobs and rejects one impossible VRAM request. Its deadline-aware policy reduces mean waiting from 22.25 to 8.25 minutes while modeled energy and cost remain unchanged. This example illustrates head-of-line blocking, not a forecast of customer workloads.

## Reliability and verification

The automated suite now includes real subprocess termination after a committed lease, rollback of an uncommitted transaction, database integrity checks, same-timestamp FIFO ordering, input validation, reproducibility of the checked-in benchmark and dashboard data validation. The public dashboard is an offline report of these experiments, not real-time monitoring.

[Open interactive dashboard](https://rajveer002.github.io/NOVA-Capacity-Lab/)

## Browser and scale verification

Run the optional browser smoke test using an installed Chromium-family browser (no third-party Python packages needed):

```bash
python build_dashboard.py
python browser_smoke.py --browser /path/to/chrome
```

The smoke test checks live report rendering, dropdown updates, aggregate reset, utilization scale and overflow in an isolated temporary browser profile. It verifies exact 1280, 390 and 320 CSS-pixel viewports using a fixed-width iframe in Chromium, and checks a separately generated custom scenario report at 390 pixels. A single experiment disables the redundant selector. These are browser smoke tests, not a full accessibility or cross-browser audit. The unit suite also checks a 5,000-job workload and contention between independent Python processes.

The strict FIFO baseline deliberately blocks at the head of the queue; it is not representative of all production schedulers. The overloaded workload is a stress case. Near-full modeled utilization can coexist with extremely poor deadline attainment, and averages of per-seed p95 waits are not a pooled percentile. Do not use these numbers as customer SLA or hardware purchasing evidence.
