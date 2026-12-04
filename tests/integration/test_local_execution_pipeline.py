from dataclasses import FrozenInstanceError
from math import inf, nextafter
from unittest.mock import Mock

import pytest

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
    TaskStatus,
)
from edgepilot.resource_management import ReleaseOutcome
from edgepilot.simulation.engine import DiscreteEventEngine, EventPhase
from edgepilot.simulation.local import (
    DeadlineOutcome,
    LocalAssignment,
    LocalExecutionPipeline,
    PipelineInvariantError,
    _Arrival,
    _Completion,
    _Deadline,
)

LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "device")
OTHER = DestinationInstance(ExecutionDestination.LOCAL, "other")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "edge")
LOW, MEDIUM, HIGH = CpuAllocationTier
COMPLETED, EXPIRED = TaskStatus.COMPLETED, TaskStatus.EXPIRED
MET, MISSED = DeadlineOutcome.MET, DeadlineOutcome.MISSED


def assignment(
    name: str,
    tier: CpuAllocationTier = LOW,
    *,
    cycles: float = 25,
    arrival: float = 0,
    deadline: float = 20,
    destination: DestinationInstance = LOCAL,
    device: str | None = None,
) -> LocalAssignment:
    return LocalAssignment(
        Task(name, device or destination.instance_id, 0, 0, cycles, 0, arrival, deadline),
        destination,
        tier,
    )


def test_empty_run_and_single_use() -> None:
    pipeline = LocalExecutionPipeline({})
    with pytest.raises(RuntimeError, match="requires a submitted workload"):
        pipeline.run()
    pipeline.submit([])
    with pytest.raises(RuntimeError, match="before a workload is accepted"):
        pipeline.submit([])
    assert pipeline.run() == pipeline.snapshots() == pipeline.resource_snapshots() == ()
    with pytest.raises(RuntimeError):
        pipeline.run()
    with pytest.raises(RuntimeError):
        pipeline.submit([])


@pytest.mark.parametrize(("tier", "rate", "end"), [(LOW, 25, 8), (MEDIUM, 50, 5), (HIGH, 75, 4)])
def test_single_task_timing_and_immutable_snapshots(
    tier: CpuAllocationTier, rate: float, end: float
) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    job = assignment("job", tier, cycles=150, arrival=2, deadline=end)
    pipeline.submit([job])
    (created,) = pipeline.snapshots()
    (result,) = pipeline.run()
    assert created.status is TaskStatus.CREATED and created.terminal_time_s is None
    assert result.assignment is job
    assert result.assignment.task.arrival_time_s == 2
    assert result.compute_queue_entry_time_s == result.execution_start_time_s == 2
    assert result.terminal_time_s == end
    assert result.allocated_cpu_cycles_per_s == rate
    assert result.status is COMPLETED and result.deadline_outcome is MET
    assert result.reservation_id == "reservation-1" and result.failure_reason is None
    with pytest.raises(FrozenInstanceError):
        result.status = EXPIRED
    (pool,) = pipeline.resource_snapshots()
    assert (pool.allocated_cpu_cycles_per_s, pool.available_cpu_cycles_per_s) == (0, 100)


def test_fifo_contention_independent_devices_and_deterministic_replay(monkeypatch) -> None:
    workload = [
        assignment("running", MEDIUM, cycles=200),
        assignment("head", HIGH, cycles=150),
        assignment("tail", LOW, cycles=25),
        assignment("other", MEDIUM, cycles=100, destination=OTHER),
    ]

    def replay():
        pipeline = LocalExecutionPipeline({OTHER: 200, LOCAL: 100})
        pipeline.submit(workload)
        trace = []
        handler = pipeline._handle_event

        def observe(event):
            handler(event)
            trace.append((event.timestamp_s, event.phase, event.sequence, event.payload))
            for pool in pipeline.resource_snapshots():
                active = [
                    record
                    for record in pipeline.snapshots()
                    if record.status is TaskStatus.RUNNING
                    and record.assignment.destination == pool.destination
                ]
                assert len({item.reservation_id for item in active}) == len(active)
                assert sum(item.allocated_cpu_cycles_per_s for item in active) == (
                    pool.allocated_cpu_cycles_per_s
                )
                assert 0 <= pool.available_cpu_cycles_per_s <= pool.nominal_cpu_cycles_per_s
            assert all(
                item.reservation_id is None
                for item in pipeline.snapshots()
                if item.status is TaskStatus.QUEUED
            )

        monkeypatch.setattr(pipeline, "_handle_event", observe)
        results = pipeline.run()
        assert [(r.execution_start_time_s, r.terminal_time_s) for r in results] == [
            (0, 4),
            (4, 6),
            (4, 5),
            (0, 1),
        ]
        assert [r.reservation_id for r in results] == [
            "reservation-2",
            "reservation-3",
            "reservation-4",
            "reservation-1",
        ]
        assert all(pool.allocated_cpu_cycles_per_s == 0 for pool in pipeline.resource_snapshots())
        return results, trace

    assert replay() == replay()


def test_completion_deadline_arrival_dispatch_and_behind_head_expiry(monkeypatch) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit(
        [
            assignment("running", HIGH, cycles=300, deadline=4),
            assignment("head", HIGH, cycles=75, deadline=4),
            assignment("behind", MEDIUM, deadline=2),
            assignment("arrival", MEDIUM, cycles=50, arrival=4),
        ]
    )
    phases = []
    handler = pipeline._handle_event

    def observe(event):
        handler(event)
        if event.timestamp_s == 4:
            phases.append(event.phase)

    monkeypatch.setattr(pipeline, "_handle_event", observe)
    running, head, behind, arrival = pipeline.run()
    assert phases == [
        EventPhase.COMPLETION,
        EventPhase.DEADLINE,
        EventPhase.DEADLINE,
        EventPhase.ARRIVAL,
        EventPhase.DISPATCH,
    ]
    assert (running.terminal_time_s, running.status, running.deadline_outcome) == (
        4,
        COMPLETED,
        MET,
    )
    for record, timestamp in [(head, 4), (behind, 2)]:
        assert (record.status, record.deadline_outcome, record.terminal_time_s) == (
            EXPIRED,
            MISSED,
            timestamp,
        )
        assert record.execution_start_time_s is record.reservation_id is None
    assert (arrival.execution_start_time_s, arrival.terminal_time_s) == (4, 5)


def test_running_miss_retains_capacity_until_late_completion(monkeypatch) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit(
        [
            assignment("late", HIGH, cycles=300, deadline=1),
            assignment("wait", MEDIUM, cycles=50),
        ]
    )
    handler = pipeline._handle_event

    def observe(event):
        handler(event)
        if event.timestamp_s == 1:
            late, wait = pipeline.snapshots()
            assert (late.status, late.deadline_outcome) == (TaskStatus.RUNNING, MISSED)
            assert wait.status is TaskStatus.QUEUED and wait.reservation_id is None
            assert pipeline.resource_snapshots()[0].allocated_cpu_cycles_per_s == 75

    monkeypatch.setattr(pipeline, "_handle_event", observe)
    late, wait = pipeline.run()
    assert (late.execution_start_time_s, late.terminal_time_s, late.deadline_outcome) == (
        0,
        4,
        MISSED,
    )
    assert late.status is COMPLETED
    assert (wait.execution_start_time_s, wait.terminal_time_s) == (4, 5)


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        (assignment("ok"), "duplicate task ID"),
        (assignment("bad", destination=EDGE), "local DestinationInstance"),
        (assignment("bad", destination=OTHER, device=LOCAL.instance_id), "match"),
        (assignment("bad", destination=OTHER), "unknown destination"),
        (assignment("bad", "low"), "CpuAllocationTier"),
        (assignment("bad", arrival=True), "number of seconds"),
        (assignment("bad", deadline=2**53 + 1), "exactly representable"),
        (assignment("bad", cycles=True), "numeric"),
        (None, "LocalAssignment"),
    ],
)
def test_invalid_batch_is_atomic(bad: LocalAssignment, message: str) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    with pytest.raises(ValueError, match=message):
        pipeline.submit([assignment("ok"), bad])
    assert pipeline.snapshots() == pipeline._engine.pending_events() == ()
    pipeline.submit([assignment("ok")])
    assert len(pipeline.run()) == 1


@pytest.mark.parametrize(
    ("capacity", "cycles", "arrival", "deadline"),
    [
        (100, 25, 1e20, nextafter(1e20, inf)),
        (4e-200, 1e200, 0, 20),
        (4e200, 1e-200, 0, 20),
        (4, 1e308, 1e308, nextafter(1e308, inf)),
    ],
)
def test_invalid_compute_timing_is_rejected_before_reserving(
    monkeypatch, capacity: float, cycles: float, arrival: float, deadline: float
) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: capacity})
    pipeline.submit([assignment("bad", cycles=cycles, arrival=arrival, deadline=deadline)])
    reserve = Mock(wraps=pipeline._resources.reserve)
    monkeypatch.setattr(pipeline._resources, "reserve", reserve)
    with pytest.raises(ValueError, match="unrepresentable compute timing"):
        pipeline.run()
    reserve.assert_not_called()
    (record,) = pipeline.snapshots()
    assert record.status is TaskStatus.QUEUED and record.execution_start_time_s is None
    assert pipeline.resource_snapshots()[0].available_cpu_cycles_per_s == capacity
    with pytest.raises(RuntimeError):
        pipeline.run()


@pytest.mark.parametrize("uncertain", [False, True])
def test_completion_insertion_failure_restores_original_dispatch(
    monkeypatch, uncertain: bool
) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit([assignment("head"), assignment("tail")])
    release = (
        Mock(return_value=ReleaseOutcome.UNKNOWN_RESERVATION)
        if uncertain
        else Mock(wraps=pipeline._resources.release)
    )
    monkeypatch.setattr(pipeline._resources, "release", release)
    schedule = pipeline._engine.schedule
    handler = pipeline._handle_event
    original_queue = ()

    def observe(event):
        nonlocal original_queue
        if event.phase is EventPhase.DISPATCH:
            original_queue = pipeline._scheduler.waiting(LOCAL)
        handler(event)

    def fail_completion(timestamp, phase, payload):
        if phase is EventPhase.COMPLETION:
            assert pipeline.snapshots()[0].status is TaskStatus.RUNNING
            raise ValueError("injected completion insertion failure")
        return schedule(timestamp, phase, payload)

    monkeypatch.setattr(pipeline, "_handle_event", observe)
    monkeypatch.setattr(pipeline._engine, "schedule", fail_completion)
    if uncertain:
        with pytest.raises(PipelineInvariantError, match="could not confirm dispatch rollback"):
            pipeline.run()
    else:
        with pytest.raises(ValueError, match="injected completion insertion failure"):
            pipeline.run()
        restored = pipeline._scheduler.waiting(LOCAL)
        assert len(restored) == 2
        assert all(before is after for before, after in zip(original_queue, restored, strict=True))
        assert [entry.enqueue_sequence for entry in restored] == [0, 1]
        assert pipeline.resource_snapshots()[0].available_cpu_cycles_per_s == 100
    release.assert_called_once_with("reservation-1")
    head, tail = pipeline.snapshots()
    assert head.status is tail.status is TaskStatus.QUEUED
    assert head.compute_queue_entry_time_s == 0
    assert (
        head.execution_start_time_s
        is head.reservation_id
        is head.allocated_cpu_cycles_per_s
        is None
    )
    assert all(
        event.phase is not EventPhase.COMPLETION for event in pipeline._engine.pending_events()
    )
    with pytest.raises(RuntimeError):
        pipeline.run()


def test_duplicate_events_have_no_release_or_dispatch_side_effects(monkeypatch) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit(
        [assignment("first", deadline=1), assignment("active", HIGH, cycles=300, deadline=2)]
    )
    engine = pipeline._engine
    handler = pipeline._handle_event

    def observe(event):
        handler(event)
        if event.phase is EventPhase.DISPATCH and event.timestamp_s == 0:
            engine.schedule(1, EventPhase.COMPLETION, _Completion("first", "reservation-1"))
        if event.phase is EventPhase.DISPATCH:
            dispatch_times.append(event.timestamp_s)

    dispatch_times = []
    monkeypatch.setattr(pipeline, "_handle_event", observe)
    release = Mock(wraps=pipeline._scheduler.release_completed)
    monkeypatch.setattr(pipeline._scheduler, "release_completed", release)
    engine.schedule(2, EventPhase.DEADLINE, _Deadline("active"))
    engine.schedule(2, EventPhase.COMPLETION, _Completion("first", "reservation-2"))
    results = pipeline.run()
    assert [call.args for call in release.call_args_list] == [
        ("reservation-1",),
        ("reservation-2",),
    ]
    assert [(r.terminal_time_s, r.deadline_outcome) for r in results] == [(1, MET), (4, MISSED)]
    assert dispatch_times == [0, 1, 4]


@pytest.mark.parametrize(
    "outcome", [ReleaseOutcome.ALREADY_RELEASED, ReleaseOutcome.UNKNOWN_RESERVATION]
)
def test_unexpected_release_keeps_task_running(monkeypatch, outcome: ReleaseOutcome) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit([assignment("job")])
    monkeypatch.setattr(pipeline._scheduler, "release_completed", Mock(return_value=outcome))
    with pytest.raises(PipelineInvariantError, match="CPU release"):
        pipeline.run()
    (record,) = pipeline.snapshots()
    assert record.status is TaskStatus.RUNNING and record.terminal_time_s is None


def test_wrong_completion_identity_cannot_release_another_task(monkeypatch) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit([assignment("a"), assignment("b")])
    pipeline._engine.schedule(1, EventPhase.COMPLETION, _Completion("a", "reservation-2"))
    release = Mock(wraps=pipeline._scheduler.release_completed)
    monkeypatch.setattr(pipeline._scheduler, "release_completed", release)
    with pytest.raises(PipelineInvariantError, match="invalid compute completion"):
        pipeline.run()
    release.assert_not_called()
    assert pipeline.resource_snapshots()[0].available_cpu_cycles_per_s == 50


def test_duplicate_arrival_cannot_enqueue_again() -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit([assignment("job")])
    pipeline._engine.schedule(0, EventPhase.ARRIVAL, _Arrival("job"))
    with pytest.raises(PipelineInvariantError, match="invalid arrival"):
        pipeline.run()
    assert len(pipeline._scheduler.waiting(LOCAL)) == 1


def test_submission_cannot_reenter_and_insertion_failure_is_atomic(monkeypatch) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})

    def workload():
        with pytest.raises(RuntimeError, match="in progress"):
            pipeline.submit([])
        with pytest.raises(RuntimeError, match="has not started"):
            pipeline.run()
        yield assignment("job")

    schedule = DiscreteEventEngine.schedule

    def fail_deadline(engine, timestamp, phase, payload):
        if phase is EventPhase.DEADLINE:
            raise ValueError("injected deadline insertion failure")
        return schedule(engine, timestamp, phase, payload)

    with monkeypatch.context() as patch:
        patch.setattr(DiscreteEventEngine, "schedule", fail_deadline)
        with pytest.raises(ValueError, match="injected deadline insertion failure"):
            pipeline.submit(workload())
    assert pipeline.snapshots() == pipeline._engine.pending_events() == ()
    pipeline.submit(workload())
    assert pipeline.run()[0].status is COMPLETED


def test_dispatch_finalizes_exact_result_after_scheduling(monkeypatch) -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit([assignment("job")])
    scheduler = pipeline._scheduler
    dispatch = scheduler.try_dispatch
    finalize = scheduler.finalize_dispatch
    results = []

    def capture(destination, now, *, provisional):
        assert provisional is True
        result = dispatch(destination, now, provisional=provisional)
        results.append(result)
        return result

    def verify(result):
        assert result is results[-1]
        assert pipeline.snapshots()[0].status is TaskStatus.RUNNING
        assert any(
            event.phase is EventPhase.COMPLETION for event in pipeline._engine.pending_events()
        )
        finalize(result)

    monkeypatch.setattr(scheduler, "try_dispatch", capture)
    monkeypatch.setattr(scheduler, "finalize_dispatch", verify)
    assert pipeline.run()[0].status is COMPLETED
    assert len(results) == 1


@pytest.mark.parametrize("capacity", [0, inf, 5e-324])
def test_invalid_local_capacity(capacity: float) -> None:
    with pytest.raises(ValueError):
        LocalExecutionPipeline({LOCAL: capacity})


def test_remote_capacity_is_rejected() -> None:
    with pytest.raises(ValueError, match="local DestinationInstance"):
        LocalExecutionPipeline({EDGE: 100})


def test_head_expiration_allows_next_eligible_task_to_start() -> None:
    pipeline = LocalExecutionPipeline({LOCAL: 100})
    pipeline.submit(
        [
            assignment("running", MEDIUM, cycles=200),
            assignment("blocked", HIGH, deadline=2),
            assignment("also-expiring", LOW, deadline=2),
            assignment("next", LOW),
        ]
    )
    running, blocked, also_expiring, next_task = pipeline.run()
    assert running.terminal_time_s == 4
    for record in (blocked, also_expiring):
        assert (record.status, record.deadline_outcome, record.terminal_time_s) == (
            EXPIRED,
            MISSED,
            2,
        )
        assert record.allocated_cpu_cycles_per_s is None
    assert (next_task.execution_start_time_s, next_task.terminal_time_s) == (2, 3)
