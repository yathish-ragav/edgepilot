# ADR-001: Simulation Time and Execution Model

- **Status:** Accepted
- **Decision date:** 2026-12-02
- **Decision owner:** EdgePilot project owner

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

The simulator will process internal events between externally exposed agent decision transitions.

## 4. Initial event categories

- TaskArrival
- UploadCompletion
- ExecutionCompletion
- DownloadCompletion
- DeadlineExpiration
- ResourceAvailabilityChange
- DispatchDecision

Event categories may be refined as the simulator is implemented.

## 5. CPU execution and resource sharing

Tasks may execute concurrently at a destination when sufficient CPU capacity is available.

Each running task receives an explicit CPU reservation.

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

A task may enter the destination queue when its requested allocation is temporarily unavailable, provided the scheduler and safety layer determine that the task remains feasible.

Temporary resource contention is not automatically treated as permanent destination infeasibility.

## 6. Scheduling and preemption

The initial scheduling policy is FIFO.

Tasks are dispatched in arrival order at each destination.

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

Events scheduled at the current timestamp during event processing must be handled according to their defined priority before dispatch begins.

Completion callbacks must not directly dispatch tasks before the current timestamp's completion, deadline and arrival phases have finished.

A task completing at or before its deadline is considered on time.

This ordering ensures that a completion occurring exactly at the deadline is processed before deadline expiration.

The sequence number provides deterministic ordering among events with the same timestamp and priority.

## 8. Simulation clock

The simulator uses virtual time.

Simulation time must be monotonic and independent of wall-clock execution time.

All internal durations must use a consistent canonical time unit.

The initial implementation will use seconds internally, with explicit conversions at interfaces and in reports.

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
10. Queue waiting, execution time and communication time are accounted for consistently.