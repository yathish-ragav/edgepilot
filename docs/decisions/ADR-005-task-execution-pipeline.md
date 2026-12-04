
# ADR-005: End-to-End Task Execution Pipeline

- **Status:** Proposed
- **Decision date:** 2026-12-03
- **Decision owner:** EdgePilot project owner
- **Local execution subset approved:** 2026-12-03 by the EdgePilot project owner (EP-003B)
- **Remote execution subset approved:** EP-012 by the EdgePilot project owner

## 1. Context

EdgePilot supports local execution and remote task offloading to edge and cloud destinations.

A remote task requires communication, destination queueing, CPU execution and result delivery.

The simulation must represent these stages explicitly so that latency, resource utilization, energy consumption and deadline outcomes are accounted for consistently.

## 2. Proposed Execution Pipeline

The approved local and remote subsets cover §§2–7 for the deterministic execution paths described below. The local adapter preserves the existing Python snapshot and assignment APIs, scenario v1, CLI, metrics and result format. Modeled stage failures remain an extension.

### 2.1 Local Execution

A locally assigned task follows:

CREATED -> PENDING_VALIDATION -> QUEUED -> RUNNING -> COMPLETED

Validate synchronously at arrival. Admission resolves the originating local device instance, then enqueues the task. Denied admission yields REJECTED with a reason. Dispatch follows ADR-003, including permission to start an admitted task before its deadline when predicted to finish late. Local execution has no transfer stages.

| Local state | Trigger | Next state and effects |
| --- | --- | --- |
| CREATED | Arrival | PENDING_VALIDATION. Register the task and deadline. |
| PENDING_VALIDATION | Admission approved | QUEUED. Enqueue on the originating device instance. |
| PENDING_VALIDATION | Admission denied | REJECTED. Record the reason. |
| QUEUED | Successful dispatch | RUNNING. Commit the fixed grant and completion event. |
| QUEUED | Deadline | EXPIRED. Remove the queue entry and record a deadline miss. |
| RUNNING | Deadline | RUNNING. Record a miss and retain the grant. |
| RUNNING | Compute completes | COMPLETED. Release once and deliver the result. |
| RUNNING | Modeled compute failure | FAILED. Release once and record the reason. Failure injection can follow the initial local path. |

Terminal execution states have no outgoing transitions. Validate completion events against the active task stage and execution token before applying effects. Stale or duplicate events leave the queue, reservation ledger and outcome records unchanged.

### 2.2 Remote Execution

An edge- or cloud-assigned task follows:

CREATED -> PENDING_VALIDATION -> UPLOADING -> QUEUED -> RUNNING -> DOWNLOADING -> COMPLETED

Validate assignment structure and configured endpoints before submission commits. At arrival, an absent route between configured endpoints rejects the task with a reason and a NOT_APPLICABLE deadline outcome. ADR-006 supplies independent directional durations. Positive transfers require finite, advancing completion timestamps. Complete zero-duration transfers inline under ADR-001.

Upload must finish strictly before the deadline to enter the destination FIFO. Queue order uses upload completion time and deterministic enqueue sequence. The pipeline records immutable snapshots of upload start and completion, queue entry, compute start and completion, download start and completion, terminal time, and deadline outcome. Admission and dispatch estimates follow ADR-003.

Each upload or download receives a unique token. Retire it on logical cancellation or validated completion. A completion carrying a known retired transfer identity is harmless. An inconsistent live task, stage, token, or completion timestamp stops the run.

## 3. CPU Resource Reservation

CPU capacity is reserved only when a task transitions from QUEUED to RUNNING.

The reservation follows the selected CPU allocation tier.

The scheduler requests reservation and release. The Resource Manager alone mutates the ledger and holds the fixed reservation throughout compute, subject to cleanup on modeled compute failure. ADR-002 defines atomic dispatch and release results.

At compute completion:

1. The CPU reservation is released exactly once.
2. Destination available capacity is updated.
3. The task proceeds to DOWNLOADING if remote output delivery is required.
4. The task proceeds to COMPLETED directly if local execution is used.

Remote download time must not occupy destination CPU capacity in the initial model.

## 4. Deadline Semantics

Task deadlines are absolute virtual timestamps strictly after task arrival. Convert a relative deadline budget to an absolute timestamp once at task creation.

A task waiting in a queue when its deadline expires must not begin execution.

A running task that reaches its deadline is recorded as a deadline miss but continues execution under the initial non-preemptive policy.

A task still uploading at its deadline expires and retires the upload token. Its pending calendar event has no effects. If upload completes exactly at the deadline, record the completion timestamp and expire the task without enqueueing. A task already downloading records a miss and continues delivery.

Record deadline outcome independently from execution status. Use PENDING until the deadline result is known. Successful result delivery at or before the deadline is MET. An admitted task with no result at its deadline is MISSED, including expiration or failure exactly at the deadline. A task can be COMPLETED or FAILED while retaining a previously recorded MISSED outcome. Rejection at admission or terminal failure strictly before the deadline uses NOT_APPLICABLE for the deadline outcome while retaining its execution status and reason. Report these outcomes separately.

## 5. Event Ordering

The pipeline follows the deterministic timestamp and event-priority ordering defined in ADR-001.

Dispatch follows the completion and release, deadline, and arrival phases. Events inserted at the current timestamp follow ADR-001's open-phase rules. An expired queue entry cannot use capacity released at the same timestamp.

Completion callbacks must not directly dispatch new tasks before the current timestamp's deadline and arrival events have been processed.

Confirm CPU release exactly once at compute completion before starting remote download. Preserve provisional dispatch rollback when a compute completion event fails to register before publication. Uncertain release or rollback, partial runtime event or queue publication, and invalid runtime stage timing stop the run. Preserve inspection snapshots and avoid retrying uncertain cleanup or returning successful results.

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
12. Local delivery exactly at the deadline is MET.
13. Stale or duplicate completion has no queue, CPU or outcome effects.

Verify these requirements through mixed workloads, analytical timings, FIFO and deadline boundaries, cancellation, inline transfers, deterministic replay, and fault injection.

## 8. Consequences

- Communication and computation are represented as distinct stages.
- CPU utilization excludes time spent downloading output.
- End-to-end latency includes all applicable pipeline stages.
- Deadline outcomes remain consistent for queued, running and downloading tasks.
- Baselines and DQN use the same execution pipeline.

## 9. Deferred Extensions

- Modeled transport and compute failures.
- Cancellation of running compute at deadline.
- Preemptive execution.
- Network bandwidth reservation and contention.
- Multiple streams within one logical transfer.
- Advanced network retransmission protocols.
