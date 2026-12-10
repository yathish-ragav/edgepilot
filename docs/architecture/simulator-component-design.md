
# EdgePilot Simulator Component Design

- Status: Proposed
- Date: 2026-12-03
- Related decisions: ADR-001, ADR-002, ADR-003, ADR-005

The [implemented v1.0.0 architecture](v1.0.0.md) summarizes current wiring and deployment evidence. The sections below retain the original design context and decision scope.

## 1. Purpose

Define the internal components and responsibility boundaries of the EdgePilot discrete-event simulator.

The simulator must support reproducible task arrivals, local and remote execution, CPU resource allocation, destination queues, network delays and deadline-aware task scheduling.

The simulator must remain independent of the reinforcement-learning algorithm. The first slice covers deterministic local execution. Remote transport and learning decisions follow later.

## 2. Architectural Principles

1. The simulation engine owns virtual time and event processing.
2. Domain models represent entities and their state.
3. Infrastructure models represent compute destinations and their resources.
4. The resource manager owns CPU reservations and capacity accounting.
5. The network model owns communication-delay calculations.
6. The scheduler owns destination queues and dispatch decisions.
7. The safety layer validates proposed execution actions.
8. The RL policy proposes actions but cannot directly modify simulator state.
9. Baselines and DQN use the same execution and safety interfaces.
10. Randomness must be controlled through explicit random seeds.

## 3. Component Responsibilities

### 3.1 Domain Models

Location: `src/edgepilot/domain/`

Responsibilities:

- Define task attributes and lifecycle state.
- Define destination kinds and instance references keyed by kind and instance ID.
- Define CPU allocation tiers.
- Define task execution records with separate deadline outcomes.
- Define resource reservation records.
- Validate domain invariants.

Initial models:

- Task
- TaskStatus
- ExecutionDestination
- CpuAllocationTier
- ResourceReservation
- TaskExecutionRecord

Domain models must not depend on Gymnasium, PyTorch or FastAPI.

### 3.2 Simulation Engine

Location: `src/edgepilot/simulation/`

Responsibilities:

- Maintain virtual simulation time.
- Maintain a deterministic event priority queue.
- Schedule and process simulation events.
- Enforce completion and release, deadline, arrival, and dispatch phases in that order. Reject insertions into closed phases and invalid or unrepresentable compute completion times under ADR-001.
- Coordinate event handlers.
- Support reproducible simulation resets.

The engine must not implement RL action selection.

### 3.3 Infrastructure

Location: `src/edgepilot/infrastructure/`

Responsibilities:

- Represent local devices.
- Represent edge servers.
- Represent remote cloud infrastructure.
- Configure each instance's nominal CPU capacity in cycles per second. Resolve local execution to the originating device instance.
- Expose operational state and read-only CPU availability from the Resource Manager.

Infrastructure models must not independently allocate resources.

### 3.4 Resource Management

Location: `src/edgepilot/resource_management/`

Responsibilities:

- Calculate requested CPU allocations.
- Own all reservation and release mutations and track active grants per destination instance.
- Check available capacity.
- Reserve resources when execution starts.
- Release reservations exactly once.
- Calculate CPU utilization from integer quarter-capacity units under ADR-002.

All reservations must satisfy destination capacity constraints.

### 3.5 Networking

Location: `src/edgepilot/networking/`

Responsibilities:

- Represent communication links.
- Model bandwidth, round-trip time and packet loss.
- Estimate upload and download durations.
- Track connectivity.
- Provide deterministic, configurable network behaviour.

The remote milestone must specify whether bandwidth is shared or independently available to each task, along with cancellation and transfer timing.

### 3.6 Scheduling

Location: `src/edgepilot/scheduling/`

Responsibilities:

- Own one FIFO compute queue per destination instance.
- Order by compute-queue entry time and deterministic enqueue sequence.
- Check dispatch eligibility.
- Request CPU reservations and release through the Resource Manager.
- Remove expired entries and coordinate dispatch and compute completion with the execution pipeline.

The scheduler uses strict FIFO without backfilling. An admitted local head can start before its deadline with a valid assignment and sufficient CPU, even if predicted to finish late. Compute is non-preemptive.

### 3.7 Safety

Location: `src/edgepilot/safety/`

Responsibilities:

- Validate proposed destination choices.
- Validate CPU allocation tiers.
- Check hard infrastructure constraints.
- Check connectivity and battery constraints.
- Report deadline feasibility under the applicable admission policy. Predicted lateness does not prevent dispatch of an admitted local task before its deadline.
- Select a documented fallback when appropriate.

The safety layer must not directly reserve CPU resources.

### 3.8 Workload Generation

Initial location: `src/edgepilot/simulation/`

Responsibilities:

- Generate reproducible task arrivals.
- Generate task computational requirements.
- Generate input and output data sizes.
- Generate task priorities and deadlines.
- Support configurable workload scenarios.

A separate workload package may be introduced if the implementation grows.

### 3.9 Evaluation

Location: `src/edgepilot/evaluation/`

Responsibilities:

- Collect task execution records.
- Calculate latency and energy metrics.
- Calculate deadline miss ratio.
- Calculate throughput and utilization.
- Compare DQN and baseline policies.

## 4. Execution Dependencies

The event engine invokes pipeline handlers in phase order. During arrival, a policy proposal passes through safety validation before the scheduler enqueues an admitted local task. During dispatch, the scheduler requests CPU from the Resource Manager and the pipeline coordinates the start and completion event. On compute completion, the scheduler requests release through the Resource Manager and the pipeline records local delivery. Deadline handlers expire queued tasks and record misses for running tasks without relinquishing their grants.

Policy selection stays outside the event engine. Evaluation consumes execution records. Remote pipeline handlers and the learning adapter use these same boundaries in later milestones.

## 5. Initial Implementation Scope

The first simulator implementation will include:

1. Domain task and resource models.
2. Deterministic event queue.
3. Virtual simulation clock.
4. Compute destination models.
5. CPU resource reservations.
6. FIFO destination queues.
7. Local execution.
8. Task deadlines, independent outcome recording and lifecycle validation.
9. Deterministic unit and integration tests.

Remote upload and download, network contention, reward attribution, and RL transitions belong to later milestones. DQN, FastAPI, persistence and dashboard work follow simulator validation.

## 6. Testing Strategy

Unit tests must cover:

- Task validation and lifecycle transitions.
- Event ordering and virtual time.
- CPU allocation calculations.
- Capacity constraints.
- Reservation and release behaviour.
- FIFO ordering.
- Deadline handling.

Integration tests must cover:

- Local task execution.
- Concurrent execution.
- Resource contention.
- Same-timestamp event processing.
- Reproducibility with fixed seeds.

The remote milestone adds network duration unit tests and edge and cloud integration scenarios.

## 7. Architectural Constraints

- No RL-specific dependencies in the domain layer.
- No direct resource allocation from the RL policy.
- No direct queue modification from the safety layer.
- No CPU reservation for waiting tasks.
- No CPU reservation retained during remote download.
- Dispatch begins after the current timestamp's completion, deadline and arrival phases close.
- No unseeded stochastic behaviour in reproducibility tests.

## 8. Acceptance Criteria

The project owner approved the local design on 2026-12-03. Verify implementation against these criteria:

1. Component responsibilities are clearly separated.
2. Event ordering agrees with ADR-001.
3. CPU accounting agrees with ADR-002.
4. Queue semantics agree with ADR-003.
5. Local execution and deadline outcomes agree with the approved subset of ADR-005. Before remote implementation, approve the remote contract and verify the remote lifecycle, transfer timing and resource cleanup against it.
6. The simulator can be tested without importing PyTorch or Gymnasium.
7. The same configuration and seed produce reproducible execution outcomes.
