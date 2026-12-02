# ADR-003: Task Scheduling and Queue Management

- **Status:** Proposed
- **Decision date:** 2026-12-02

## 1. Context

EdgePilot must coordinate task dispatch and execution across local devices, edge servers and remote cloud infrastructure.

The scheduler must respect destination capacity, task ordering, execution constraints and deadline requirements.

Scheduling must remain independent of the reinforcement-learning policy so that learned and deterministic policies use the same execution infrastructure.

## 2. Scheduling Responsibilities

The scheduler is responsible for:

- Receiving tasks approved for execution.
- Associating tasks with their selected destination.
- Managing destination-specific waiting queues.
- Dispatching tasks when sufficient CPU capacity becomes available.
- Starting task execution.
- Responding to execution-completion events.
- Releasing CPU reservations.
- Recording task lifecycle transitions.

The scheduler must not independently override the selected destination or CPU tier.

The safety layer validates decisions, while the resource manager maintains resource availability and reservations.

## 3. Queue Organization

The initial model uses one logical FIFO waiting queue per execution destination.

The destinations are:

- Local device.
- Edge server.
- Remote cloud.

Tasks are ordered by their accepted queue-entry time.

A monotonically increasing sequence number resolves tasks entering a queue at the same virtual timestamp.

A task waiting in a queue does not reserve CPU capacity.

## 4. Dispatch Policy

The initial dispatch policy is strict FIFO.

The scheduler considers the task at the head of each destination queue.

A task may start execution only when its requested CPU reservation is available and its dispatch feasibility checks pass.

If the head task cannot start because of insufficient CPU capacity, subsequent tasks in that queue must not bypass it.

This introduces head-of-line blocking by design.

The scheduler must not allocate more CPU capacity than the destination provides.

## 5. Resource Reservation

CPU capacity is reserved only when a task transitions from waiting to running.

The reservation equals the task's selected CPU allocation tier.

The resource manager must verify that:

- The destination is available.
- The requested reservation is valid.
- Sufficient CPU capacity exists.
- The reservation does not violate the destination capacity constraint.

A reservation remains active until execution completes.

Resource release must occur exactly once.


## 6. Task Lifecycle

The task lifecycle must represent local execution and remote offloading explicitly.

The initial task states are:

- CREATED
- PENDING_VALIDATION
- UPLOADING
- QUEUED
- RUNNING
- DOWNLOADING
- COMPLETED
- FAILED
- EXPIRED
- REJECTED

The expected local execution path is:

CREATED -> PENDING_VALIDATION -> QUEUED -> RUNNING -> COMPLETED

The expected remote execution path is:

CREATED -> PENDING_VALIDATION -> UPLOADING -> QUEUED -> RUNNING -> DOWNLOADING -> COMPLETED

State transitions must be explicit and validated.

A remote task must complete its upload before entering its destination compute queue.

A task must not execute before its decision and resource allocation have been accepted.

A task waiting in a queue must not reserve CPU capacity.

A running task must retain its CPU reservation until compute completion.

A completed task must not return to the waiting queue.

Tasks that expire before execution must not receive a CPU reservation.

## 7. Deadline Handling

Task deadlines are represented using absolute simulation timestamps.

The deadline is measured from the task's arrival time.

The scheduler and safety layer must distinguish:

- Upload time.
- Queue waiting time.
- CPU execution time.
- Download time.
- Total end-to-end response time.

A task that has not started CPU execution when its deadline expires must not begin execution.

This includes tasks that are still uploading or waiting in a destination queue.

Such tasks must transition to EXPIRED, and any pending upload activity must be cancelled or terminated consistently.

A task already executing when its deadline expires is recorded as a deadline miss but continues execution under the initial non-preemptive policy.

A task downloading its result when its deadline expires is also recorded as a deadline miss but continues its download.

Deadline miss status must be recorded independently from the task lifecycle state.

A task that eventually finishes after its deadline is recorded as COMPLETED with its deadline-miss indicator set.

A task completing at or before its deadline is considered on time.

Before dispatch, the scheduler must re-evaluate deadline feasibility using the current simulation time, expected remaining queue delay, communication requirements and execution time.

Initial admission feasibility does not guarantee dispatch-time feasibility.

## 8. Completion and Resource Release

The execution pipeline must distinguish computation completion from end-to-end task completion.

When an execution-completion event occurs:

1. The task's CPU reservation is released exactly once.
2. Destination available capacity is updated.
3. If the task is assigned to an edge or cloud destination, it transitions to DOWNLOADING.
4. If the task is assigned to local execution, it transitions directly to COMPLETED.
5. The task's execution metrics are recorded.

A remote task transitions to COMPLETED only after its output download finishes successfully.

Remote download activity must not retain the destination CPU reservation in the initial model.

After resource release, the simulation engine completes the current timestamp's remaining event phases before the scheduler performs dispatch, following ADR-001.

The scheduler and resource manager must prevent duplicate resource release.

Task completion, deadline status and resource accounting must be recorded consistently.


## 9. Deferred Scheduling Extensions

The initial implementation excludes:

- Resource-aware queue backfilling.
- Priority-based scheduling.
- Earliest-deadline-first scheduling.
- Shortest-job-first scheduling.
- Preemptive execution.
- Dynamic CPU reallocation.
- Queue migration between destinations.

These extensions may be introduced through separate decisions and controlled experiments.

## 10. Consequences

- Scheduling behavior is deterministic.
- Each destination has an independently managed FIFO queue.
- Resource reservations are explicit.
- Head-of-line blocking is measurable.
- The RL policy remains separate from execution mechanics.
- Baseline policies can reuse the same scheduler.
- Deadline and resource feasibility can be tested independently.

## 11. Validation Requirements

1. Tasks enter the correct destination queue.
2. FIFO ordering is preserved.
3. Equal-time queue arrivals use deterministic sequence ordering.
4. A blocked queue head prevents subsequent tasks from bypassing it.
5. Queued tasks do not reserve CPU capacity.
6. Dispatch occurs only when sufficient CPU capacity is available.
7. Resource reservations never exceed nominal destination capacity.
8. Resource reservations are released exactly once.
9. Expired tasks do not start execution.
10. Completion and deadline events follow ADR-001 ordering.
11. Task lifecycle transitions remain valid.
12. Identical seeds and configurations produce reproducible scheduling outcomes.