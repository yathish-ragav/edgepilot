"""Single-run execution of explicitly assigned local workloads."""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
    TaskStatus,
)
from edgepilot.resource_management import CpuResourceManager, ReleaseOutcome, ResourceSnapshot
from edgepilot.scheduling import DispatchOutcome, FifoTaskScheduler, QueueEntry
from edgepilot.simulation.engine import DiscreteEventEngine, EventPhase, ScheduledEvent


class DeadlineOutcome(StrEnum):
    """Deadline result independent of task execution status."""

    PENDING = "pending"
    MET = "met"
    MISSED = "missed"
    NOT_APPLICABLE = "not_applicable"


class PipelineInvariantError(RuntimeError):
    """An inconsistent simulation state or unconfirmed cleanup stopped the run."""


@dataclass(frozen=True, slots=True)
class LocalAssignment:
    """A task and its explicitly selected local instance and CPU tier."""

    task: Task
    destination: DestinationInstance
    tier: CpuAllocationTier


@dataclass(frozen=True, slots=True)
class TaskExecutionSnapshot:
    """Raw local execution state, with timestamps in virtual seconds."""

    assignment: LocalAssignment
    status: TaskStatus = TaskStatus.CREATED
    deadline_outcome: DeadlineOutcome = DeadlineOutcome.PENDING
    compute_queue_entry_time_s: float | None = None
    execution_start_time_s: float | None = None
    terminal_time_s: float | None = None
    reservation_id: str | None = None
    allocated_cpu_cycles_per_s: float | None = None
    failure_reason: str | None = None


@dataclass(frozen=True, slots=True)
class _Arrival:
    task_id: str


@dataclass(frozen=True, slots=True)
class _Deadline:
    task_id: str


@dataclass(frozen=True, slots=True)
class _Completion:
    task_id: str
    reservation_id: str


@dataclass(frozen=True, slots=True)
class _Dispatch:
    pass


_Event = _Arrival | _Deadline | _Completion | _Dispatch
_TERMINAL = frozenset(
    {TaskStatus.COMPLETED, TaskStatus.EXPIRED, TaskStatus.REJECTED, TaskStatus.FAILED}
)


class _RunState(StrEnum):
    NEW = "new"
    SUBMITTING = "submitting"
    READY = "ready"
    RUNNING = "running"
    DRAINED = "drained"
    STOPPED = "stopped"


def _timestamp(value: float, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number of seconds")
    try:
        timestamp = float(value)
    except OverflowError as error:
        raise ValueError(f"{field} must be finite") from error
    if not math.isfinite(timestamp) or timestamp < 0 or timestamp != value:
        raise ValueError(f"{field} must be finite, non-negative and exactly representable")
    return timestamp


class LocalExecutionPipeline:
    """Own one deterministic run with explicitly assigned local tasks.

    Configure CPU rates in cycles per second. Destinations dispatch in mapping
    iteration order. Submit one complete workload before running; submission
    order breaks ties among arrivals. A successful or stopped run is single-use.
    Handler errors propagate, with snapshots available for inspection.
    """

    def __init__(self, capacities: Mapping[DestinationInstance, float]) -> None:
        capacities = dict(capacities)
        for destination in capacities:
            if (
                not isinstance(destination, DestinationInstance)
                or destination.kind is not ExecutionDestination.LOCAL
            ):
                raise ValueError("capacities must use local DestinationInstance keys")
        self._resources = CpuResourceManager(capacities)
        self._scheduler = FifoTaskScheduler(self._resources, capacities)
        self._engine: DiscreteEventEngine[_Event] = DiscreteEventEngine()
        self._tasks: dict[str, TaskExecutionSnapshot] = {}
        self._state = _RunState.NEW
        self._dispatch_pending = False

    def submit(self, workload: Iterable[LocalAssignment]) -> None:
        """Validate the complete workload before publishing tasks or events.

        Invalid batches raise ValueError and can be replaced with a fresh batch.
        Tasks must target the configured local instance matching their device ID.
        """
        if self._state is not _RunState.NEW:
            raise RuntimeError(
                "submit is only available before a workload is accepted or in progress"
            )

        self._state = _RunState.SUBMITTING
        try:
            records: dict[str, TaskExecutionSnapshot] = {}
            for assignment in workload:
                self._validate_assignment(assignment)
                task_id = assignment.task.task_id
                if task_id in records:
                    raise ValueError(f"duplicate task ID: {task_id!r}")
                records[task_id] = TaskExecutionSnapshot(assignment)

            # Stage the initial calendar so even an insertion failure leaves the
            # pipeline available for a fresh submission.
            engine: DiscreteEventEngine[_Event] = DiscreteEventEngine()
            for task_id, record in records.items():
                task = record.assignment.task
                engine.schedule(task.arrival_time_s, EventPhase.ARRIVAL, _Arrival(task_id))
                engine.schedule(task.deadline_time_s, EventPhase.DEADLINE, _Deadline(task_id))
        except BaseException:
            self._state = _RunState.NEW
            raise
        self._engine = engine
        self._tasks = records
        self._state = _RunState.READY

    def _validate_assignment(self, assignment: LocalAssignment) -> None:
        if not isinstance(assignment, LocalAssignment) or not isinstance(assignment.task, Task):
            raise ValueError("workload entries must be LocalAssignment objects containing a Task")
        task = assignment.task
        for identifier in (task.task_id, task.device_id):
            if not isinstance(identifier, str) or not identifier.strip():
                raise ValueError("task_id and device_id must be non-empty strings")

        destination = assignment.destination
        if (
            not isinstance(destination, DestinationInstance)
            or destination.kind is not ExecutionDestination.LOCAL
        ):
            raise ValueError("assignment must target a local DestinationInstance")
        if destination.instance_id != task.device_id:
            raise ValueError("local destination must match the task's device_id")
        self._resources.snapshot(destination)
        if not isinstance(assignment.tier, CpuAllocationTier):
            raise ValueError("tier must be a CpuAllocationTier")

        arrival = _timestamp(task.arrival_time_s, "arrival_time_s")
        deadline = _timestamp(task.deadline_time_s, "deadline_time_s")
        if deadline <= arrival:
            raise ValueError("deadline must be strictly after arrival")
        # Task validates the ranges; bool is accepted by its numeric checks.
        for value in (
            task.required_cpu_cycles,
            task.input_data_bits,
            task.output_data_bits,
            task.priority,
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("task CPU cycles, data sizes and priority must be numeric")

    def snapshots(self) -> tuple[TaskExecutionSnapshot, ...]:
        """Return immutable snapshots in submission order, including during a stopped run."""
        return tuple(self._tasks.values())

    def resource_snapshots(self) -> tuple[ResourceSnapshot, ...]:
        """Return resource accounting snapshots in configured destination order."""
        return tuple(self._resources.snapshot(item) for item in self._scheduler.destinations)

    def run(self) -> tuple[TaskExecutionSnapshot, ...]:
        """Drain a submitted workload once and return its terminal snapshots."""
        if self._state is not _RunState.READY:
            raise RuntimeError("run requires a submitted workload that has not started")
        self._state = _RunState.RUNNING
        try:
            self._engine.run(self._handle_event)
            self._validate_drained()
        except BaseException:
            self._state = _RunState.STOPPED
            raise
        self._state = _RunState.DRAINED
        return self.snapshots()

    def _validate_drained(self) -> None:
        if self._dispatch_pending or any(
            record.status not in _TERMINAL or record.deadline_outcome is DeadlineOutcome.PENDING
            for record in self._tasks.values()
        ):
            raise PipelineInvariantError("calendar drained with unfinished execution")
        for pool in self.resource_snapshots():
            if self._scheduler.waiting(pool.destination) or (
                pool.allocated_cpu_cycles_per_s != 0
                or pool.available_cpu_cycles_per_s != pool.nominal_cpu_cycles_per_s
            ):
                raise PipelineInvariantError("calendar drained with queued work or held CPU")

    def _handle_event(self, event: ScheduledEvent[_Event]) -> None:
        payload = event.payload
        if isinstance(payload, _Dispatch):
            self._dispatch_pending = False
            for destination in self._scheduler.destinations:
                self._dispatch(destination, event.timestamp_s)
            return

        record = self._tasks.get(payload.task_id)
        if record is None:
            raise PipelineInvariantError(f"event refers to unknown task {payload.task_id!r}")
        if isinstance(payload, _Arrival):
            self._arrive(record, event.timestamp_s)
        elif isinstance(payload, _Deadline):
            self._deadline(record, event.timestamp_s)
        else:
            self._complete(record, payload, event.timestamp_s)

    def _request_dispatch(self, now_s: float) -> None:
        if not self._dispatch_pending:
            self._engine.schedule(now_s, EventPhase.DISPATCH, _Dispatch())
            self._dispatch_pending = True

    def _arrive(self, record: TaskExecutionSnapshot, now_s: float) -> None:
        assignment = record.assignment
        task = assignment.task
        if record.status is not TaskStatus.CREATED or now_s != task.arrival_time_s:
            raise PipelineInvariantError(f"invalid arrival for {task.task_id!r}")
        pending = replace(record, status=TaskStatus.PENDING_VALIDATION)
        queued = replace(pending, status=TaskStatus.QUEUED, compute_queue_entry_time_s=now_s)
        # The batch already passed local admission validation. Enqueue is the
        # synchronous commit of that admission.
        self._tasks[task.task_id] = pending
        self._scheduler.enqueue(task, assignment.destination, assignment.tier, now_s)
        self._tasks[task.task_id] = queued
        self._request_dispatch(now_s)

    def _queued_record(self, entry: QueueEntry) -> TaskExecutionSnapshot:
        record = self._tasks.get(entry.task.task_id)
        if (
            record is None
            or record.status is not TaskStatus.QUEUED
            or record.assignment.task is not entry.task
            or record.assignment.destination != entry.destination
            or record.assignment.tier is not entry.tier
            or record.compute_queue_entry_time_s != entry.compute_queue_entry_time_s
        ):
            raise PipelineInvariantError(f"inconsistent queue entry for {entry.task.task_id!r}")
        return record

    def _dispatch(self, destination: DestinationInstance, now_s: float) -> None:
        while waiting := self._scheduler.waiting(destination):
            head = waiting[0]
            record = self._queued_record(head)
            task = head.task
            if not head.compute_queue_entry_time_s <= now_s < task.deadline_time_s:
                raise PipelineInvariantError(f"invalid dispatch time for {task.task_id!r}")
            pool = self._resources.snapshot(destination)
            rate = pool.nominal_cpu_cycles_per_s * head.tier.fraction
            duration = task.required_cpu_cycles / rate
            completion = now_s + duration
            if (
                not math.isfinite(duration)
                or duration <= 0
                or not (math.isfinite(completion) and completion > now_s)
            ):
                raise ValueError(f"invalid or unrepresentable compute timing for {task.task_id!r}")

            result = self._scheduler.try_dispatch(destination, now_s, provisional=True)
            if result.outcome is DispatchOutcome.INSUFFICIENT_CAPACITY:
                return
            if result.outcome is not DispatchOutcome.DISPATCHED:
                raise PipelineInvariantError(f"unexpected dispatch outcome for {task.task_id!r}")
            try:
                grant = result.reservation
                if (
                    result.entry is not head
                    or grant is None
                    or grant.task_id != task.task_id
                    or grant.destination != destination
                    or grant.reserved_at_s != now_s
                    or grant.allocated_cpu_cycles_per_s != rate
                ):
                    raise PipelineInvariantError(f"invalid CPU grant for {task.task_id!r}")
                self._tasks[task.task_id] = replace(
                    record,
                    status=TaskStatus.RUNNING,
                    execution_start_time_s=now_s,
                    reservation_id=grant.reservation_id,
                    allocated_cpu_cycles_per_s=rate,
                )
                self._engine.schedule(
                    completion,
                    EventPhase.COMPLETION,
                    _Completion(task.task_id, grant.reservation_id),
                )
            except BaseException:
                self._tasks[task.task_id] = record
                try:
                    restored = self._scheduler.rollback_dispatch(result)
                except BaseException as error:
                    raise PipelineInvariantError(
                        f"could not confirm dispatch rollback for {task.task_id!r}"
                    ) from error
                if restored is not head:
                    raise PipelineInvariantError(
                        f"rollback restored the wrong entry for {task.task_id!r}"
                    ) from None
                raise

            # The scheduler guarantees finalization for this exact unresolved
            # result. A violation after calendar insertion is fatal.
            try:
                self._scheduler.finalize_dispatch(result)
            except BaseException as error:
                raise PipelineInvariantError(
                    f"could not finalize dispatch for {task.task_id!r}"
                ) from error

    def _deadline(self, record: TaskExecutionSnapshot, now_s: float) -> None:
        task = record.assignment.task
        if record.status in _TERMINAL:
            return
        if now_s != task.deadline_time_s:
            raise PipelineInvariantError(f"invalid deadline event time for {task.task_id!r}")
        if record.status is TaskStatus.RUNNING:
            if record.deadline_outcome is DeadlineOutcome.PENDING:
                self._tasks[task.task_id] = replace(record, deadline_outcome=DeadlineOutcome.MISSED)
            return
        if record.status is not TaskStatus.QUEUED:
            raise PipelineInvariantError(f"invalid deadline state for {task.task_id!r}")

        expired = self._scheduler.expire_waiting(record.assignment.destination, now_s)
        for entry in expired:
            waiting = self._queued_record(entry)
            self._tasks[entry.task.task_id] = replace(
                waiting,
                status=TaskStatus.EXPIRED,
                deadline_outcome=DeadlineOutcome.MISSED,
                terminal_time_s=now_s,
            )
        if self._tasks[task.task_id].status is not TaskStatus.EXPIRED:
            raise PipelineInvariantError(f"expired task missing from queue: {task.task_id!r}")
        self._request_dispatch(now_s)

    def _complete(self, record: TaskExecutionSnapshot, payload: _Completion, now_s: float) -> None:
        if record.status in _TERMINAL:
            return
        task = record.assignment.task
        start = record.execution_start_time_s
        rate = record.allocated_cpu_cycles_per_s
        if (
            record.status is not TaskStatus.RUNNING
            or record.reservation_id != payload.reservation_id
            or start is None
            or rate is None
            or now_s != start + task.required_cpu_cycles / rate
        ):
            raise PipelineInvariantError(f"invalid compute completion for {task.task_id!r}")

        late = now_s > task.deadline_time_s
        expected_outcome = DeadlineOutcome.MISSED if late else DeadlineOutcome.PENDING
        if record.deadline_outcome is not expected_outcome:
            raise PipelineInvariantError(f"inconsistent deadline outcome for {task.task_id!r}")
        outcome = DeadlineOutcome.MISSED if late else DeadlineOutcome.MET
        completed = replace(
            record, status=TaskStatus.COMPLETED, deadline_outcome=outcome, terminal_time_s=now_s
        )
        try:
            released = self._scheduler.release_completed(payload.reservation_id)
        except Exception as error:
            raise PipelineInvariantError(
                f"could not confirm CPU release for {task.task_id!r}"
            ) from error
        if released is not ReleaseOutcome.RELEASED:
            raise PipelineInvariantError(f"CPU release for {task.task_id!r} returned {released}")
        self._tasks[task.task_id] = completed
        self._request_dispatch(now_s)
