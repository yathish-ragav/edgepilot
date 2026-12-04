# ADR-001: Simulation Time and Execution Model

- **Status:** Accepted
- **Decision date:** 2026-12-02
- **Decision owner:** EdgePilot project owner
- **Clarifications approved:** 2026-12-03 (EP-003B)
- **Remote execution approved:** EP-012 by the EdgePilot project owner

## 1. Context

EdgePilot models dynamic task arrivals, concurrent task execution, resource contention, communication delays, execution queues and task deadlines.

The simulator must represent asynchronous events while maintaining deterministic event processing, reproducible experiments and accurate resource accounting.

## 2. Options considered

### Option A: Fixed time-step simulation

The simulation advances using a constant time interval.

Advantages:
- Simple time progression.
- Straightforward periodic state updates.
- Familiar integration with time-stepped environments.

Disadvantages:
- Can perform unnecessary updates when nothing happens.
- Event timing accuracy depends on the selected interval.
- Small intervals can increase computational cost.

### Option B: Discrete-event simulation

The simulation advances directly to the next scheduled event.

Advantages:
- Natural representation of asynchronous task arrivals.
- Precise event-based completion and queue updates.
- Avoids unnecessary idle-time updates.
- Supports reproducible event scheduling.

Disadvantages:
- Requires careful event ordering.
- Resource sharing and simultaneous events require explicit semantics.
- RL decision transitions need a well-defined interface.

## 3. Decision

EdgePilot will use a discrete-event simulation engine with virtual time.

The event engine and the reinforcement-learning decision interface will be separate components.

The simulator will process internal events between externally exposed agent decision transitions. The simulator supports deterministic local, edge and cloud assignments through a shared execution core. The learning adapter remains deferred.

The project owner approved the local-first scope and the clarifications below on 2026-12-03. They define instance-scoped FIFO, the same-timestamp phase barrier, and valid local compute completion timestamps.

## 4. Initial event categories

- TaskArrival
- UploadCompletion
- ExecutionCompletion
- DownloadCompletion
- DeadlineExpiration
- ResourceAvailabilityChange
- DispatchDecision

Local and remote execution use the same calendar. Positive uploads and downloads schedule events in the completion phase. Completion-related availability updates belong to the completion phase. Independent availability changes require a later contract for phase placement and effects on active reservations.

## 5. CPU execution and resource sharing

Tasks may execute concurrently at a destination when sufficient CPU capacity is available.

Each running task receives an explicit CPU reservation.

Each destination instance has an independent capacity pool. See ADR-002 for instance identity and reservation accounting.

Let:

- C_j denote the nominal CPU capacity of destination j.
- A_i,j denote the CPU capacity reserved by task i at destination j.
- R_j denote the set of tasks currently executing at destination j.

The initial allocation tiers are:

- Low: 25% of nominal destination capacity.
- Medium: 50% of nominal destination capacity.
- High: 75% of nominal destination capacity.

The resource constraint is:

sum(A_i,j for i in R_j) <= C_j

A task's allocation remains reserved throughout its execution in the initial model.

A task may enter the destination queue when its requested allocation is temporarily unavailable, provided its admission succeeds and it is still before its deadline. Deadline feasibility estimates are diagnostic under ADR-003.

Temporary resource contention is not automatically treated as permanent destination infeasibility.

## 6. Scheduling and preemption

The initial scheduling policy is FIFO.

At each destination instance, dispatch follows strict FIFO by compute-queue entry timestamp and deterministic enqueue sequence. An eligible task behind a capacity-blocked head waits. See ADR-003 for queue and dispatch rules.

The initial model uses non-preemptive execution.

Once a task starts executing, its allocation remains reserved until execution completes.

Preemption, priority scheduling and alternative queue disciplines are deferred to later experimental extensions.


## 7. Simultaneous Event Ordering

Events are ordered using:

1. Event timestamp.
2. Explicit event priority.
3. Monotonically increasing sequence number.

The simulation engine processes events in chronological order.

At each virtual timestamp, events are processed in the following phases:

1. **Completion and resource-release phase**
   - Upload completions.
   - Execution completions.
   - Download completions.
   - CPU resource releases and other completion-related updates.

2. **Deadline phase**
   - Deadline expiration checks for tasks whose deadlines occur at the current timestamp.

3. **Arrival phase**
   - New task arrivals at the current timestamp.

4. **Dispatch phase**
   - Scheduling and dispatch decisions.
   - Dispatch is performed only after all completion, deadline and arrival events at the current timestamp have been processed.

Events with the same timestamp and priority are ordered by their monotonically increasing sequence number.

While a timestamp is open, a handler may schedule events at that timestamp in the active phase or a later phase. Drain newly scheduled events in phase and sequence order before closing the phase. Reject insertions into a closed phase and insertions at a timestamp whose dispatch phase has closed. A calendar insertion cannot reopen a completed phase.

Completion callbacks must not directly dispatch tasks before the current timestamp's completion, deadline and arrival phases have finished.

A task whose execution result is delivered at or before its deadline is considered on time. For local execution, compute completion delivers the result. For remote execution, result delivery requires download completion.

This ordering ensures that a completion occurring exactly at the deadline is processed before deadline expiration.

The sequence number provides deterministic ordering among events with the same timestamp and priority.

## 8. Simulation clock

The simulator uses virtual time.

Simulation time must be monotonic and independent of wall-clock execution time.

All internal durations must use a consistent canonical time unit.

The initial implementation will use seconds internally, with explicit conversions at interfaces and in reports. Reject non-finite timestamps and timestamps earlier than the current virtual time. Compute requires a finite positive duration. Every positive-duration stage requires a finite completion timestamp strictly greater than its start in the simulator’s floating-point representation. Validate compute timing before committing dispatch. A zero-duration transfer completes inline in the initiating handler, preserving the active phase. An upload ending at the deadline records its completion and expires without enqueueing. Delivery exactly at the deadline is MET.

## 9. Consequences

- Event processing must be deterministic.
- CPU reservations must never exceed destination capacity.
- Resource reservations must be released exactly once.
- Queue waiting and execution time must be accounted for separately.
- Deadline checks must use consistent virtual-time semantics.
- Simultaneous events must follow the defined ordering.
- Random event generation must use controlled random generators.
- RL transitions must distinguish agent decisions from internal simulation events.

## 10. Deferred extensions

The following are not part of the initial implementation:

- Task preemption.
- Priority-based scheduling.
- Dynamic CPU reallocation during execution.
- More than three CPU allocation tiers.
- Alternative queue disciplines.
- Advanced multicore scheduling and heterogeneous CPU models.

These may be introduced through separately documented decisions and experiments.

## 11. Validation requirements

The implementation must demonstrate:

1. Identical seeds and configurations produce identical event sequences.
2. Events are processed in chronological order.
3. Simultaneous events follow deterministic tie-breaking.
4. Simulation time never moves backwards.
5. Concurrent CPU allocations never exceed nominal capacity.
6. Resource reservations are released exactly once.
7. FIFO ordering is preserved.
8. Non-preemptive tasks continue until completion.
9. A task completing exactly at its deadline is considered on time.
10. Queue waiting and execution time are accounted for separately. In the remote milestone, account for communication stages separately and reconcile their durations with end-to-end latency.
11. The engine accepts same-time insertions into open phases and rejects past, non-finite and closed-phase insertions.
12. Invalid or unrepresentable compute completions leave no running task or active grant.
