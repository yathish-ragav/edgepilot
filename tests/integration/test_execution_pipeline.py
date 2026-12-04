from dataclasses import FrozenInstanceError, replace
from math import nextafter
from unittest.mock import Mock

import pytest

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
    TaskStatus,
)
from edgepilot.networking import LinkConfig, LinkDirection, LinkKey, StaticNetwork
from edgepilot.scheduling import SchedulerInvariantError
from edgepilot.simulation.engine import EventPhase
from edgepilot.simulation.execution import (
    DeadlineOutcome,
    ExecutionAssignment,
    ExecutionPipeline,
    PipelineInvariantError,
    _Completion,
    _TransferCompletion,
)
from edgepilot.simulation.feasibility import FeasibilityEstimate, FeasibilityOutcome

LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "a")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "remote")
CLOUD = DestinationInstance(ExecutionDestination.CLOUD, "remote")
CAPACITIES = {LOCAL: 100, EDGE: 200, CLOUD: 400}
EDGE_KEY = LinkKey("a", EDGE)
CLOUD_KEY = LinkKey("a", CLOUD)
EDGE_LINK = LinkConfig(EDGE_KEY, LinkDirection(80, 1), LinkDirection(40, 0))
CLOUD_LINK = LinkConfig(CLOUD_KEY, LinkDirection(40, 1), LinkDirection(20, 1))
ZERO_LINK = LinkConfig(EDGE_KEY, LinkDirection(80, 0), LinkDirection(40, 0))
MEDIUM, HIGH = CpuAllocationTier.MEDIUM, CpuAllocationTier.HIGH


def pipeline(*links: LinkConfig) -> ExecutionPipeline:
    return ExecutionPipeline(CAPACITIES, StaticNetwork(CAPACITIES, links))


def job(
    name: str,
    destination: DestinationInstance = EDGE,
    *,
    input_bits: float = 80,
    output_bits: float = 40,
    cycles: float = 100,
    arrival: float = 0,
    deadline: float = 30,
    tier: CpuAllocationTier = MEDIUM,
) -> ExecutionAssignment:
    return ExecutionAssignment(
        Task(name, "a", input_bits, output_bits, cycles, 0, arrival, deadline),
        destination,
        tier,
    )


def assert_restored(run: ExecutionPipeline) -> None:
    assert not run._engine.pending_events()
    assert not run._active_transfers
    assert all(not run._scheduler.waiting(destination) for destination in CAPACITIES)
    assert [
        (pool.destination, pool.available_cpu_cycles_per_s, pool.allocated_cpu_cycles_per_s)
        for pool in run.resource_snapshots()
    ] == [(destination, rate, 0) for destination, rate in CAPACITIES.items()]


def test_mixed_analytical_reference_and_deterministic_event_replay(monkeypatch) -> None:
    workload = (job("local", LOCAL), job("edge"), job("cloud", CLOUD))
    observed = []
    for _ in range(2):
        run = pipeline(EDGE_LINK, CLOUD_LINK)
        run.submit(workload)
        trace = Mock(wraps=run._handle_event)
        monkeypatch.setattr(run, "_handle_event", trace)
        local, edge, cloud = run.run()
        assert [item.terminal_time_s for item in (local, edge, cloud)] == [2, 4, 6.5]
        assert [item.compute_completion_time_s for item in (local, edge, cloud)] == [2, 3, 3.5]
        assert local.upload_token is local.download_token is None
        assert [edge.upload_completion_time_s, cloud.upload_completion_time_s] == [2, 3]
        assert [edge.download_completion_time_s, cloud.download_completion_time_s] == [4, 6.5]
        assert (
            edge.admission_estimate
            == edge.dispatch_estimate
            == FeasibilityEstimate(FeasibilityOutcome.ON_TIME, 4)
        )
        with pytest.raises(FrozenInstanceError):
            edge.upload_token = 100
        assert_restored(run)
        observed.append((trace.call_args_list, run.snapshots(), run.resource_snapshots()))
    assert observed[0] == observed[1]


@pytest.mark.parametrize(
    ("link", "output_bits", "upload_end", "delivery"),
    [
        (LinkConfig(EDGE_KEY, LinkDirection(160, 0), LinkDirection(20, 0)), 80, 0.5, 5.5),
        (LinkConfig(EDGE_KEY, LinkDirection(40, 1), LinkDirection(20, 0)), 40, 3, 6),
    ],
)
def test_directional_asymmetry_and_reduced_rates(
    link: LinkConfig, output_bits: float, upload_end: float, delivery: float
) -> None:
    run = pipeline(link)
    run.submit([job("remote", output_bits=output_bits)])
    (result,) = run.run()
    assert result.upload_completion_time_s == upload_end
    assert result.download_start_time_s == upload_end + 1
    assert result.terminal_time_s == delivery
    assert_restored(run)


def test_concurrent_transfers_fifo_contention_and_read_only_projection() -> None:
    run = pipeline(ZERO_LINK)
    run.submit(
        [
            job("slow upload", input_bits=240, tier=HIGH),
            job("first ready", input_bits=80, cycles=600, tier=HIGH),
            job("expires at release", input_bits=160, deadline=5, tier=HIGH),
            job("tail", input_bits=0, arrival=4, tier=CpuAllocationTier.LOW),
        ]
    )
    slow, fast, expires, tail = run.run()
    assert [x.compute_queue_entry_time_s for x in (slow, fast, expires, tail)] == [3, 1, 2, 4]
    assert [x.execution_start_time_s for x in (slow, fast, expires, tail)] == [5, 1, None, 5]
    assert slow.admission_estimate == FeasibilityEstimate(
        FeasibilityOutcome.ON_TIME, 3 + 100 / 150 + 1
    )
    assert expires.status is TaskStatus.EXPIRED
    assert expires.admission_estimate == FeasibilityEstimate(FeasibilityOutcome.LATE)
    assert (
        tail.admission_estimate
        == tail.dispatch_estimate
        == FeasibilityEstimate(FeasibilityOutcome.ON_TIME, 8)
    )
    assert fast.download_start_time_s == slow.execution_start_time_s == 5
    assert_restored(run)


def test_known_uploads_in_projection_and_future_arrivals_excluded() -> None:
    run = pipeline(ZERO_LINK)
    run.submit(
        [
            job("known", input_bits=240, cycles=600, tier=HIGH),
            job("target", input_bits=240, arrival=1, deadline=7.5, tier=HIGH),
            job("future", input_bits=0, arrival=2, cycles=600, tier=HIGH),
        ]
    )
    _, target, _ = run.run()
    assert target.admission_estimate == FeasibilityEstimate(
        FeasibilityOutcome.LATE, 7 + 100 / 150 + 1
    )
    assert target.status is TaskStatus.EXPIRED
    assert target.dispatch_estimate is None
    assert_restored(run)


def test_deadline_upload_compute_and_delivery_boundaries(monkeypatch) -> None:
    run = pipeline(EDGE_LINK, CLOUD_LINK)
    run.submit(
        [
            job("upload at deadline", deadline=2),
            job("compute at deadline", deadline=3),
            job("zero download at deadline", output_bits=0, deadline=3),
            job("delivery at deadline", CLOUD, deadline=6.5),
            job("cancel upload", CLOUD, deadline=1),
        ]
    )
    release = Mock(wraps=run._scheduler.release_completed)
    monkeypatch.setattr(run._scheduler, "release_completed", release)
    exact, late, inline, delivered, cancelled = run.run()
    assert exact.upload_completion_time_s == exact.terminal_time_s == 2
    assert exact.status is TaskStatus.EXPIRED and exact.compute_queue_entry_time_s is None
    assert cancelled.status is TaskStatus.EXPIRED and cancelled.terminal_time_s == 1
    assert cancelled.upload_completion_time_s is cancelled.compute_queue_entry_time_s is None
    assert late.compute_completion_time_s == 3 and late.terminal_time_s == 4
    assert late.deadline_outcome is DeadlineOutcome.MISSED
    assert (
        late.admission_estimate
        == late.dispatch_estimate
        == FeasibilityEstimate(FeasibilityOutcome.LATE, 4)
    )
    assert inline.compute_completion_time_s == inline.download_completion_time_s == 3
    assert inline.deadline_outcome is delivered.deadline_outcome is DeadlineOutcome.MET
    assert delivered.download_completion_time_s == 6.5
    assert [c.args for c in release.call_args_list] == [
        (late.reservation_id,),
        (inline.reservation_id,),
        (delivered.reservation_id,),
    ]
    assert_restored(run)


def test_zero_transfers_inline_and_retired_events_are_harmless(monkeypatch) -> None:
    run = pipeline(ZERO_LINK)
    run.submit([job("inline", input_bits=0, output_bits=0, deadline=1)])
    handler = run._handle_event

    def observe(event):
        handler(event)
        record = run.snapshots()[0]
        if event.phase is EventPhase.ARRIVAL:
            assert record.status is TaskStatus.QUEUED
            assert record.upload_start_time_s == record.upload_completion_time_s == 0
            run._engine.schedule(
                1,
                EventPhase.COMPLETION,
                _TransferCompletion("inline", record.upload_token, TaskStatus.UPLOADING),
            )
        if isinstance(event.payload, _Completion) and event.timestamp_s == 1:
            assert record.status is TaskStatus.COMPLETED
            assert record.download_start_time_s == record.download_completion_time_s == 1
            run._engine.schedule(2, EventPhase.COMPLETION, event.payload)
            run._engine.schedule(
                2,
                EventPhase.COMPLETION,
                _TransferCompletion("inline", record.download_token, TaskStatus.DOWNLOADING),
            )

    monkeypatch.setattr(run, "_handle_event", observe)
    assert run.run()[0].deadline_outcome is DeadlineOutcome.MET
    assert_restored(run)


def test_unreachable_rejection_and_invalid_structure() -> None:
    run = pipeline()
    missing = job("missing")
    with pytest.raises(ValueError, match="unknown destination"):
        run.submit([replace(missing, task=replace(missing.task, device_id="unknown"))])
    assert run.snapshots() == ()
    run.submit([missing, job("local", LOCAL)])
    rejected, local = run.run()
    assert (
        rejected.status is TaskStatus.REJECTED and rejected.failure_reason == "no configured route"
    )
    assert rejected.deadline_outcome is DeadlineOutcome.NOT_APPLICABLE
    assert rejected.admission_estimate == FeasibilityEstimate(FeasibilityOutcome.UNAVAILABLE)
    assert local.status is TaskStatus.COMPLETED
    assert_restored(run)
    with pytest.raises(ValueError, match="network destinations"):
        ExecutionPipeline(CAPACITIES, StaticNetwork([LOCAL], []))


@pytest.mark.parametrize("stage", ["upload", "compute", "download"])
def test_unrepresentable_stage_timing_fail_stops(stage: str) -> None:
    now = float(2**53)
    run = pipeline(ZERO_LINK)
    run.submit(
        [
            job(
                "invalid",
                input_bits=80 if stage == "upload" else 0,
                output_bits=40 if stage == "download" else 0,
                cycles=100 if stage == "compute" else 400,
                arrival=now,
                deadline=nextafter(nextafter(now, float("inf")), float("inf")),
            ),
        ]
    )
    with pytest.raises(ValueError, match=f"unrepresentable {stage} timing"):
        run.run()
    record = run.snapshots()[0]
    assert record.terminal_time_s is None
    if stage == "download":
        assert record.dispatch_estimate == FeasibilityEstimate(FeasibilityOutcome.UNAVAILABLE)
        assert record.compute_completion_time_s == now + 4
    assert run.resource_snapshots()[1].available_cpu_cycles_per_s == 200
    with pytest.raises(RuntimeError):
        run.run()


@pytest.mark.parametrize("stage", [TaskStatus.UPLOADING, TaskStatus.DOWNLOADING])
@pytest.mark.parametrize("published", [False, True])
def test_failed_transfer_registration_stops_without_retry(monkeypatch, stage, published) -> None:
    run = pipeline(EDGE_LINK)
    run.submit([job("job")])
    schedule = run._engine.schedule
    release = Mock(wraps=run._scheduler.release_completed)
    monkeypatch.setattr(run._scheduler, "release_completed", release)

    def inject(timestamp, phase, payload):
        if isinstance(payload, _TransferCompletion) and payload.stage is stage:
            if published:
                schedule(timestamp, phase, payload)
            raise ValueError("injected transfer registration failure")
        return schedule(timestamp, phase, payload)

    monkeypatch.setattr(run._engine, "schedule", inject)
    with pytest.raises(ValueError, match="injected transfer registration failure"):
        run.run()
    (record,) = run.snapshots()
    assert record.status is stage and record.terminal_time_s is None
    assert release.call_count == (stage is TaskStatus.DOWNLOADING)
    assert run.resource_snapshots()[1].available_cpu_cycles_per_s == 200
    with pytest.raises(RuntimeError):
        run.run()
    assert release.call_count == (stage is TaskStatus.DOWNLOADING)


def test_partial_compute_publication_stops_without_cleanup(monkeypatch) -> None:
    run = pipeline(EDGE_LINK)
    run.submit([job("job")])
    schedule = run._engine.schedule
    rollback = Mock(wraps=run._scheduler.rollback_dispatch)
    monkeypatch.setattr(run._scheduler, "rollback_dispatch", rollback)

    def inject(timestamp, phase, payload):
        event = schedule(timestamp, phase, payload)
        if isinstance(payload, _Completion):
            raise ValueError("calendar already mutated")
        return event

    monkeypatch.setattr(run._engine, "schedule", inject)
    with pytest.raises(PipelineInvariantError, match="partial compute event publication"):
        run.run()
    rollback.assert_not_called()
    assert run.snapshots()[0].status is TaskStatus.RUNNING
    assert run.resource_snapshots()[1].available_cpu_cycles_per_s == 100
    with pytest.raises(RuntimeError):
        run.run()


@pytest.mark.parametrize("field", ["task_id", "reservation_id"])
def test_qa_008_04_wrong_provisional_grant_identity_rolls_back(monkeypatch, field: str) -> None:
    run = pipeline(EDGE_LINK)
    run.submit([job("job")])
    dispatch = run._scheduler.try_dispatch

    def mismatched(*args, **kwargs):
        result = dispatch(*args, **kwargs)
        # Corrupt the returned identity without changing the scheduler's saved grant.
        object.__setattr__(result, "reservation", replace(result.reservation, **{field: "wrong"}))
        return result

    monkeypatch.setattr(run._scheduler, "try_dispatch", mismatched)
    expected = PipelineInvariantError if field == "task_id" else SchedulerInvariantError
    with pytest.raises(expected, match="invalid CPU grant|grant identity changed"):
        run.run()
    assert run._scheduler.waiting(EDGE)[0].task.task_id == "job"
    assert run.resource_snapshots()[1].available_cpu_cycles_per_s == 200
    with pytest.raises(RuntimeError):
        run.run()


def test_qa_008_05_release_exception_after_mutation_is_never_retried(monkeypatch) -> None:
    run = pipeline(EDGE_LINK)
    run.submit([job("job")])
    release = run._scheduler.release_completed

    def uncertain(reservation_id):
        release(reservation_id)
        raise OSError("confirmation lost")

    injected = Mock(side_effect=uncertain)
    monkeypatch.setattr(run._scheduler, "release_completed", injected)
    with pytest.raises(PipelineInvariantError, match="could not confirm CPU release"):
        run.run()
    (record,) = run.snapshots()
    assert record.status is TaskStatus.RUNNING
    assert record.download_token is record.compute_completion_time_s is None
    assert run.resource_snapshots()[1].available_cpu_cycles_per_s == 200
    with pytest.raises(RuntimeError):
        run.run()
    injected.assert_called_once_with(record.reservation_id)


@pytest.mark.parametrize(
    "payload",
    [
        _TransferCompletion("job", 2, TaskStatus.UPLOADING),
        _TransferCompletion("job", 1, TaskStatus.DOWNLOADING),
        _Completion("job", "reservation-99"),
    ],
)
def test_inconsistent_live_identity_is_fatal(payload) -> None:
    run = pipeline(EDGE_LINK)
    run.submit([job("job")])
    run._engine.schedule(1.5, EventPhase.COMPLETION, payload)
    with pytest.raises(PipelineInvariantError, match="invalid .* completion"):
        run.run()
    assert run.snapshots()[0].status is TaskStatus.UPLOADING
    assert run.resource_snapshots()[1].available_cpu_cycles_per_s == 200


def test_projection_skips_an_expiring_head_and_remote_compute_runs_late() -> None:
    run = pipeline(ZERO_LINK)
    run.submit(
        [
            job("occupies CPU", input_bits=0, cycles=600, tier=HIGH, deadline=2),
            job("blocked head", input_bits=0, arrival=1, deadline=3, tier=HIGH),
            job(
                "fits after expiry", input_bits=0, arrival=2, deadline=6, tier=CpuAllocationTier.LOW
            ),
        ]
    )
    active, expired, tail = run.run()
    assert active.deadline_outcome is DeadlineOutcome.MISSED
    assert (active.compute_completion_time_s, active.terminal_time_s) == (4, 5)
    assert expired.status is TaskStatus.EXPIRED and expired.terminal_time_s == 3
    assert tail.execution_start_time_s == 3
    assert (
        tail.admission_estimate
        == tail.dispatch_estimate
        == FeasibilityEstimate(FeasibilityOutcome.ON_TIME, 6)
    )
    assert tail.deadline_outcome is DeadlineOutcome.MET
    assert_restored(run)


def test_partial_enqueue_stops_without_retry(monkeypatch) -> None:
    run = pipeline(EDGE_LINK)
    run.submit([job("job")])
    enqueue = run._scheduler.enqueue

    def publish_then_raise(*args, **kwargs):
        enqueue(*args, **kwargs)
        raise OSError("queue already mutated")

    injected = Mock(side_effect=publish_then_raise)
    monkeypatch.setattr(run._scheduler, "enqueue", injected)
    with pytest.raises(OSError, match="queue already mutated"):
        run.run()
    assert run._scheduler.waiting(EDGE)[0].task.task_id == "job"
    assert run.snapshots()[0].upload_completion_time_s == 2
    assert run.resource_snapshots()[1].allocated_cpu_cycles_per_s == 0
    with pytest.raises(RuntimeError):
        run.run()
    injected.assert_called_once()
