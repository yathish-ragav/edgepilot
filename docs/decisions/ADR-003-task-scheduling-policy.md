# ADR-003: Task Scheduling and Queue Management

- **Status:** Accepted
- **Decision date:** 2026-12-02
- **Accepted:** 2026-12-03 by the EdgePilot project owner (EP-003B). The project owner approved remote deadline feasibility and dispatch behavior in EP-012.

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
- Requesting reservations when starting compute and requesting release during validated compute completion.
- Removing expired queue entries.
- Coordinating queue changes with the execution pipeline's task transitions.

The scheduler must not independently override the selected destination or CPU tier.

The safety layer validates decisions. The scheduler alone mutates compute queues. The Resource Manager alone mutates CPU reservations and accounting. The event engine controls phase order, and pipeline handlers coordinate lifecycle transitions under ADR-005.

## 3. Queue Organization

Use one FIFO compute queue per destination instance, keyed by kind and instance ID. The first slice supports local instances.

Order tasks by compute-queue entry timestamp and a monotonically increasing enqueue sequence assigned by the scheduler in deterministic event-processing order. Process same-time local admissions in event sequence order. Each admission sees earlier admissions at that timestamp, and dispatch waits for the arrival phase to close. Local tasks enter on admission. Remote tasks enter on successful upload completion strictly before their deadline. An earlier task arrival can therefore enter behind a later arrival whose upload finishes first.

A task waiting in a queue does not reserve CPU capacity.

## 4. Dispatch Policy

The initial dispatch policy is strict FIFO.

The scheduler considers the task at the head of each destination queue.

A local queue head may start in the dispatch phase when its accepted assignment remains valid, current time is strictly before its deadline, and the Resource Manager grants its requested tier. A prediction of late completion does not block an admitted local task that meets these conditions.

If the head task cannot start because of insufficient CPU capacity, subsequent tasks in that queue must not bypass it.

This introduces head-of-line blocking by design.

Visit destination instances in stable configured order. Dispatch successive eligible heads until the queue is empty or its head is blocked. A blocked head affects only its own queue. The Resource Manager enforces instance capacity under ADR-002.

## 5. Resource Reservation

CPU capacity is reserved only when a task transitions from waiting to running.

The reservation grants the selected tier's fraction of nominal instance capacity. ADR-002 defines reservation identity, duplicate handling, and dispatch rollback.

The resource manager must verify that:

- The destination is available.
- The requested reservation is valid.
- Sufficient CPU capacity exists.
- The reservation does not violate the destination capacity constraint.

A reservation remains active until execution completes.

Resource release must occur exactly once.


## 6. Task Lifecycle

ADR-005 defines valid transitions and independent deadline outcomes. The scheduler enqueues an admitted local task and removes it when it starts or expires. The execution pipeline handles uploads and result delivery under ADR-005. Terminal tasks cannot return to a compute queue.

## 7. Deadline Handling

Deadlines are absolute virtual timestamps. In the deadline phase, remove each expired queued task, including tasks behind the head, and record its expiration through the pipeline. It cannot receive a reservation at or after its deadline. Running tasks retain their fixed grants and may finish late. Deadline estimates can be recorded for diagnostics. Admission validation and the hard local dispatch conditions in §4 govern execution.

Record a read-only remote feasibility estimate at admission and again at dispatch. Project delivery using current CPU grants and their scheduled releases, FIFO entries ahead of the assignment, and known in-flight uploads that will enqueue ahead of it. Use the remaining applicable upload, queue, compute and download timing. Exclude future arrivals. Distinguish an unavailable estimate from predicted lateness. A prediction that the task expires before dispatch is late with no delivery timestamp. Predictions have no effect on eligibility, including for a valid task that can start before its deadline and is predicted to deliver late. Local and remote dispatch follow the hard constraints in §4.

## 8. Completion and Resource Release

A validated compute completion requests release by reservation ID during the completion phase. The Resource Manager performs the release. The pipeline then records local completion or proceeds to result delivery without holding CPU. The event engine finishes deadline and arrival processing before dispatching more work. Known retired completion identities have no scheduling, accounting or outcome effects. Inconsistent live identities stop the run.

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
2. FIFO ordering uses compute-queue entry timestamps. Remote tests include uploads that finish in a different order from original task arrivals.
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
13. Predicted lateness does not block an eligible local head before its deadline.
14. Expiration removes queued entries at any position without changing CPU accounting.
