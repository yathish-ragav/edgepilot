# ADR-008 — Metrics for drained research runs

- **Status** — Proposed for owner review. Implements the metric requirements authorized in EP-013.

## Context

Stage timing, contention, and deadline outcomes are distinct. Latency on delivered tasks alone can conceal a high expiry rate. Measuring CPU occupancy through result delivery would include time after the reservation was released.

## Decision

| Metric | Population and calculation |
| --- | --- |
| Completion rate | Delivered tasks divided by all submitted tasks. |
| Deadline miss rate | Missed outcomes divided by met plus missed outcomes. Admission rejections have no applicable deadline outcome. Expired tasks and late deliveries count as misses. |
| Mean and P95 end-to-end latency | Terminal delivery minus arrival for every delivered task, including late deliveries. P95 uses one-indexed nearest rank `ceil(0.95 × n)`. |
| Rejections and expiries | Count each terminal status independently. |
| Upload, download, compute, queue wait | Mean and sample count for complete stage timestamp pairs. Queue wait spans compute queue entry to reservation start. A canceled upload with no completion timestamp contributes zero samples. |
| Makespan | Last terminal timestamp minus first arrival. Include all terminal outcomes. Ignore stale calendar events after the last terminal timestamp. |
| Throughput | Delivered tasks divided by makespan. |
| Per-destination CPU utilization | Sum occupied capacity fraction times interval duration, divided by makespan. Use actual compute reservation start and release timestamps. Process simultaneous starts and releases together and check occupancy in quarter-capacity units. |
| Destination and CPU-tier distributions | Counts of admitted tasks, including expiries, with zero counts for unused destinations and tiers. |

Undefined rates and timing aggregates are JSON `null`. A positive observation window with no reservations gives zero CPU utilization. A zero-length window gives null utilization and throughput. Strict research aggregation rejects missing or inconsistent lifecycle timestamps, duplicate task or reservation IDs, and CPU overcommit. The v1 aggregator retains its historical behavior. Energy accounting requires an approved power model.

## Consequences and validation

Use outcome rates together with completed-task latency when comparing policies. The remote fixture provides hand-calculated check values for all stage means and per-destination occupancy. Malformed-snapshot tests cover invalid timing and overcommit.
