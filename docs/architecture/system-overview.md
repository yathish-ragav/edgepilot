# EdgePilot — System Architecture Overview

**Project:** An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks

**Version:** 0.1.0
**Status:** Proposed — Pending architecture review

## 1. Project Objective

EdgePilot is a research-oriented edge-cloud computing framework designed to investigate intelligent task offloading and dynamic CPU resource allocation using deep reinforcement learning.

The system models heterogeneous computing destinations, network conditions, computational workloads, resource contention, and execution constraints.

Its central decision-making problem is jointly selecting:

1. The execution destination for an incoming task.
2. The CPU allocation level assigned to that task.

The framework will compare a Deep Q-Network (DQN) agent against deterministic baseline strategies using reproducible simulation experiments.

## 2. System Scope

The full simulator models three destination kinds:

- Local device
- Edge server
- Remote cloud

The first implementation slice supports local execution. The planned system includes:

- Stochastic task generation
- Device and infrastructure modelling
- Network and communication modelling
- CPU resource allocation
- Queue and execution management
- Deadline and energy constraints
- Safety and feasibility validation
- Reinforcement learning
- Baseline scheduling strategies
- Experiment evaluation and reporting

## 3. Logical Architecture

### 3.1 Workload and Device Domain

Responsibilities:

- Represent computational tasks.
- Model task arrivals.
- Maintain task deadlines and computational requirements.
- Represent device CPU capacity and battery state.
- Track task lifecycle and execution status.

### 3.2 Infrastructure Simulation

Responsibilities:

- Model local, edge and cloud computing resources.
- Identify destinations by kind and instance ID and configure their nominal CPU capacity. A local assignment resolves to the task's originating device.
- Expose read-only resource availability from the Resource Manager, which accounts for each instance independently.
- Support configurable infrastructure scenarios.

### 3.3 Network Simulation

Responsibilities:

- Model bandwidth and communication latency.
- Represent packet loss and connectivity.
- Estimate task upload and result-download costs.
- Account for network conditions during offloading.

### 3.4 Resource Management and Decision Making

Responsibilities:

- Let deterministic and learned policies propose a destination and CPU tier through a shared validation interface.
- Give the Resource Manager sole ownership of reservation and release. Each instance has four quarter-capacity units. The fixed 25%, 50%, and 75% tiers consume one, two, or three units.

The initial action-space proposal contains nine joint actions:

3 execution destinations × 3 CPU allocation tiers.

### 3.5 Safety and Feasibility

Responsibilities:

- Validate destination availability.
- Validate CPU resource constraints.
- Evaluate deadline feasibility.
- Consider connectivity and queue conditions.
- Apply a documented fallback policy when an action is infeasible.
- Record rejected decisions and their reasons.

The safety layer must remain independent of the learned policy.

### 3.6 Scheduler and Execution Engine

Responsibilities:

- Give the scheduler sole ownership of per-instance compute queues. It requests reservations and releases from the Resource Manager. Strict FIFO uses compute-queue entry time and deterministic enqueue sequence. A blocked head prevents backfilling.
- Give the event engine ownership of virtual time and completion, deadline, arrival, and dispatch phases.
- Use pipeline handlers to coordinate execution and record execution status separately from deadline outcome. Local energy accounting follows the initial timing and capacity slice.

### 3.7 Learning and Evaluation

Responsibilities:

- Provide a Gymnasium-compatible environment.
- Implement DQN training and evaluation.
- Maintain replay memory and target networks.
- Support checkpointing and reproducible experiments.
- Evaluate deterministic baseline strategies.
- Aggregate performance metrics across seeds and scenarios.

### 3.8 Interfaces and Visualization

The owner-approved EP-016 delivery candidate adds a FastAPI adapter and a React research console for recorded task execution, resource utilization, and evaluation metrics. [ADR-013](../decisions/ADR-013-console-modular-monolith.md) and [ADR-014](../decisions/ADR-014-console-postgresql.md) are Accepted within the verified trusted-local, single-API, single-operator scope.

Compose publishes the web proxy on loopback. The simulation worker has a time-bounded process boundary without a security isolation guarantee. PostgreSQL retains committed results and queued jobs across API restarts, and the dispatcher marks orphaned running jobs interrupted. Multi-API deployment, public security, backups, and retention are outside the verified scope.

## 4. Main Decision Cycle

The proposed system-level cycle is below. The local slice implements admission, scheduling, execution and outcome recording. Agent observations, reward attribution and learning transitions belong to the RL milestone.

1. Generate or receive a task.
2. Observe current device, infrastructure and network state.
3. Construct the agent observation.
4. Obtain a destination and CPU-tier decision.
5. Validate the decision through the safety layer.
6. Apply an accepted action or documented fallback.
7. Execute or schedule the task.
8. Update resource and queue states.
9. Calculate performance metrics and reward.
10. Record the transition for learning and evaluation.

## 5. Initial Evaluation Metrics

The framework will measure:

- Average task latency
- P95 task latency
- Energy consumption per task
- Deadline miss ratio
- Task success and failure rates
- Task throughput
- Queue waiting time
- CPU utilization
- Resource allocation efficiency

No performance improvement will be claimed without experimental evidence.

## 6. Engineering Principles

- Separation of concerns between simulation, decision making and execution.
- Reproducible experiments using explicit random seeds.
- Configuration-driven simulation scenarios.
- Independently testable components.
- Explicit resource and feasibility constraints.
- Separation of training and evaluation.
- Structured experiment records.
- Incremental integration and version control.

## 7. Initial Implementation Boundary

The deterministic Edge-Cloud Simulator Foundation starts with local device instances, CPU accounting, virtual time, FIFO dispatch, local execution and reproducible outcome records. A queued task expires at its deadline. A running task keeps its grant and can finish late. An admitted local task can start strictly before its deadline when predicted to finish late. Completion exactly at the deadline meets it.

Later slices add edge and cloud transfers, energy accounting, and the RL adapter. The EP-016 candidate layers the console and persistence over the validated simulator foundation.

## 8. Open Architecture Decisions

ADR-001 establishes discrete-event virtual time, fixed tiers, and non-preemptive compute. The project owner approved the local contracts on 2026-12-03. ADR-002 and ADR-003 are Accepted, and ADR-005 records approval of its local subset. Later milestones still need decisions on:

- Task arrival and workload distributions for stochastic experiments.
- Remote transfer behavior, contention, and retransmission.
- Observation representation and normalization.
- Reward function and reward-weight selection.
- Safety fallback behavior.
- Training and evaluation scenario separation.

Accept each deferred decision before implementing the milestone that depends on it.
