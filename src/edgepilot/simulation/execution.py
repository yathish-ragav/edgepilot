"""Shared deterministic local, edge and cloud execution."""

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
from edgepilot.networking import LinkKey, StaticNetwork
from edgepilot.resource_management import CpuResourceManager, ReleaseOutcome, ResourceSnapshot
from edgepilot.safety.actions import Action, rejection_reason, validate_timing
from edgepilot.scheduling import DispatchOutcome, FifoTaskScheduler, QueueEntry
from edgepilot.simulation.engine import DiscreteEventEngine, EventPhase, ScheduledEvent
from edgepilot.simulation.feasibility import (
    FeasibilityEstimate,
    FeasibilityOutcome,
    ProjectedCompute,
    estimate_delivery,
    stage_end,
)
from edgepilot.simulation.policy import Candidate, Observation, Policy


class DeadlineOutcome(StrEnum):
    """Deadline result independent of task execution status."""

    PENDING = "pending"
    MET = "met"
    MISSED = "missed"
    NOT_APPLICABLE = "not_applicable"


class PipelineInvariantError(RuntimeError):
    """An inconsistent simulation state or unconfirmed cleanup stopped the run."""


@dataclass(frozen=True, slots=True)
class ExecutionAssignment:
    """A task and its explicitly selected destination and CPU tier."""

    task: Task
    destination: DestinationInstance
    tier: CpuAllocationTier


@dataclass(frozen=True, slots=True)
class ExecutionSnapshot:
    """Raw execution state, with timestamps in virtual seconds.

    With assignment_selected false, the assignment holds the task and its origin
    for bookkeeping before a policy returns a structurally complete proposal.
    """

    assignment: ExecutionAssignment
    status: TaskStatus = TaskStatus.CREATED
    deadline_outcome: DeadlineOutcome = DeadlineOutcome.PENDING
    compute_queue_entry_time_s: float | None = None
    execution_start_time_s: float | None = None
    terminal_time_s: float | None = None
    reservation_id: str | None = None
    allocated_cpu_cycles_per_s: float | None = None
    failure_reason: str | None = None
    upload_start_time_s: float | None = None
    upload_completion_time_s: float | None = None
    compute_completion_time_s: float | None = None
    download_start_time_s: float | None = None
    download_completion_time_s: float | None = None
    upload_token: int | None = None
    download_token: int | None = None
    admission_estimate: FeasibilityEstimate | None = None
    dispatch_estimate: FeasibilityEstimate | None = None
    assignment_selected: bool = True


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
class _TransferCompletion:
    task_id: str
    token: int
    stage: TaskStatus


@dataclass(frozen=True, slots=True)
class _Dispatch:
    pass


_Event = _Arrival | _Deadline | _Completion | _TransferCompletion | _Dispatch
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


class _ExecutionCore:
    """Own one deterministic run with explicitly assigned tasks.

    Configure CPU rates in cycles per second. Destinations dispatch in mapping
    iteration order. Submit one complete workload before running; submission
    order breaks ties among arrivals. A successful or stopped run is single-use.
    Handler errors propagate, with snapshots available for inspection.
    """

    def __init__(
        self,
        capacities: Mapping[DestinationInstance, float],
        network: StaticNetwork | None = None,
        *,
        policy: Policy | None = None,
    ) -> None:
        capacities = dict(capacities)
        if network is None:
            network = StaticNetwork(capacities, ())
        if not isinstance(network, StaticNetwork) or set(network.destinations) != set(capacities):
            raise ValueError("network destinations must match configured CPU destinations")
        self._network = network
        self._policy = policy
        self._active_transfers: dict[int, tuple[_TransferCompletion, float]] = {}
        self._retired_transfers: dict[int, _TransferCompletion] = {}
        self._next_transfer_token = 1
        self._running: dict[str, float] = {}
        self._resources = CpuResourceManager(capacities)
        self._scheduler = FifoTaskScheduler(self._resources, capacities)
        self._engine: DiscreteEventEngine[_Event] = DiscreteEventEngine()
        self._tasks: dict[str, ExecutionSnapshot] = {}
        self._state = _RunState.NEW
        self._dispatch_pending = False
        self._paused_arrival: ScheduledEvent[_Event] | None = None
        self._paused_observation: Observation | None = None

    def _submit(self, workload: Iterable[ExecutionAssignment]) -> None:
        """Validate the complete workload before publishing tasks or events.

        Invalid batches raise ValueError and can be replaced with a fresh batch.
        Tasks must have configured origins and destinations.
        """
        if self._state is not _RunState.NEW:
            raise RuntimeError(
                "submit is only available before a workload is accepted or in progress"
            )

        self._state = _RunState.SUBMITTING
        try:
            records: dict[str, ExecutionSnapshot] = {}
            for assignment in workload:
                self._validate_assignment(assignment)
                task_id = assignment.task.task_id
                if task_id in records:
                    raise ValueError(f"duplicate task ID: {task_id!r}")
                records[task_id] = ExecutionSnapshot(
                    assignment, assignment_selected=self._policy is None
                )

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

    def _validate_assignment(self, assignment: ExecutionAssignment) -> None:
        if not isinstance(assignment, ExecutionAssignment) or not isinstance(assignment.task, Task):
            raise ValueError(
                "workload entries must be ExecutionAssignment objects containing a Task"
            )
        task = assignment.task
        for identifier in (task.task_id, task.device_id):
            if not isinstance(identifier, str) or not identifier.strip():
                raise ValueError("task_id and device_id must be non-empty strings")

        destination = assignment.destination
        origin = DestinationInstance(ExecutionDestination.LOCAL, task.device_id)
        if not isinstance(destination, DestinationInstance):
            raise ValueError("assignment must target a DestinationInstance")
        if destination.kind is ExecutionDestination.LOCAL and destination != origin:
            raise ValueError("local destination must match the task's device_id")
        self._resources.snapshot(destination)
        self._resources.snapshot(origin)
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

    def _execution_snapshots(self) -> tuple[ExecutionSnapshot, ...]:
        """Return immutable snapshots in submission order, including during a stopped run."""
        return tuple(self._tasks.values())

    def resource_snapshots(self) -> tuple[ResourceSnapshot, ...]:
        """Return resource accounting snapshots in configured destination order."""
        return tuple(self._resources.snapshot(item) for item in self._scheduler.destinations)

    def _run(self) -> None:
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

    def _validate_drained(self) -> None:
        if (
            self._dispatch_pending
            or self._active_transfers
            or self._running
            or any(
                record.status not in _TERMINAL or record.deadline_outcome is DeadlineOutcome.PENDING
                for record in self._tasks.values()
            )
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
        elif isinstance(payload, _TransferCompletion):
            self._transfer_complete(record, payload, event.timestamp_s)
        else:
            self._complete(record, payload, event.timestamp_s)

    def _request_dispatch(self, now_s: float) -> None:
        if not self._dispatch_pending:
            self._engine.schedule(now_s, EventPhase.DISPATCH, _Dispatch())
            self._dispatch_pending = True

    def _arrive(self, record: ExecutionSnapshot, now_s: float) -> None:
        assignment = record.assignment
        task = assignment.task
        if record.status is not TaskStatus.CREATED or now_s != task.arrival_time_s:
            raise PipelineInvariantError(f"invalid arrival for {task.task_id!r}")
        pending = replace(record, status=TaskStatus.PENDING_VALIDATION)
        action = Action(assignment.destination, assignment.tier)
        if self._policy is not None:
            observation = self._paused_observation or self._observe(task, now_s)
            self._paused_observation = None
            action = self._policy.select(observation)
            if (
                isinstance(action, Action)
                and isinstance(action.destination, DestinationInstance)
                and isinstance(action.tier, CpuAllocationTier)
            ):
                assignment = ExecutionAssignment(task, action.destination, action.tier)
                pending = replace(pending, assignment=assignment, assignment_selected=True)

        reason = rejection_reason(task, action, self._network)
        upload_end = None
        if reason is None and self._policy is not None:
            assert action is not None
            nominal = self._resources.snapshot(assignment.destination).nominal_cpu_cycles_per_s
            try:
                upload_end = validate_timing(task, action, self._network, nominal)
            except (ArithmeticError, ValueError) as error:
                reason = str(error)
        if reason is not None:
            self._tasks[task.task_id] = replace(
                pending,
                status=TaskStatus.REJECTED,
                deadline_outcome=DeadlineOutcome.NOT_APPLICABLE,
                terminal_time_s=now_s,
                failure_reason=reason,
                admission_estimate=FeasibilityEstimate(FeasibilityOutcome.UNAVAILABLE),
            )
            return

        self._tasks[task.task_id] = pending
        if assignment.destination.kind is ExecutionDestination.LOCAL:
            self._enqueue(pending, now_s)
            return

        if upload_end is None:
            key = LinkKey(task.device_id, assignment.destination)
            duration = self._network.upload_duration_s(key, task.input_data_bits)
            upload_end = stage_end(now_s, duration, "upload", task.task_id)
        pending = replace(pending, admission_estimate=self._estimate(pending, now_s, upload_end))
        self._start_transfer(pending, TaskStatus.UPLOADING, now_s, upload_end)

    def _observe(self, task: Task, now_s: float) -> Observation:
        candidates = []
        for destination in self._scheduler.destinations:
            nominal = self._resources.snapshot(destination).nominal_cpu_cycles_per_s
            for tier in CpuAllocationTier:
                action = Action(destination, tier)
                if rejection_reason(task, action, self._network) is not None:
                    continue
                try:
                    ready_s = validate_timing(task, action, self._network, nominal)
                except (ArithmeticError, ValueError):
                    continue
                record = ExecutionSnapshot(ExecutionAssignment(task, destination, tier))
                estimate = self._estimate(record, now_s, ready_s)
                candidates.append(Candidate(action, estimate))
        return Observation(task, now_s, self._scheduler.destinations, tuple(candidates))

    def _enqueue(self, record: ExecutionSnapshot, now_s: float) -> None:
        assignment = record.assignment
        task = assignment.task
        queued = replace(record, status=TaskStatus.QUEUED, compute_queue_entry_time_s=now_s)
        self._tasks[task.task_id] = record
        self._scheduler.enqueue(task, assignment.destination, assignment.tier, now_s)
        self._tasks[task.task_id] = queued
        self._request_dispatch(now_s)

    def _start_transfer(
        self, record: ExecutionSnapshot, stage: TaskStatus, now_s: float, end_s: float
    ) -> None:
        task_id = record.assignment.task.task_id
        token = self._next_transfer_token
        self._next_transfer_token += 1
        payload = _TransferCompletion(task_id, token, stage)
        if stage is TaskStatus.UPLOADING:
            active = replace(record, status=stage, upload_start_time_s=now_s, upload_token=token)
        else:
            active = replace(
                record, status=stage, download_start_time_s=now_s, download_token=token
            )
        self._tasks[task_id] = active
        self._active_transfers[token] = (payload, end_s)
        if end_s == now_s:
            self._transfer_complete(active, payload, now_s)
        else:
            self._engine.schedule(end_s, EventPhase.COMPLETION, payload)

    def _retire_transfer(self, token: int) -> None:
        payload, _ = self._active_transfers.pop(token)
        self._retired_transfers[token] = payload

    def _transfer_complete(
        self, record: ExecutionSnapshot, payload: _TransferCompletion, now_s: float
    ) -> None:
        if self._retired_transfers.get(payload.token) == payload:
            return
        token = (
            record.upload_token if record.status is TaskStatus.UPLOADING else record.download_token
        )
        if (
            token != payload.token
            or record.status is not payload.stage
            or self._active_transfers.get(payload.token) != (payload, now_s)
        ):
            raise PipelineInvariantError(f"invalid transfer completion for {payload.task_id!r}")
        self._retire_transfer(payload.token)
        if payload.stage is TaskStatus.DOWNLOADING:
            self._deliver(replace(record, download_completion_time_s=now_s), now_s)
            return

        uploaded = replace(record, upload_completion_time_s=now_s)
        if now_s < record.assignment.task.deadline_time_s:
            self._enqueue(uploaded, now_s)
        elif now_s == record.assignment.task.deadline_time_s:
            self._expire(uploaded, now_s)
        else:
            raise PipelineInvariantError(f"live upload passed deadline for {payload.task_id!r}")

    def _estimate(
        self, record: ExecutionSnapshot, now_s: float, ready_s: float
    ) -> FeasibilityEstimate:
        task = record.assignment.task
        destination = record.assignment.destination
        try:
            download = 0.0
            if destination.kind is not ExecutionDestination.LOCAL:
                download = self._network.download_duration_s(
                    LinkKey(task.device_id, destination), task.output_data_bits
                )
        except (KeyError, ValueError):
            return FeasibilityEstimate(FeasibilityOutcome.UNAVAILABLE)

        predecessors = []
        for entry in self._scheduler.waiting(destination):
            if entry.task is task:
                break
            predecessors.append(
                ProjectedCompute(
                    entry.compute_queue_entry_time_s,
                    entry.task.deadline_time_s,
                    entry.task.required_cpu_cycles,
                    entry.tier,
                )
            )
        # An upload already in flight has an earlier completion sequence on a tie.
        # An inline upload happens in the arrival phase after pending completions.
        uploads = []
        for transfer, end_s in self._active_transfers.values():
            if transfer.stage is not TaskStatus.UPLOADING or end_s > ready_s:
                continue
            other = self._tasks[transfer.task_id].assignment
            if other.destination == destination and end_s < other.task.deadline_time_s:
                job = ProjectedCompute(
                    end_s, other.task.deadline_time_s, other.task.required_cpu_cycles, other.tier
                )
                uploads.append((end_s, transfer.token, job))
        predecessors.extend(job for _, _, job in sorted(uploads))
        return estimate_delivery(
            now_s=now_s,
            nominal_cpu_cycles_per_s=self._resources.snapshot(destination).nominal_cpu_cycles_per_s,
            running=tuple(
                (end_s, self._tasks[task_id].assignment.tier)
                for task_id, end_s in self._running.items()
                if self._tasks[task_id].assignment.destination == destination
            ),
            predecessors=predecessors,
            target=ProjectedCompute(
                ready_s, task.deadline_time_s, task.required_cpu_cycles, record.assignment.tier
            ),
            download_duration_s=download,
        )

    def _queued_record(self, entry: QueueEntry) -> ExecutionSnapshot:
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
            completion = stage_end(now_s, duration, "compute", task.task_id)
            estimate = None
            if destination.kind is not ExecutionDestination.LOCAL:
                estimate = self._estimate(record, now_s, now_s)

            result = self._scheduler.try_dispatch(destination, now_s, provisional=True)
            if result.outcome is DispatchOutcome.INSUFFICIENT_CAPACITY:
                return
            if result.outcome is not DispatchOutcome.DISPATCHED:
                raise PipelineInvariantError(f"unexpected dispatch outcome for {task.task_id!r}")
            payload = None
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
                self._scheduler.validate_provisional_dispatch(result)
                self._tasks[task.task_id] = replace(
                    record,
                    status=TaskStatus.RUNNING,
                    execution_start_time_s=now_s,
                    reservation_id=grant.reservation_id,
                    allocated_cpu_cycles_per_s=rate,
                    dispatch_estimate=estimate,
                )
                payload = _Completion(task.task_id, grant.reservation_id)
                self._engine.schedule(completion, EventPhase.COMPLETION, payload)
            except BaseException as error:
                if payload is not None and any(
                    event.payload is payload for event in self._engine.pending_events()
                ):
                    raise PipelineInvariantError(
                        f"partial compute event publication for {task.task_id!r}"
                    ) from error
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
                self._running[task.task_id] = completion
            except BaseException as error:
                raise PipelineInvariantError(
                    f"could not finalize dispatch for {task.task_id!r}"
                ) from error

    def _deadline(self, record: ExecutionSnapshot, now_s: float) -> None:
        task = record.assignment.task
        if record.status in _TERMINAL:
            return
        if now_s != task.deadline_time_s:
            raise PipelineInvariantError(f"invalid deadline event time for {task.task_id!r}")
        if record.status is TaskStatus.UPLOADING:
            token = record.upload_token
            active = self._active_transfers.get(token) if token is not None else None
            if active is None or active[0] != _TransferCompletion(
                task.task_id, token, TaskStatus.UPLOADING
            ):
                raise PipelineInvariantError(f"missing live upload for {task.task_id!r}")
            self._retire_transfer(active[0].token)
            self._expire(record, now_s)
            return
        if record.status in (TaskStatus.RUNNING, TaskStatus.DOWNLOADING):
            if record.deadline_outcome is DeadlineOutcome.PENDING:
                self._tasks[task.task_id] = replace(record, deadline_outcome=DeadlineOutcome.MISSED)
            return
        if record.status is not TaskStatus.QUEUED:
            raise PipelineInvariantError(f"invalid deadline state for {task.task_id!r}")

        expired = self._scheduler.expire_waiting(record.assignment.destination, now_s)
        for entry in expired:
            waiting = self._queued_record(entry)
            self._expire(waiting, now_s)
        if self._tasks[task.task_id].status is not TaskStatus.EXPIRED:
            raise PipelineInvariantError(f"expired task missing from queue: {task.task_id!r}")
        self._request_dispatch(now_s)

    def _expire(self, record: ExecutionSnapshot, now_s: float) -> None:
        self._tasks[record.assignment.task.task_id] = replace(
            record,
            status=TaskStatus.EXPIRED,
            deadline_outcome=DeadlineOutcome.MISSED,
            terminal_time_s=now_s,
        )

    def _is_retired_compute(self, record: ExecutionSnapshot, payload: _Completion) -> bool:
        return (
            record.compute_completion_time_s is not None
            and record.reservation_id == payload.reservation_id
        )

    def _complete(self, record: ExecutionSnapshot, payload: _Completion, now_s: float) -> None:
        if self._is_retired_compute(record, payload):
            return
        task = record.assignment.task
        if (
            record.status is not TaskStatus.RUNNING
            or record.reservation_id != payload.reservation_id
            or self._running.get(task.task_id) != now_s
        ):
            raise PipelineInvariantError(f"invalid compute completion for {task.task_id!r}")
        expected_outcome = (
            DeadlineOutcome.MISSED if now_s > task.deadline_time_s else DeadlineOutcome.PENDING
        )
        if record.deadline_outcome is not expected_outcome:
            raise PipelineInvariantError(f"inconsistent deadline outcome for {task.task_id!r}")
        try:
            released = self._scheduler.release_completed(payload.reservation_id)
        except Exception as error:
            raise PipelineInvariantError(
                f"could not confirm CPU release for {task.task_id!r}"
            ) from error
        if released is not ReleaseOutcome.RELEASED:
            raise PipelineInvariantError(f"CPU release for {task.task_id!r} returned {released}")
        del self._running[task.task_id]
        computed = replace(record, compute_completion_time_s=now_s)
        self._tasks[task.task_id] = computed
        destination = record.assignment.destination
        if destination.kind is ExecutionDestination.LOCAL:
            self._deliver(computed, now_s)
        else:
            duration = self._network.download_duration_s(
                LinkKey(task.device_id, destination), task.output_data_bits
            )
            end_s = stage_end(now_s, duration, "download", task.task_id)
            self._start_transfer(computed, TaskStatus.DOWNLOADING, now_s, end_s)
        self._request_dispatch(now_s)

    def _deliver(self, record: ExecutionSnapshot, now_s: float) -> None:
        task = record.assignment.task
        late = now_s > task.deadline_time_s
        expected_outcome = DeadlineOutcome.MISSED if late else DeadlineOutcome.PENDING
        if record.deadline_outcome is not expected_outcome:
            raise PipelineInvariantError(f"inconsistent deadline outcome for {task.task_id!r}")
        self._tasks[task.task_id] = replace(
            record,
            status=TaskStatus.COMPLETED,
            terminal_time_s=now_s,
            deadline_outcome=DeadlineOutcome.MISSED if late else DeadlineOutcome.MET,
        )


class ExecutionPipeline(_ExecutionCore):
    """Execute a mixed workload against configured CPU pools and static routes."""

    def submit(self, workload: Iterable[ExecutionAssignment]) -> None:
        """Validate and submit a batch of local, edge and cloud assignments."""
        if self._policy is not None:
            raise RuntimeError("use submit_tasks with a policy")
        self._submit(workload)

    def submit_tasks(self, workload: Iterable[Task]) -> None:
        """Register arrivals for a policy without choosing an action during submission."""
        if self._policy is None:
            raise RuntimeError("submit_tasks requires a policy")

        def origins() -> Iterable[ExecutionAssignment]:
            for task in workload:
                if not isinstance(task, Task):
                    raise ValueError("workload entries must be Task objects")
                origin = DestinationInstance(ExecutionDestination.LOCAL, task.device_id)
                yield ExecutionAssignment(task, origin, CpuAllocationTier.MEDIUM)

        self._submit(origins())

    def advance_to_arrival(self) -> Observation | None:
        """Consume the previous decision via the policy, then pause at the next arrival.

        On the first call no action is consumed. None means the calendar has
        drained and the execution and resource invariants have been checked.
        """
        if self._policy is None or self._state not in (_RunState.READY, _RunState.RUNNING):
            raise RuntimeError("arrival stepping requires an active policy workload")
        previous = self._paused_arrival
        self._paused_arrival = None

        def pause(event: ScheduledEvent[_Event]) -> bool:
            if isinstance(event.payload, _Arrival) and event is not previous:
                self._paused_arrival = event
                return True
            return False

        self._state = _RunState.RUNNING
        try:
            self._engine.run(self._handle_event, pause_before=pause)
            event = self._paused_arrival
            if event is not None and isinstance(event.payload, _Arrival):
                task = self._tasks[event.payload.task_id].assignment.task
                self._paused_observation = self._observe(task, event.timestamp_s)
                return self._paused_observation
            self._validate_drained()
        except BaseException:
            self._state = _RunState.STOPPED
            raise
        self._state = _RunState.DRAINED
        return None

    def queue_depth(self, destination: DestinationInstance) -> int:
        """Number of waiting FIFO entries, excluding running and uploading tasks."""
        return len(self._scheduler.waiting(destination))

    def snapshots(self) -> tuple[ExecutionSnapshot, ...]:
        """Return immutable snapshots in submission order, even after a stop."""
        return self._execution_snapshots()

    def run(self) -> tuple[ExecutionSnapshot, ...]:
        """Drain a submitted workload once and return its terminal snapshots."""
        self._run()
        return self.snapshots()
