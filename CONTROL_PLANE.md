# Durable job-control experiment

This is an independently runnable AI-assisted portfolio lab, not the private NOVA implementation.

## State machine

```mermaid
stateDiagram-v2
 [*] --> queued
 queued --> leased: claim / attempt increment
 leased --> succeeded: valid completion
 leased --> queued: failure or expiry / attempts remain
 leased --> failed: failure or expiry / budget exhausted
```

SQLite WAL and BEGIN IMMEDIATE serialize claims and idempotent submissions across threads/processes on a single host. Each new lease has an opaque token. A stale worker cannot change job metadata after expiry or reassignment. Heartbeats renew leases. Reaping happens on claims, heartbeats, completions or explicit calls. State transitions and audit events commit together.

Run:
```bash
python -m unittest -v
python demo_control_plane.py
```

The demo reconstructs the queue object after simulating worker loss, and verifies that an expired worker's completion is rejected. The snapshot excludes lease tokens.

## Boundaries

This is an at-least-once **metadata** queue, not exactly-once execution. A stale process could still perform external side effects; external systems must enforce fencing or idempotency separately. Worker IDs are caller-supplied and not authenticated. There is no sandbox, network listener, GPU execution, tenant isolation, payment handling, or production HA. SQLite is appropriate for this local experiment; do not deploy it as a public multi-tenant service. Lease timing assumes a reasonably stable wall clock. Event history grows indefinitely. No credentials or private NOVA files are included.

## Engineering discussion
Why are transactions necessary? Why does an opaque token protect metadata but not external effects? What happens when a worker completes just after lease expiry? How would this design change for a distributed database or a network partition?

## Reliability hardening

The queue requires a persistent database, checks WAL availability and uses FULL synchronous mode. A partial unique index enforces one active lease per worker, and an expiry index supports reaping. Jobs with the same priority and creation time use insertion order. Lease durations are limited to 24 hours; clocks must return finite nonnegative seconds. Existing databases with conflicting worker leases will fail initialization rather than silently deleting state. Tests terminate separate processes after a committed claim and inside an uncommitted transaction, then verify recovery and integrity. This does not prove power-loss durability on every storage device.
