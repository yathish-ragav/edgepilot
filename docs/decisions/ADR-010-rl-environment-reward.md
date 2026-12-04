# ADR-010 · Arrival-stepped environment and reward

**Status** — Accepted within the reviewed EP-014 implementation scope.

## Context and decision

A Gymnasium episode runs a seeded, nonempty v2 task workload. Reset creates a fresh pipeline and pauses before the first actual arrival. Each step supplies the action to the shared policy callback, processes that arrival, and runs the calendar until the next arrival or until all events drain. At tied timestamps, completions and deadline checks precede arrivals, submission order breaks arrival ties, and dispatch follows those arrivals. FIFO and the CPU manager retain mutation ownership. The terminal observation contains zero state and mask values. Terminal metrics come from the existing research aggregator after the drain and resource checks.

The environment has no intrinsic step or time cap and returns `truncated=False`. A caller imposing a Gymnasium time limit may truncate an unfinished episode, in which case later outcomes are outside that trajectory. An explicit reset similarly abandons the current run. Masked actions raise before changing the simulation. The all-zero mask is advanced using `step(None)`, which invokes shared no-proposal rejection. This sentinel extends the normal nine-action Discrete interface. Generic agents and wrappers must honor the mask and support the sentinel when no action is available.

## Reward

Each terminal outcome contributes exactly once. At every decision step, sum all outcomes that became terminal after the preceding observation and before the returned observation, including outcomes from tasks admitted on earlier steps. The final step includes all remaining outcomes. Reward is emitted only after the simulator processes the event. At a tied completion and arrival, phase order determines which step receives credit.

| Terminal outcome | Dimensionless reward with default coefficients |
| --- | --- |
| Completed on time | `1 + 1 - 0.5 * min(2, latency / deadline budget)` |
| Completed late | `1 - 0.5 - 0.5 * min(2, latency / deadline budget)` |
| Expired | `-1` |
| Rejected | `-1` |

Latency is terminal time minus arrival, and budget is deadline minus arrival. The configuration exposes the delivery and on-time bonuses, late penalty, latency weight and ratio cap, and rejection and expiry penalties. The latency ratio alone is clipped. The step sum can vary with the number of outcomes in that interval. Deadline misses on running tasks are scored at delivery, and expiry records the miss immediately. The supported simulator produces completion, expiry, and rejection. Stage failures would require a new reward and metrics contract.

Assigning each task's eventual reward back to its admission step would put future information into the transition. Chronological accounting supports online collection and preserves the total, while introducing delayed and sometimes diffuse credit. The objective omits energy and discounts by arrival decisions, so equal virtual-time delays can incur different discounts at different arrival rates.

## Validation

Tests verify phase ties, later arrivals, delayed reward, explicit infeasibility, final draining, and equality with continuous execution when the choices match.
