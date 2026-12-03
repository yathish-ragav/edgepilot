# ADR-002: CPU Resource Representation and Allocation

- **Status:** Accepted
- **Decision date:** 2026-12-02
- **Accepted:** 2026-12-03 by the EdgePilot project owner (EP-003B)

## 1. Context

EdgePilot must model dynamic CPU allocation across heterogeneous local devices, edge servers and cloud infrastructure.

CPU allocation must directly influence task execution time and resource utilization.

The model must support concurrent execution while preventing CPU over-allocation.

## 2. Options Considered

### Option A: Core-count allocation

Represent CPU resources using integer CPU core counts.

Advantages:
- Easy to understand.
- Closely resembles physical server configuration.

Disadvantages:
- Does not naturally represent fractional CPU allocation.
- Different CPU generations and core performance complicate comparisons.
- Less flexible for abstract resource allocation experiments.

### Option B: Processing-capacity allocation

Represent CPU resources using processing capacity measured in CPU cycles per second.

Advantages:
- Direct relationship between computational demand and execution time.
- Supports fractional resource reservations.
- Supports heterogeneous computing destinations.
- Allows explicit resource accounting.

Disadvantages:
- Requires configurable capacity assumptions.
- Simulated processing capacity must not be confused with measured hardware performance.

## 3. Decision

Represent nominal and granted CPU capacity in cycles per second. The local slice uses the same instance and tier representation planned for future edge and cloud destinations.

For destination j:

- C_j: nominal CPU processing capacity.
- A_i,j: CPU capacity reserved for task i.
- C_i: computational requirement of task i.

The initial allocation tiers are:

- Low: 25% of nominal destination capacity.
- Medium: 50% of nominal destination capacity.
- High: 75% of nominal destination capacity.

The allocation is:

A_i,j = tier_fraction × C_j

## 4. Resource Constraints

For each destination j, the sum of active CPU reservations must not exceed nominal capacity:

sum(A_i,j for i in R_j) <= C_j

R_j represents the tasks actively executing at destination j.

Available capacity is:

Available_j = C_j - sum(A_i,j for i in R_j)

The Resource Manager accounts in integer quarter-capacity units. Each instance has four units and Low, Medium and High consume one, two and three units respectively. The sum of active units is between zero and four. Derive available capacity from the remaining units and utilization from the fraction of units in use. Nominal capacity and granted rates must be finite and positive. Reject configuration or requests that would yield unusable rates, including underflow to zero. Each grant stays fixed throughout compute.

## 5. Execution-Time Calculation

For a task executing with a fixed CPU reservation:

T_compute,i = C_i / A_i,j

The result is expressed in seconds when computational demand is in cycles and allocated processing capacity is in cycles per second.

Queue waiting time is accounted for separately from execution time.


## 6. Reservation and Dispatch

The Resource Manager is the sole writer of reservation and availability accounting. The scheduler requests reserve and release operations and owns the queue discipline defined in ADR-003. Infrastructure supplies instance configuration and can expose read-only availability derived from the manager.

- Reserve for a valid destination instance and tier only as part of starting compute. Allow at most one active reservation per scenario-unique task ID across all destinations. Reject a duplicate active request, including an identical retry. Report insufficient capacity separately from invalid requests. Rejected requests leave the ledger and capacity unchanged.
- Assign deterministic, run-local reservation IDs upon successful reservation. Never reuse a reservation ID within the run, including after rollback.
- Release by reservation ID. The first release of an active ID restores its units exactly once. Return distinct results for an already released ID and an unknown ID, with no capacity change in either case. Retain release history for the run so the two cases remain distinguishable.
- Validate the proposed start and completion before reserving. A successful dispatch commits queue removal, the running state and completion scheduling as one logical operation. If any step fails after a grant, undo partial queue, task and event changes and release the provisional grant. A recoverable failure leaves the task at its original FIFO position. Report an unrecoverable failure explicitly and stop the run.

## 7. Destination Identity and Capacity

Identify a destination instance by the pair (destination kind, instance ID). Local, edge and cloud are kinds. A local assignment resolves to the originating device's ID. Scenario configuration provides unique instance keys with finite positive nominal capacities. Queues and reservations use the instance key.

Each instance has its own capacity pool and may have a different nominal rate. The same tier fractions apply to every instance. The local slice needs only configured local devices. Instance selection among multiple edge or cloud instances is deferred.

## 8. Consequences

- CPU allocation directly affects execution time.
- Concurrent reservations are explicitly measurable.
- CPU utilization can be calculated from active reservations.
- Resource over-allocation can be detected and tested.
- Simulation capacity values must be documented as model assumptions.
- Simulated processing capacity must not be presented as measured hardware performance.

## 9. Validation Requirements

1. Allocations must be positive.
2. Allocations must follow the configured tier fractions.
3. Total reservations must never exceed nominal capacity.
4. Available capacity must never be negative.
5. Execution time must be positive for positive computational demand and allocation.
6. Higher allocated CPU capacity must not increase execution time for the same task.
7. Resource reservations must be released exactly once.
8. Heterogeneous destinations must support different nominal capacities.
9. Identical configurations and seeds must produce reproducible results, including reservation IDs.
10. Instances account independently. Duplicate requests, contention, and repeated or unknown releases leave accounting unchanged.
11. A failed dispatch leaves no active grant and preserves the original FIFO position when the error is recoverable.

## 10. Deferred Extensions

- Dynamic CPU reallocation during execution.
- Preemptive scheduling.
- CPU frequency scaling.
- Heterogeneous per-core performance models.
- GPU and accelerator resource allocation.
- More sophisticated multi-resource allocation.
- Resource-aware queue backfilling.
- Alternative queue disciplines and head-of-line blocking mitigation.
