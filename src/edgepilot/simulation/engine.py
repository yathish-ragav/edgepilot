"""Deterministic virtual time and event ordering for a single simulation run."""

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum
from heapq import heappop, heappush
from typing import Generic, TypeVar

Payload = TypeVar("Payload")


class EventPhase(IntEnum):
    """Same-time event priorities, in processing order.

    COMPLETION includes compute, transfer completions and related resource
    releases or availability updates. Handlers schedule dispatch in DISPATCH
    so completion, deadline and arrival work can drain first.
    """

    COMPLETION = 0
    DEADLINE = 1
    ARRIVAL = 2
    DISPATCH = 3


@dataclass(frozen=True, order=True, slots=True)
class ScheduledEvent(Generic[Payload]):
    """Calendar entry ordered by virtual seconds, phase and insertion sequence."""

    timestamp_s: float
    phase: EventPhase
    sequence: int
    payload: Payload = field(compare=False)


class DiscreteEventEngine(Generic[Payload]):
    """Process events on a single thread, starting at zero virtual seconds."""

    def __init__(self) -> None:
        self._calendar: list[ScheduledEvent[Payload]] = []
        self._now_s = 0.0
        self._phase: EventPhase | None = None
        self._next_sequence = 0
        self._running = False
        self._failed = False

    @property
    def now_s(self) -> float:
        """Current virtual time in seconds."""
        return self._now_s

    def pending_events(self) -> tuple[ScheduledEvent[Payload], ...]:
        """Return a snapshot in processing order with caller-owned payload references.

        During a callback the current event is still pending. After a failure
        it remains first in the snapshot.
        """
        return tuple(sorted(self._calendar))

    def schedule(
        self, timestamp_s: float, phase: EventPhase, payload: Payload
    ) -> ScheduledEvent[Payload]:
        """Schedule an event in an open phase and return its immutable calendar entry.

        Payloads remain caller-owned. Keep them stable while scheduled to
        preserve deterministic behavior.

        Raise ValueError for invalid timestamps, phases or closed time slots.
        Raise RuntimeError if a handler has failed and stopped the engine.
        """
        if self._failed:
            raise RuntimeError("the event engine stopped after a handler failure")
        if isinstance(timestamp_s, bool) or not isinstance(timestamp_s, (int, float)):
            raise ValueError("timestamp_s must be a finite number of seconds")
        try:
            timestamp = float(timestamp_s)
        except OverflowError as error:
            raise ValueError("timestamp_s must be a finite number of seconds") from error
        if not math.isfinite(timestamp) or timestamp != timestamp_s:
            raise ValueError("timestamp_s must be finite and exactly representable as a float")
        if not isinstance(phase, EventPhase):
            raise ValueError("phase must be an EventPhase")
        if timestamp < self._now_s:
            raise ValueError("cannot schedule an event in the past")
        if timestamp == self._now_s and self._phase is not None:
            if not self._running:
                raise ValueError("cannot schedule an event at a closed timestamp")
            if phase < self._phase:
                raise ValueError("cannot schedule an event in a closed phase")

        event = ScheduledEvent(timestamp, phase, self._next_sequence, payload)
        heappush(self._calendar, event)
        self._next_sequence += 1
        return event

    def run(
        self,
        handler: Callable[[ScheduledEvent[Payload]], None],
        *,
        pause_before: Callable[[ScheduledEvent[Payload]], bool] | None = None,
    ) -> None:
        """Call handler for each event until the calendar is empty.

        An empty calendar leaves the clock where it is. Handlers may schedule
        events, but reentrant runs raise RuntimeError. If a handler raises, its
        exception propagates and the engine permanently stops at that event.
        The failed event and pending work remain available for inspection.
        Handler side effects, including successfully scheduled events, persist.
        A matching pause leaves that event pending without invoking the handler.
        """
        if self._running:
            raise RuntimeError("the event engine is already running")
        if self._failed:
            raise RuntimeError("the event engine stopped after a handler failure")

        self._running = True
        try:
            while self._calendar:
                event = self._calendar[0]
                if pause_before is not None and pause_before(event):
                    return
                self._now_s = event.timestamp_s
                self._phase = event.phase
                try:
                    handler(event)
                except BaseException:
                    self._failed = True
                    raise
                # Handler insertions can only follow the current event.
                heappop(self._calendar)
        finally:
            self._running = False
