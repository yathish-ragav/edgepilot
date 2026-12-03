import math
import sys
from dataclasses import FrozenInstanceError

import pytest

from edgepilot.simulation import DiscreteEventEngine, EventPhase, ScheduledEvent


def test_empty_calendar_keeps_initial_time_and_leaves_zero_open() -> None:
    engine = DiscreteEventEngine[str]()
    seen: list[ScheduledEvent[str]] = []
    assert engine.now_s == 0.0
    assert engine.pending_events() == ()
    engine.run(seen.append)
    assert seen == []
    assert engine.now_s == 0.0

    event = engine.schedule(0.0, EventPhase.ARRIVAL, "first")
    engine.run(seen.append)
    assert seen == [event]
    assert engine.now_s == 0.0


def test_out_of_order_insertions_advance_monotonically_to_each_timestamp() -> None:
    engine = DiscreteEventEngine[str]()
    last = engine.schedule(100.0, EventPhase.COMPLETION, "last")
    first = engine.schedule(1.0, EventPhase.DISPATCH, "first")
    middle = engine.schedule(20.0, EventPhase.DEADLINE, "middle")
    seen = []

    def handle(event: ScheduledEvent[str]) -> None:
        seen.append((engine.now_s, event))

    assert engine.pending_events() == (first, middle, last)
    engine.run(handle)
    assert seen == [(1.0, first), (20.0, middle), (100.0, last)]
    assert engine.pending_events() == ()
    engine.run(handle)
    assert len(seen) == 3
    assert engine.now_s == 100.0


def test_same_time_completion_updates_finish_before_deadline_arrival_and_dispatch() -> None:
    engine = DiscreteEventEngine[str]()
    engine.schedule(4.0, EventPhase.DISPATCH, "dispatch")
    engine.schedule(4.0, EventPhase.ARRIVAL, "arrival")
    engine.schedule(4.0, EventPhase.DEADLINE, "deadline")
    engine.schedule(4.0, EventPhase.COMPLETION, "compute completion")
    engine.schedule(4.0, EventPhase.COMPLETION, "other completion")
    seen: list[str] = []

    def handle(event: ScheduledEvent[str]) -> None:
        assert engine.now_s == 4.0
        seen.append(event.payload)
        if event.payload == "compute completion":
            engine.schedule(engine.now_s, EventPhase.COMPLETION, "resource release")
            engine.schedule(engine.now_s, EventPhase.DISPATCH, "dispatch after release")

    engine.run(handle)
    assert seen == [
        "compute completion",
        "other completion",
        "resource release",
        "deadline",
        "arrival",
        "dispatch",
        "dispatch after release",
    ]


def test_deadline_observes_completion_at_same_timestamp() -> None:
    engine = DiscreteEventEngine[str]()
    engine.schedule(3.0, EventPhase.DEADLINE, "deadline")
    engine.schedule(3.0, EventPhase.COMPLETION, "delivered")
    delivered = False
    deadline_checks: list[bool] = []

    def handle(event: ScheduledEvent[str]) -> None:
        nonlocal delivered
        if event.payload == "delivered":
            delivered = True
        else:
            deadline_checks.append(delivered)

    engine.run(handle)
    assert deadline_checks == [True]


def test_same_phase_order_does_not_compare_payloads() -> None:
    class Payload:
        def __eq__(self, other: object) -> bool:
            raise AssertionError("payload equality must not be used")

        def __lt__(self, other: object) -> bool:
            raise AssertionError("payload ordering must not be used")

    engine = DiscreteEventEngine[Payload]()
    events = [engine.schedule(0.0, EventPhase.ARRIVAL, Payload()) for _ in range(4)]
    seen: list[ScheduledEvent[Payload]] = []
    engine.run(seen.append)
    assert [event.sequence for event in seen] == [0, 1, 2, 3]
    assert all(actual is expected for actual, expected in zip(seen, events, strict=True))


def test_closed_phase_rejection_preserves_state_and_future_phases_begin_open() -> None:
    engine = DiscreteEventEngine[str]()
    arrival = engine.schedule(1.0, EventPhase.ARRIVAL, "arrival")
    dispatch = engine.schedule(1.0, EventPhase.DISPATCH, "dispatch")
    seen: list[str] = []

    def handle(event: ScheduledEvent[str]) -> None:
        seen.append(event.payload)
        if event is arrival:
            before = engine.pending_events()
            for phase in (EventPhase.COMPLETION, EventPhase.DEADLINE):
                with pytest.raises(ValueError, match="closed phase"):
                    engine.schedule(1.0, phase, "too late")
                assert engine.pending_events() == before
                assert engine.now_s == 1.0
            next_event = engine.schedule(2.0, EventPhase.COMPLETION, "future completion")
            assert next_event.sequence == dispatch.sequence + 1

    engine.run(handle)
    assert seen == ["arrival", "dispatch", "future completion"]


@pytest.mark.parametrize("phase", list(EventPhase))
def test_processed_timestamp_stays_closed_even_when_dispatch_had_no_events(
    phase: EventPhase,
) -> None:
    engine = DiscreteEventEngine[str]()
    event = engine.schedule(1.0, EventPhase.COMPLETION, "complete")
    seen: list[ScheduledEvent[str]] = []
    engine.run(seen.append)

    with pytest.raises(ValueError, match="closed timestamp"):
        engine.schedule(1.0, phase, "too late")
    assert engine.pending_events() == ()
    assert engine.now_s == 1.0

    future = engine.schedule(2.0, EventPhase.COMPLETION, "future")
    assert future.sequence == event.sequence + 1
    engine.run(seen.append)
    assert seen == [event, future]


def test_past_timestamp_rejected_at_start_and_after_advancing() -> None:
    engine = DiscreteEventEngine[str]()
    with pytest.raises(ValueError, match="past"):
        engine.schedule(-math.ulp(0.0), EventPhase.ARRIVAL, "past")
    event = engine.schedule(1.0, EventPhase.ARRIVAL, "arrival")

    def handle(current: ScheduledEvent[str]) -> None:
        with pytest.raises(ValueError, match="past"):
            engine.schedule(math.nextafter(1.0, 0.0), current.phase, "past")
        assert engine.pending_events() == (event,)

    engine.run(handle)
    with pytest.raises(ValueError, match="past"):
        engine.schedule(0.0, EventPhase.COMPLETION, "past")
    assert engine.now_s == 1.0


@pytest.mark.parametrize(
    "invalid", [math.nan, math.inf, -math.inf, True, "1", None, 10**400, 2**53 + 1]
)
def test_invalid_timestamp_preserves_calendar_clock_and_sequence(invalid: float) -> None:
    engine = DiscreteEventEngine[str]()
    event = engine.schedule(1.0, EventPhase.ARRIVAL, "valid")
    with pytest.raises(ValueError, match="timestamp_s"):
        engine.schedule(invalid, EventPhase.ARRIVAL, "invalid")
    assert engine.pending_events() == (event,)
    assert engine.now_s == 0.0
    assert engine.schedule(2.0, EventPhase.ARRIVAL, "next").sequence == event.sequence + 1


def test_raw_phase_priority_is_rejected() -> None:
    engine = DiscreteEventEngine[str]()
    with pytest.raises(ValueError, match="phase"):
        engine.schedule(1.0, 0, "invalid")  # type: ignore[arg-type]
    assert engine.pending_events() == ()
    assert engine.schedule(1.0, EventPhase.COMPLETION, "valid").sequence == 0


def test_distinct_adjacent_floats_and_maximum_finite_timestamp() -> None:
    engine = DiscreteEventEngine[str]()
    timestamps = [math.ulp(0.0), 1.0, math.nextafter(1.0, math.inf), sys.float_info.max]
    for timestamp in reversed(timestamps):
        engine.schedule(timestamp, EventPhase.COMPLETION, "event")
    seen: list[float] = []
    engine.run(lambda event: seen.append(engine.now_s))
    assert seen == timestamps


def test_pending_snapshot_does_not_expose_mutable_calendar() -> None:
    engine = DiscreteEventEngine[str]()
    later = engine.schedule(2.0, EventPhase.ARRIVAL, "later")
    snapshot = engine.pending_events()
    with pytest.raises(FrozenInstanceError):
        later.timestamp_s = 0.0  # type: ignore[misc]
    earlier = engine.schedule(1.0, EventPhase.ARRIVAL, "earlier")
    assert snapshot == (later,)
    assert engine.pending_events() == (earlier, later)


def test_identical_dynamic_workloads_replay_identically() -> None:
    def replay() -> list[tuple[float, EventPhase, int, str]]:
        engine = DiscreteEventEngine[str]()
        for timestamp in (5, 1, 2, 2, 3):
            engine.schedule(timestamp, EventPhase.ARRIVAL, "arrival")
        seen: list[tuple[float, EventPhase, int, str]] = []

        def handle(event: ScheduledEvent[str]) -> None:
            seen.append((engine.now_s, event.phase, event.sequence, event.payload))
            if event.phase is EventPhase.ARRIVAL:
                engine.schedule(engine.now_s, EventPhase.DISPATCH, "dispatch")
            elif event.phase is EventPhase.DISPATCH:
                engine.schedule(engine.now_s + 1.0, EventPhase.COMPLETION, "completion")

        engine.run(handle)
        return seen

    first = replay()
    assert len(first) == 15
    assert replay() == first


def test_handler_failure_preserves_failed_event_and_prevents_continuation() -> None:
    engine = DiscreteEventEngine[str]()
    completed = engine.schedule(1.0, EventPhase.COMPLETION, "completed")
    failed = engine.schedule(2.0, EventPhase.ARRIVAL, "failed")
    later = engine.schedule(3.0, EventPhase.DEADLINE, "later")
    seen: list[ScheduledEvent[str]] = []
    failure = LookupError("handler failed")

    def handle(event: ScheduledEvent[str]) -> None:
        seen.append(event)
        if event is failed:
            engine.schedule(engine.now_s, EventPhase.DISPATCH, "scheduled before failure")
            raise failure

    with pytest.raises(LookupError) as caught:
        engine.run(handle)
    assert caught.value is failure
    assert seen == [completed, failed]
    assert engine.now_s == 2.0
    pending = engine.pending_events()
    assert pending == (
        failed,
        ScheduledEvent(2.0, EventPhase.DISPATCH, 3, "scheduled before failure"),
        later,
    )
    assert pending[1].payload == "scheduled before failure"
    with pytest.raises(RuntimeError, match="handler failure"):
        engine.run(seen.append)
    with pytest.raises(RuntimeError, match="handler failure"):
        engine.schedule(4.0, EventPhase.ARRIVAL, "unsupported")
    assert engine.pending_events() == pending
    assert seen == [completed, failed]


def test_reentrant_run_is_rejected_without_consuming_events() -> None:
    engine = DiscreteEventEngine[str]()
    first = engine.schedule(1.0, EventPhase.ARRIVAL, "first")
    later = engine.schedule(1.0, EventPhase.DISPATCH, "later")
    seen: list[ScheduledEvent[str]] = []

    def handle(event: ScheduledEvent[str]) -> None:
        if event is first:
            with pytest.raises(RuntimeError, match="already running"):
                engine.run(seen.append)
            assert engine.pending_events() == (first, later)
        seen.append(event)

    engine.run(handle)
    assert seen == [first, later]
