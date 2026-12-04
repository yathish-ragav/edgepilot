import math
from dataclasses import FrozenInstanceError
from unittest.mock import Mock

import pytest

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
)
from edgepilot.resource_management import CpuResourceManager, ReleaseOutcome
from edgepilot.scheduling import (
    DispatchOutcome,
    DispatchResult,
    FifoTaskScheduler,
    SchedulerInvariantError,
)

LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "device-1")
OTHER = DestinationInstance(ExecutionDestination.LOCAL, "device-2")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "edge-1")
LOW = CpuAllocationTier.LOW
MEDIUM = CpuAllocationTier.MEDIUM
HIGH = CpuAllocationTier.HIGH


def task(
    task_id: str, *, arrival: float = 0.0, deadline: float = 10.0, device: str = LOCAL.instance_id
) -> Task:
    return Task(task_id, device, 0, 0, 10_000, 1, arrival, deadline)


@pytest.fixture
def setup() -> tuple[CpuResourceManager, FifoTaskScheduler]:
    resources = CpuResourceManager({LOCAL: 100.0, OTHER: 100.0, EDGE: 200.0})
    return resources, FifoTaskScheduler(resources, (OTHER, LOCAL, EDGE))


def test_empty_configured_queues_and_stable_destination_order(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    _, scheduler = setup
    assert scheduler.destinations == (OTHER, LOCAL, EDGE)
    for destination in scheduler.destinations:
        assert scheduler.waiting(destination) == ()
        assert scheduler.expire_waiting(destination, 0.0) == ()
        result = scheduler.try_dispatch(destination, 0.0)
        assert result.outcome is DispatchOutcome.EMPTY
        assert result.entry is None
        assert result.reservation is None


def test_enqueue_and_dispatch_transfer_full_instance_grant(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    original = task("one")
    entry = scheduler.enqueue(original, LOCAL, MEDIUM, 2.0)
    assert scheduler.waiting(LOCAL) == (entry,)
    assert entry.task is original
    assert entry.task.arrival_time_s == 0.0
    assert entry.compute_queue_entry_time_s == 2.0
    assert resources.snapshot(LOCAL).allocated_cpu_cycles_per_s == 0.0

    result = scheduler.try_dispatch(LOCAL, 3.0)
    grant = result.reservation
    assert result.outcome is DispatchOutcome.DISPATCHED
    assert result.entry is entry
    assert grant is not None
    assert grant.destination == LOCAL
    assert grant.task_id == original.task_id
    assert grant.reserved_at_s == 3.0
    assert grant.allocated_cpu_cycles_per_s == 50.0
    assert scheduler.waiting(LOCAL) == ()
    assert resources.snapshot(LOCAL).available_cpu_cycles_per_s == 50.0


def test_fifo_orders_by_compute_queue_entry_then_enqueue_sequence(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    _, scheduler = setup
    late = scheduler.enqueue(task("arrived-first"), EDGE, LOW, 3.0)
    first = scheduler.enqueue(task("arrived-later", arrival=1.0), EDGE, LOW, 2.0)
    second = scheduler.enqueue(task("tied"), EDGE, LOW, 2.0)
    assert first.enqueue_sequence < second.enqueue_sequence
    assert late.task.arrival_time_s < first.task.arrival_time_s
    assert scheduler.waiting(EDGE) == (first, second, late)
    assert [scheduler.try_dispatch(EDGE, 4.0).entry for _ in range(3)] == [first, second, late]


def test_head_of_line_blocks_backfill_only_at_its_destination(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    running = resources.reserve("running", LOCAL, MEDIUM, 0.0)
    head = scheduler.enqueue(task("large"), LOCAL, HIGH, 1.0)
    tail = scheduler.enqueue(task("small"), LOCAL, LOW, 1.0)
    elsewhere = scheduler.enqueue(task("other", device=OTHER.instance_id), OTHER, HIGH, 1.0)
    before = resources.snapshot(LOCAL)

    for _ in range(2):
        blocked = scheduler.try_dispatch(LOCAL, 1.0)
        assert blocked.outcome is DispatchOutcome.INSUFFICIENT_CAPACITY
        assert blocked.entry is head
        assert blocked.reservation is None
        assert scheduler.waiting(LOCAL) == (head, tail)
        assert resources.snapshot(LOCAL) == before
    assert scheduler.try_dispatch(OTHER, 1.0).entry is elsewhere
    assert resources.snapshot(OTHER).allocated_cpu_cycles_per_s == 75.0

    assert resources.release(running.reservation_id) is ReleaseOutcome.RELEASED
    assert scheduler.try_dispatch(LOCAL, 2.0).entry is head
    assert scheduler.try_dispatch(LOCAL, 2.0).entry is tail
    assert resources.snapshot(LOCAL).available_cpu_cycles_per_s == 0.0


def test_duplicate_waiting_id_across_assignments_preserves_state_and_sequence(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    original = task("one")
    first = scheduler.enqueue(original, LOCAL, HIGH, 0.0)
    for destination in (LOCAL, EDGE):
        with pytest.raises(ValueError, match="already queued"):
            scheduler.enqueue(original, destination, LOW, 1.0)
    assert scheduler.waiting(LOCAL) == (first,)
    assert scheduler.waiting(EDGE) == ()
    assert resources.snapshot(LOCAL).allocated_cpu_cycles_per_s == 0.0
    assert (
        scheduler.enqueue(task("two"), EDGE, LOW, 1.0).enqueue_sequence
        == first.enqueue_sequence + 1
    )


def test_invalid_configuration_and_assignment(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    unknown = DestinationInstance(ExecutionDestination.EDGE, "unknown")
    with pytest.raises(ValueError, match="unknown destination"):
        FifoTaskScheduler(resources, (unknown,))
    with pytest.raises(ValueError, match="duplicate scheduler destination"):
        FifoTaskScheduler(resources, (LOCAL, LOCAL))
    subset = FifoTaskScheduler(resources, (LOCAL,))
    with pytest.raises(ValueError, match="configured"):
        subset.waiting(EDGE)
    with pytest.raises(ValueError, match="configured"):
        scheduler.enqueue(task("one"), unknown, LOW, 0.0)
    with pytest.raises(ValueError, match="configured"):
        scheduler.try_dispatch(ExecutionDestination.LOCAL, 0.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="originating device"):
        scheduler.enqueue(task("one"), OTHER, LOW, 0.0)
    with pytest.raises(ValueError, match="tier"):
        scheduler.enqueue(task("one"), LOCAL, "low", 0.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="task"):
        scheduler.enqueue("one", LOCAL, LOW, 0.0)  # type: ignore[arg-type]
    assert all(scheduler.waiting(destination) == () for destination in scheduler.destinations)
    assert scheduler.enqueue(task("valid"), LOCAL, LOW, 0.0).enqueue_sequence == 0


@pytest.mark.parametrize(
    "value", [math.nan, math.inf, -math.inf, -1, True, "2", 10**400, 2**53 + 1]
)
def test_invalid_timestamps_leave_state_unchanged(
    setup: tuple[CpuResourceManager, FifoTaskScheduler], value: float
) -> None:
    resources, scheduler = setup
    head = scheduler.enqueue(task("head"), LOCAL, LOW, 1.0)
    before = resources.snapshot(LOCAL)
    with pytest.raises(ValueError, match="compute_queue_entry_time_s"):
        scheduler.enqueue(task("new"), LOCAL, LOW, value)
    with pytest.raises(ValueError, match="now_s"):
        scheduler.try_dispatch(LOCAL, value)
    with pytest.raises(ValueError, match="now_s"):
        scheduler.expire_waiting(LOCAL, value)
    assert scheduler.waiting(LOCAL) == (head,)
    assert resources.snapshot(LOCAL) == before


@pytest.mark.parametrize("entry_time", [0.0, 3.0, 4.0])
def test_enqueue_rejects_timestamps_outside_task_lifetime(
    setup: tuple[CpuResourceManager, FifoTaskScheduler], entry_time: float
) -> None:
    _, scheduler = setup
    with pytest.raises(ValueError, match="queue entry"):
        scheduler.enqueue(task("one", arrival=1.0, deadline=3.0), LOCAL, LOW, entry_time)
    assert scheduler.waiting(LOCAL) == ()


def test_dispatch_rejects_time_before_queue_entry(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    entry = scheduler.enqueue(task("later"), LOCAL, LOW, 2.0)
    with pytest.raises(ValueError, match="precedes"):
        scheduler.try_dispatch(LOCAL, 1.0)
    assert scheduler.waiting(LOCAL) == (entry,)
    assert resources.snapshot(LOCAL).allocated_cpu_cycles_per_s == 0.0


def test_start_just_before_deadline_even_when_compute_cannot_finish_on_time(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    _, scheduler = setup
    original = task("late", deadline=2.0)
    now = math.nextafter(2.0, 0.0)
    scheduler.enqueue(original, LOCAL, LOW, 0.0)
    result = scheduler.try_dispatch(LOCAL, now)
    grant = result.reservation
    assert result.outcome is DispatchOutcome.DISPATCHED
    assert grant is not None
    assert (
        now + original.required_cpu_cycles / grant.allocated_cpu_cycles_per_s
        > original.deadline_time_s
    )


@pytest.mark.parametrize("now", [2.0, 3.0])
def test_expired_head_cannot_dispatch_or_be_bypassed(
    setup: tuple[CpuResourceManager, FifoTaskScheduler], now: float
) -> None:
    resources, scheduler = setup
    expired = scheduler.enqueue(task("expired", deadline=2.0), LOCAL, HIGH, 0.0)
    waiting = scheduler.enqueue(task("next"), LOCAL, LOW, 0.0)
    result = scheduler.try_dispatch(LOCAL, now)
    assert result.outcome is DispatchOutcome.EXPIRED
    assert result.entry is expired
    assert result.reservation is None
    assert scheduler.waiting(LOCAL) == (expired, waiting)
    assert resources.snapshot(LOCAL).allocated_cpu_cycles_per_s == 0.0
    assert scheduler.expire_waiting(LOCAL, now) == (expired,)
    result = scheduler.try_dispatch(LOCAL, now)
    assert result.entry is waiting
    assert result.reservation is not None
    assert result.reservation.reservation_id == "reservation-1"


def test_expiration_removes_entries_behind_head_and_preserves_running_grants(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    scheduler.enqueue(task("running", deadline=2.0), LOCAL, MEDIUM, 0.0)
    grant = scheduler.try_dispatch(LOCAL, 0.0).reservation
    assert grant is not None
    head = scheduler.enqueue(task("head"), LOCAL, HIGH, 0.0)
    expired_one = scheduler.enqueue(task("expired-1", deadline=2.0), LOCAL, LOW, 0.0)
    survivor = scheduler.enqueue(task("survivor"), LOCAL, LOW, 0.0)
    expired_two = scheduler.enqueue(task("expired-2", deadline=1.0), LOCAL, LOW, 0.0)
    other = scheduler.enqueue(
        task("elsewhere", device=OTHER.instance_id, deadline=2.0), OTHER, LOW, 0.0
    )
    before = resources.snapshot(LOCAL)

    assert scheduler.expire_waiting(LOCAL, 2.0) == (expired_one, expired_two)
    assert scheduler.waiting(LOCAL) == (head, survivor)
    assert scheduler.waiting(OTHER) == (other,)
    assert scheduler.expire_waiting(LOCAL, 2.0) == ()
    assert resources.snapshot(LOCAL) == before
    assert resources.release(grant.reservation_id) is ReleaseOutcome.RELEASED


def test_duplicate_active_reservation_is_fatal_and_preserves_accounting(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    resources.reserve("duplicate", EDGE, LOW, 0.0)
    queued = scheduler.enqueue(task("duplicate"), LOCAL, LOW, 0.0)
    before = resources.snapshot(EDGE)
    with pytest.raises(SchedulerInvariantError, match="rejected"):
        scheduler.try_dispatch(LOCAL, 0.0)
    assert scheduler.waiting(LOCAL) == (queued,)
    assert resources.snapshot(EDGE) == before
    assert resources.snapshot(LOCAL).allocated_cpu_cycles_per_s == 0.0


def test_queue_snapshot_does_not_expose_mutable_state(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    _, scheduler = setup
    one = scheduler.enqueue(task("one"), LOCAL, LOW, 0.0)
    snapshot = scheduler.waiting(LOCAL)
    with pytest.raises(FrozenInstanceError):
        one.enqueue_sequence = 5  # type: ignore[misc]
    two = scheduler.enqueue(task("two"), LOCAL, LOW, 0.0)
    assert snapshot == (one,)
    assert scheduler.waiting(LOCAL) == (one, two)


def test_post_reservation_failure_rolls_back_once_and_keeps_fifo_position(
    setup: tuple[CpuResourceManager, FifoTaskScheduler], monkeypatch: pytest.MonkeyPatch
) -> None:
    resources, scheduler = setup
    first = scheduler.enqueue(task("first"), LOCAL, MEDIUM, 0.0)
    second = scheduler.enqueue(task("second"), LOCAL, MEDIUM, 0.0)
    before = resources.snapshot(LOCAL)
    release = Mock(wraps=resources.release)
    monkeypatch.setattr(resources, "release", release)
    failure = RuntimeError("failed to construct dispatch result")
    with monkeypatch.context() as patch:
        patch.setattr("edgepilot.scheduling.fifo.DispatchResult", Mock(side_effect=failure))
        with pytest.raises(RuntimeError) as caught:
            scheduler.try_dispatch(LOCAL, 1.0)
    assert caught.value is failure
    release.assert_called_once_with("reservation-1")
    assert resources.snapshot(LOCAL) == before
    assert resources.release("reservation-1") is ReleaseOutcome.ALREADY_RELEASED
    assert scheduler.waiting(LOCAL) == (first, second)
    result = scheduler.try_dispatch(LOCAL, 1.0)
    assert result.entry is first
    assert result.reservation is not None
    assert result.reservation.reservation_id == "reservation-2"
    assert scheduler.waiting(LOCAL) == (second,)


@pytest.mark.parametrize("cleanup_raises", [False, True])
def test_uncertain_rollback_is_reported_as_fatal(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
    monkeypatch: pytest.MonkeyPatch,
    cleanup_raises: bool,
) -> None:
    resources, scheduler = setup
    entry = scheduler.enqueue(task("first"), LOCAL, LOW, 0.0)
    grant_cleanup = Mock(
        side_effect=RuntimeError("release failed") if cleanup_raises else None,
        return_value=ReleaseOutcome.UNKNOWN_RESERVATION,
    )
    monkeypatch.setattr(resources, "release", grant_cleanup)
    monkeypatch.setattr("edgepilot.scheduling.fifo.DispatchResult", Mock(side_effect=MemoryError))
    with pytest.raises(SchedulerInvariantError, match="provisional grant"):
        scheduler.try_dispatch(LOCAL, 1.0)
    grant_cleanup.assert_called_once_with("reservation-1")
    assert scheduler.waiting(LOCAL) == (entry,)


def test_identical_workloads_replay_with_identical_results() -> None:
    def run() -> list[tuple[str, DispatchOutcome, str | None]]:
        resources = CpuResourceManager({LOCAL: 100.0, OTHER: 80.0})
        scheduler = FifoTaskScheduler(resources, (OTHER, LOCAL))
        scheduler.enqueue(task("local-1"), LOCAL, HIGH, 0.0)
        scheduler.enqueue(task("local-2"), LOCAL, MEDIUM, 0.0)
        scheduler.enqueue(task("other", device=OTHER.instance_id), OTHER, MEDIUM, 0.0)
        trace = []
        for destination in scheduler.destinations:
            while True:
                result = scheduler.try_dispatch(destination, 1.0)
                grant = result.reservation
                trace.append(
                    (
                        destination.instance_id,
                        result.outcome,
                        grant.reservation_id if grant else None,
                    )
                )
                if grant is None:
                    break
        return trace

    assert (
        run()
        == run()
        == [
            (OTHER.instance_id, DispatchOutcome.DISPATCHED, "reservation-1"),
            (OTHER.instance_id, DispatchOutcome.EMPTY, None),
            (LOCAL.instance_id, DispatchOutcome.DISPATCHED, "reservation-2"),
            (LOCAL.instance_id, DispatchOutcome.INSUFFICIENT_CAPACITY, None),
        ]
    )


def test_provisional_rollback_restores_exact_fifo_entry_and_capacity(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resources, scheduler = setup
    unrelated_grant = resources.reserve("running", OTHER, LOW, 0.0)
    other_entry = scheduler.enqueue(task("other", device=OTHER.instance_id), OTHER, LOW, 0.0)
    head = scheduler.enqueue(task("head"), LOCAL, HIGH, 0.0)
    tied = scheduler.enqueue(task("tied"), LOCAL, LOW, 0.0)
    before = resources.snapshot(LOCAL)
    other_before = resources.snapshot(OTHER)
    result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    grant = result.reservation
    assert result.entry is head
    assert grant is not None
    assert scheduler.waiting(LOCAL) == (tied,)
    assert resources.snapshot(LOCAL).allocated_cpu_cycles_per_s == 75.0
    release = Mock(wraps=resources.release)
    monkeypatch.setattr(resources, "release", release)

    assert scheduler.rollback_dispatch(result) is head
    restored, following = scheduler.waiting(LOCAL)
    assert restored is head
    assert following is tied
    assert scheduler.waiting(OTHER) == (other_entry,)
    assert resources.snapshot(LOCAL) == before
    assert resources.snapshot(OTHER) == other_before
    with pytest.raises(ValueError, match="pending provisional"):
        scheduler.rollback_dispatch(result)
    release.assert_called_once_with(grant.reservation_id)
    assert resources.release(grant.reservation_id) is ReleaseOutcome.ALREADY_RELEASED

    next_entry = scheduler.enqueue(task("next"), LOCAL, LOW, 0.0)
    assert next_entry.enqueue_sequence == tied.enqueue_sequence + 1
    retry = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    assert retry.entry is head
    assert retry.reservation is not None
    assert retry.reservation.reservation_id != grant.reservation_id
    retry_snapshot = resources.snapshot(LOCAL)
    with pytest.raises(ValueError, match="pending provisional"):
        scheduler.rollback_dispatch(result)
    assert resources.snapshot(LOCAL) == retry_snapshot
    scheduler.finalize_dispatch(retry)
    assert scheduler.waiting(LOCAL) == (tied, next_entry)
    assert resources.release(unrelated_grant.reservation_id) is ReleaseOutcome.RELEASED


def test_only_original_pending_result_can_finalize_or_roll_back(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    foreign_resources = CpuResourceManager({LOCAL: 100.0})
    foreign_scheduler = FifoTaskScheduler(foreign_resources, (LOCAL,))
    scheduler.enqueue(task("same-task"), LOCAL, HIGH, 0.0)
    foreign_scheduler.enqueue(task("same-task"), LOCAL, HIGH, 0.0)
    empty = scheduler.try_dispatch(OTHER, 0.0)
    result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    foreign = foreign_scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    fabricated = DispatchResult(result.outcome, result.entry, result.reservation)
    assert fabricated == foreign == result
    before = resources.snapshot(LOCAL)
    for invalid in (empty, foreign, fabricated):
        with pytest.raises(ValueError, match="pending provisional"):
            scheduler.rollback_dispatch(invalid)
        with pytest.raises(ValueError, match="pending provisional"):
            scheduler.finalize_dispatch(invalid)
        assert scheduler.waiting(LOCAL) == ()
        assert resources.snapshot(LOCAL) == before
        assert foreign_resources.snapshot(LOCAL) == before

    scheduler.finalize_dispatch(result)
    assert resources.snapshot(LOCAL) == before
    with pytest.raises(ValueError, match="pending provisional"):
        scheduler.rollback_dispatch(result)
    with pytest.raises(ValueError, match="pending provisional"):
        scheduler.finalize_dispatch(result)
    assert resources.snapshot(LOCAL) == before
    assert foreign_scheduler.rollback_dispatch(foreign) is foreign.entry


def test_queue_mutations_require_resolution_and_cannot_create_duplicate_waiter(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    original = task("same")
    entry = scheduler.enqueue(original, LOCAL, LOW, 0.0)
    result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    before = resources.snapshot(LOCAL)

    with pytest.raises(ValueError, match="resolve the provisional dispatch"):
        scheduler.enqueue(original, EDGE, LOW, 1.0)
    with pytest.raises(ValueError, match="resolve the provisional dispatch"):
        scheduler.expire_waiting(LOCAL, 1.0)
    with pytest.raises(ValueError, match="resolve the provisional dispatch"):
        scheduler.try_dispatch(OTHER, 1.0)
    assert scheduler.waiting(EDGE) == ()
    assert scheduler.waiting(LOCAL) == ()
    assert resources.snapshot(LOCAL) == before
    assert scheduler.rollback_dispatch(result) is entry
    assert scheduler.waiting(LOCAL) == (entry,)


def test_ordinary_dispatch_does_not_leave_rollback_state(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    scheduler.enqueue(task("ordinary"), LOCAL, MEDIUM, 0.0)
    result = scheduler.try_dispatch(LOCAL, 1.0)
    with pytest.raises(ValueError, match="pending provisional"):
        scheduler.rollback_dispatch(result)
    assert resources.snapshot(LOCAL).allocated_cpu_cycles_per_s == 50.0
    assert scheduler.waiting(LOCAL) == ()
    scheduler.enqueue(task("next"), LOCAL, MEDIUM, 1.0)


def test_unsuccessful_provisional_attempt_does_not_require_resolution(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    running = resources.reserve("running", LOCAL, MEDIUM, 0.0)
    head = scheduler.enqueue(task("blocked"), LOCAL, HIGH, 0.0)
    result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    assert result.outcome is DispatchOutcome.INSUFFICIENT_CAPACITY
    with pytest.raises(ValueError, match="pending provisional"):
        scheduler.rollback_dispatch(result)
    assert scheduler.waiting(LOCAL) == (head,)
    resources.release(running.reservation_id)
    retry = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    assert retry.entry is head
    scheduler.finalize_dispatch(retry)


def test_previously_released_provisional_grant_is_fatal_and_queue_stays_unmodified(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
) -> None:
    resources, scheduler = setup
    scheduler.enqueue(task("first"), LOCAL, LOW, 0.0)
    tail = scheduler.enqueue(task("tail"), LOCAL, LOW, 0.0)
    result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    grant = result.reservation
    assert grant is not None
    assert resources.release(grant.reservation_id) is ReleaseOutcome.RELEASED
    other = resources.reserve("first", LOCAL, LOW, 1.0)
    before = resources.snapshot(LOCAL)

    with pytest.raises(SchedulerInvariantError, match="already_released"):
        scheduler.rollback_dispatch(result)
    assert scheduler.waiting(LOCAL) == (tail,)
    assert resources.snapshot(LOCAL) == before
    assert resources.release(other.reservation_id) is ReleaseOutcome.RELEASED


@pytest.mark.parametrize("release_raises", [False, True])
def test_rollback_does_not_publish_queue_when_cleanup_cannot_be_confirmed(
    setup: tuple[CpuResourceManager, FifoTaskScheduler],
    monkeypatch: pytest.MonkeyPatch,
    release_raises: bool,
) -> None:
    resources, scheduler = setup
    scheduler.enqueue(task("first"), LOCAL, LOW, 0.0)
    result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    grant = result.reservation
    assert grant is not None
    release = Mock(
        side_effect=RuntimeError("release failed") if release_raises else None,
        return_value=ReleaseOutcome.UNKNOWN_RESERVATION,
    )
    monkeypatch.setattr(resources, "release", release)
    with pytest.raises(SchedulerInvariantError, match="provisional grant"):
        scheduler.rollback_dispatch(result)
    assert scheduler.waiting(LOCAL) == ()
    with pytest.raises(ValueError, match="pending provisional"):
        scheduler.rollback_dispatch(result)
    release.assert_called_once_with(grant.reservation_id)


def test_rollback_replay_is_deterministic() -> None:
    def run() -> list[tuple[int, str]]:
        resources = CpuResourceManager({LOCAL: 100.0})
        scheduler = FifoTaskScheduler(resources, (LOCAL,))
        for name in ("first", "second"):
            scheduler.enqueue(task(name), LOCAL, MEDIUM, 0.0)
        trace = []
        for resolve in (
            scheduler.rollback_dispatch,
            scheduler.finalize_dispatch,
            scheduler.finalize_dispatch,
        ):
            result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
            assert result.entry is not None and result.reservation is not None
            trace.append((result.entry.enqueue_sequence, result.reservation.reservation_id))
            resolve(result)
        return trace

    assert run() == run() == [(0, "reservation-1"), (0, "reservation-2"), (1, "reservation-3")]


def test_rollback_preparation_failure_leaves_queue_and_grant_unchanged(
    setup: tuple[CpuResourceManager, FifoTaskScheduler], monkeypatch: pytest.MonkeyPatch
) -> None:
    resources, scheduler = setup
    scheduler.enqueue(task("first"), LOCAL, LOW, 0.0)
    tail = scheduler.enqueue(task("tail"), LOCAL, LOW, 0.0)
    result = scheduler.try_dispatch(LOCAL, 1.0, provisional=True)
    before = resources.snapshot(LOCAL)
    monkeypatch.setattr("edgepilot.scheduling.fifo.insort_right", Mock(side_effect=MemoryError))
    with pytest.raises(SchedulerInvariantError, match="prepare the restored queue"):
        scheduler.rollback_dispatch(result)
    assert resources.snapshot(LOCAL) == before
    assert scheduler.waiting(LOCAL) == (tail,)


@pytest.mark.parametrize("provisional", [False, True])
def test_release_completed_preserves_fifo_and_unrelated_grant(
    setup: tuple[CpuResourceManager, FifoTaskScheduler], provisional: bool
) -> None:
    resources, scheduler = setup
    scheduler.enqueue(task("completed"), LOCAL, MEDIUM, 0.0)
    result = scheduler.try_dispatch(LOCAL, 0.0, provisional=provisional)
    grant = result.reservation
    assert grant is not None
    if provisional:
        with pytest.raises(ValueError, match="resolve the provisional dispatch"):
            scheduler.release_completed(grant.reservation_id)
        assert resources.snapshot(LOCAL).available_cpu_cycles_per_s == 50.0
        scheduler.finalize_dispatch(result)

    scheduler.enqueue(task("unrelated"), LOCAL, MEDIUM, 0.0)
    unrelated = scheduler.try_dispatch(LOCAL, 0.0).reservation
    assert unrelated is not None
    head = scheduler.enqueue(task("head"), LOCAL, MEDIUM, 0.0)
    tail = scheduler.enqueue(task("tail"), LOCAL, LOW, 0.0)
    assert scheduler.try_dispatch(LOCAL, 1.0).outcome is DispatchOutcome.INSUFFICIENT_CAPACITY

    assert scheduler.release_completed(grant.reservation_id) is ReleaseOutcome.RELEASED
    assert scheduler.release_completed(grant.reservation_id) is ReleaseOutcome.ALREADY_RELEASED
    assert scheduler.release_completed("unknown") is ReleaseOutcome.UNKNOWN_RESERVATION
    with pytest.raises(ValueError, match="reservation_id must be a string"):
        scheduler.release_completed(None)
    assert resources.snapshot(LOCAL).available_cpu_cycles_per_s == 50.0
    assert scheduler.waiting(LOCAL) == (head, tail)
    assert scheduler.try_dispatch(LOCAL, 1.0).entry is head
    assert scheduler.waiting(LOCAL) == (tail,)
    assert scheduler.release_completed(unrelated.reservation_id) is ReleaseOutcome.RELEASED
