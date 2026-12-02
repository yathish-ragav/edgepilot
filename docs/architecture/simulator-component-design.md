
# EdgePilot Simulator Component Design

- Status: Proposed
- Date: 2026-12-03
- Related decisions: ADR-001, ADR-002, ADR-003, ADR-005

## 1. Purpose

Define the internal components and responsibility boundaries of the EdgePilot discrete-event simulator.

The simulator must support reproducible task arrivals, local and remote execution, CPU resource allocation, destination queues, network delays and deadline-aware task scheduling.

The simulator must remain independent of the reinforcement-learning algorithm.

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
- Define execution destinations.
- Define CPU allocation tiers.
- Define task execution records.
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
- Enforce same-timestamp event phases.
- Coordinate event handlers.
- Support reproducible simulation resets.

The engine must not implement RL action selection.

### 3.3 Infrastructure

Location: `src/edgepilot/infrastructure/`

Responsibilities:

- Represent local devices.
- Represent edge servers.
- Represent remote cloud infrastructure.
- Store nominal CPU capacities.
- Expose current infrastructure availability.

Infrastructure models must not independently allocate resources.

### 3.4 Resource Management

Location: `src/edgepilot/resource_management/`

Responsibilities:

- Calculate requested CPU allocations.
- Track active CPU reservations.
- Check available capacity.
- Reserve resources when execution starts.
- Release reservations exactly once.
- Calculate CPU utilization.

All reservations must satisfy destination capacity constraints.

### 3.5 Networking

Location: `src/edgepilot/networking/`

Responsibilities:

- Represent communication links.
- Model bandwidth, round-trip time and packet loss.
- Estimate upload and download durations.
- Track connectivity.
- Provide deterministic, configurable network behaviour.

The initial model must document whether communication bandwidth is shared or independently available to each task.

### 3.6 Scheduling

Location: `src/edgepilot/scheduling/`

Responsibilities:

- Maintain one FIFO queue per destination.
- Preserve deterministic queue ordering.
- Check dispatch eligibility.
- Request CPU reservations.
- Initiate execution.
- Respond to completion events.

The initial scheduler must use strict FIFO and non-preemptive execution.

### 3.7 Safety

Location: `src/edgepilot/safety/`

Responsibilities:

- Validate proposed destination choices.
- Validate CPU allocation tiers.
- Check hard infrastructure constraints.
- Check connectivity and battery constraints.
- Evaluate deadline feasibility.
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

The expected execution flow is:

Workload Generator
-> RL or Baseline Policy
-> Safety Validation
-> Scheduler
-> Resource Manager
-> Simulation Engine
-> Metrics and Evaluation

The scheduler also interacts with the networking model and infrastructure state.

The simulation engine coordinates events but does not own policy decisions.

## 5. Initial Implementation Scope

The first simulator implementation will include:

1. Domain task and resource models.
2. Deterministic event queue.
3. Virtual simulation clock.
4. Compute destination models.
5. CPU resource reservations.
6. FIFO destination queues.
7. Local execution.
8. Remote upload, compute and download stages.
9. Task deadlines and lifecycle validation.
10. Deterministic unit and integration tests.

The initial implementation will not include DQN, FastAPI, database persistence or dashboard functionality.

## 6. Testing Strategy

Unit tests must cover:

- Task validation and lifecycle transitions.
- Event ordering and virtual time.
- CPU allocation calculations.
- Capacity constraints.
- Reservation and release behaviour.
- FIFO ordering.
- Network duration calculations.
- Deadline handling.

Integration tests must cover:

- Local task execution.
- Edge task execution.
- Cloud task execution.
- Concurrent execution.
- Resource contention.
- Same-timestamp event processing.
- Reproducibility with fixed seeds.

## 7. Architectural Constraints

- No RL-specific dependencies in the domain layer.
- No direct resource allocation from the RL policy.
- No direct queue modification from the safety layer.
- No CPU reservation for waiting tasks.
- No CPU reservation retained during remote download.
- No dispatch before the current timestamp's event phases finish.
- No unseeded stochastic behaviour in reproducibility tests.

## 8. Acceptance Criteria

The simulator design is ready for implementation when:

1. Component responsibilities are clearly separated.
2. Event ordering agrees with ADR-001.
3. CPU accounting agrees with ADR-002.
4. Queue semantics agree with ADR-003.
5. Remote execution lifecycle agrees with ADR-005.
6. The simulator can be tested without importing PyTorch or Gymnasium.
7. The same configuration and seed produce reproducible execution outcomes.
