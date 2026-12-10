# EdgePilot — System Architecture Overview

**Project:** An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks

**Version:** 0.1.0
**Status:** Proposed — Pending architecture review

The [implemented v1.0.0 architecture](v1.0.0.md) summarizes current wiring and deployment evidence. The sections below retain the original design context and decision scope.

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

EP-016 delivered a FastAPI adapter and a React research console for recorded task execution, resource utilization, and evaluation metrics. [ADR-013](../decisions/ADR-013-console-modular-monolith.md) and [ADR-014](../decisions/ADR-014-console-postgresql.md) are Accepted within the verified trusted-local, single-API, single-operator scope.

Compose publishes the web proxy on loopback. The simulation worker has a time-bounded process boundary without a security isolation guarantee. PostgreSQL retains committed results and queued jobs across API restarts, and the dispatcher marks orphaned running jobs interrupted. EP-017 implements an HTTPS loopback staging profile with a revocable single-operator session and verified research artifacts. The owner accepted [ADR-015](../decisions/ADR-015-hosted-security.md) within that scope. Internet-facing ingress and host-specific operations require separate approval.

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

Delivered milestones add edge and cloud transfers, energy accounting, the RL adapter, and the EP-016 console and persistence layer. EP-017 is the owner-accepted source delivery candidate.

## 8. Architecture decision status

| Decision records | Status and scope |
| --- | --- |
| ADR-001, ADR-002, ADR-003 | Accepted for deterministic virtual time, CPU reservations, and FIFO scheduling. |
| ADR-004, ADR-010, ADR-011 | Accepted within the reviewed EP-014 RL implementation scope. |
| ADR-005 | Proposed overall, with deterministic local and remote subsets approved. |
| ADR-006 | Accepted for the standalone network model. |
| ADR-007, ADR-008, ADR-009 | Proposed for owner review. |
| ADR-012 | Accepted for EP-015 synthetic active-stage energy accounting. |
| ADR-013, ADR-014 | Accepted for the EP-016 trusted-local, single-API, single-operator console. |
| ADR-015 | Accepted for EP-017 single-operator hosted security and loopback staging. |

See the [architecture register](../development/project-status.md#architecture-register) for links to all fifteen decision records.
