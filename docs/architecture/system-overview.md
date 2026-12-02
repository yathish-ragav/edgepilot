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

The initial system models three execution destinations:

- Local device
- Edge server
- Remote cloud

The system includes:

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
- Track available CPU capacity.
- Maintain execution queues.
- Model resource contention and utilization.
- Support configurable infrastructure scenarios.

### 3.3 Network Simulation

Responsibilities:

- Model bandwidth and communication latency.
- Represent packet loss and connectivity.
- Estimate task upload and result-download costs.
- Account for network conditions during offloading.

### 3.4 Resource Management and Decision Making

Responsibilities:

- Select the task execution destination.
- Select a CPU allocation tier.
- Expose a consistent decision interface.
- Support deterministic and learned scheduling policies.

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

- Convert accepted decisions into resource allocations.
- Manage task execution and queue updates.
- Calculate execution time and energy consumption.
- Record success, failure and deadline violations.
- Produce structured execution records.

### 3.7 Learning and Evaluation

Responsibilities:

- Provide a Gymnasium-compatible environment.
- Implement DQN training and evaluation.
- Maintain replay memory and target networks.
- Support checkpointing and reproducible experiments.
- Evaluate deterministic baseline strategies.
- Aggregate performance metrics across seeds and scenarios.

### 3.8 Interfaces and Visualization

Planned responsibilities:

- Expose experiment and system information through an API.
- Persist selected experiment results.
- Provide performance dashboards.
- Visualize task execution, resource utilization and evaluation metrics.

## 4. Main Decision Cycle

The proposed decision cycle is:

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

The first implementation milestone is the deterministic Edge-Cloud Simulator Foundation.

It will establish:

- Task and device models.
- Local, edge and cloud resource models.
- CPU allocation representation.
- Queue management.
- Network calculations.
- Execution-time calculations.
- Energy accounting.
- Reproducible simulation behavior.

DQN training, backend services and dashboards will be introduced only after the simulator foundation is validated.

## 8. Open Architecture Decisions

The following decisions require explicit review before implementation:

- Discrete-event versus time-stepped simulation.
- Task arrival and workload distributions.
- CPU allocation tier semantics.
- Multi-task scheduling and preemption policy.
- Network retransmission and communication models.
- Observation representation and normalization.
- Reward function and reward-weight selection.
- Safety fallback behavior.
- Training and evaluation scenario separation.

These decisions must be documented and accepted before they become implementation assumptions.