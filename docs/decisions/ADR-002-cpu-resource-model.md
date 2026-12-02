# ADR-002: CPU Resource Representation and Allocation

- **Status:** Proposed
- **Decision date:** 2026-12-02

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

## 3. Proposed Decision

Represent destination CPU capacity using processing capacity in CPU cycles per second.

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

CPU reservations remain fixed during execution in the initial model.

## 5. Execution-Time Calculation

For a task executing with a fixed CPU reservation:

T_compute,i = C_i / A_i,j

The result is expressed in seconds when computational demand is in cycles and allocated processing capacity is in cycles per second.

Queue waiting time is accounted for separately from execution time.


## 6. Allocation and Dispatch

The initial scheduling policy is strict FIFO.

Tasks are considered for dispatch in their arrival order.

A task at the head of the queue may begin execution only when its requested CPU reservation is available.

If the head task cannot be dispatched because of insufficient capacity, subsequent tasks in that destination queue will not bypass it.

This behavior intentionally introduces head-of-line blocking.

The scheduler must not exceed destination capacity.

A queued task must remain subject to deadline-feasibility evaluation. Temporary resource contention alone does not imply permanent infeasibility.

The initial model uses non-preemptive execution.

Resource-aware backfilling, priority scheduling and alternative queue disciplines are deferred to separately evaluated extensions.


## 7. Heterogeneous Destinations

Local devices, edge servers and cloud infrastructure may have different nominal processing capacities.

The same allocation-tier semantics apply to all destinations.

Capacity values must be configurable rather than hardcoded into scheduling logic.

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
9. Identical configurations and seeds must produce reproducible results.

## 10. Deferred Extensions

- Dynamic CPU reallocation during execution.
- Preemptive scheduling.
- CPU frequency scaling.
- Heterogeneous per-core performance models.
- GPU and accelerator resource allocation.
- More sophisticated multi-resource allocation.
- Resource-aware queue backfilling.
- Alternative queue disciplines and head-of-line blocking mitigation.