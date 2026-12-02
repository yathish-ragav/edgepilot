
# ADR-005: End-to-End Task Execution Pipeline

- **Status:** Proposed
- **Decision date:** 2026-12-03
- **Decision owner:** EdgePilot project owner

## 1. Context

EdgePilot supports local execution and remote task offloading to edge and cloud destinations.

A remote task requires communication, destination queueing, CPU execution and result delivery.

The simulation must represent these stages explicitly so that latency, resource utilization, energy consumption and deadline outcomes are accounted for consistently.

## 2. Proposed Execution Pipeline

### 2.1 Local Execution

A locally assigned task follows:

CREATED -> PENDING_VALIDATION -> QUEUED -> RUNNING -> COMPLETED

Local execution does not incur remote upload or download delay.

### 2.2 Remote Execution

An edge- or cloud-assigned task follows:

CREATED -> PENDING_VALIDATION -> UPLOADING -> QUEUED -> RUNNING -> DOWNLOADING -> COMPLETED

The upload must complete before the task enters its destination compute queue.

The task enters the destination queue according to its queue-entry timestamp and deterministic sequence number.

## 3. CPU Resource Reservation

CPU capacity is reserved only when a task transitions from QUEUED to RUNNING.

The reservation follows the selected CPU allocation tier.

The resource manager maintains the reservation throughout CPU execution.

At compute completion:

1. The CPU reservation is released exactly once.
2. Destination available capacity is updated.
3. The task proceeds to DOWNLOADING if remote output delivery is required.
4. The task proceeds to COMPLETED directly if local execution is used.

Remote download time must not occupy destination CPU capacity in the initial model.

## 4. Deadline Semantics

Task deadlines are absolute simulation timestamps measured from task arrival.

A task waiting in a queue when its deadline expires must not begin execution.

A running task that reaches its deadline is recorded as a deadline miss but continues execution under the initial non-preemptive policy.

A task downloading its result when its deadline expires is also recorded as a deadline miss but continues its transfer.

A task that finishes after its deadline is recorded as completed late, not as an on-time success.

Deadline miss status is recorded independently from the task's execution lifecycle.

## 5. Event Ordering

The pipeline follows the deterministic timestamp and event-priority ordering defined in ADR-001.

Dispatch must be deferred until all events at the current timestamp have been processed in their defined priority order.

Completion callbacks must not directly dispatch new tasks before the current timestamp's deadline and arrival events have been processed.

## 6. Timing Metrics

The simulator must distinguish:

- Task generation time.
- Upload duration.
- Destination queue waiting time.
- CPU execution duration.
- Download duration.
- End-to-end response time.

For local execution, upload and download durations are zero.

For remote execution, end-to-end response time includes upload, queue waiting, CPU execution and download durations.

## 7. Validation Requirements

1. Local tasks do not incur remote communication delays.
2. Remote tasks enter compute queues only after upload completion.
3. Queued tasks do not reserve CPU capacity.
4. Running tasks retain CPU reservations until compute completion.
5. CPU reservations are released before remote download begins.
6. Remote tasks complete only after output delivery.
7. Queued tasks that expire do not start execution.
8. Running tasks can finish late without invalid lifecycle transitions.
9. Deadline misses are recorded independently from task completion.
10. Dispatch follows the complete same-timestamp event ordering.
11. Identical seeds and configurations produce reproducible execution pipelines.

## 8. Consequences

- Communication and computation are represented as distinct stages.
- CPU utilization excludes time spent downloading output.
- End-to-end latency includes all applicable pipeline stages.
- Deadline outcomes remain consistent for queued, running and downloading tasks.
- Baselines and DQN use the same execution pipeline.

## 9. Deferred Extensions

- Task cancellation at deadline.
- Preemptive execution.
- Network bandwidth reservation and contention.
- Parallel upload and download streams.
- Advanced network retransmission protocols.
