"""Instance-scoped compute queues for admitted tasks."""

import math
from bisect import insort_right
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    ResourceReservation,
    Task,
)
from edgepilot.resource_management import (
    CpuResourceManager,
    DuplicateReservationError,
    InsufficientCapacityError,
    ReleaseOutcome,
)


class DispatchOutcome(StrEnum):
    """Result of attempting to dispatch one destination's head."""

    DISPATCHED = "dispatched"
    EMPTY = "empty"
    INSUFFICIENT_CAPACITY = "insufficient_capacity"
    EXPIRED = "expired"


class SchedulerInvariantError(RuntimeError):
    """Fatal scheduler or resource inconsistency that must stop the run."""


@dataclass(frozen=True, slots=True)
class QueueEntry:
    """An admitted compute assignment with its original task and queue-entry time."""

    task: Task
    destination: DestinationInstance
    tier: CpuAllocationTier
    compute_queue_entry_time_s: float
    enqueue_sequence: int


@dataclass(frozen=True, slots=True)
class DispatchResult:
    """Dispatch outcome and head entry, with a reservation only on success."""

    outcome: DispatchOutcome
    entry: QueueEntry | None = None
    reservation: ResourceReservation | None = None


def _fifo_key(entry: QueueEntry) -> tuple[float, int]:
    return entry.compute_queue_entry_time_s, entry.enqueue_sequence


def _virtual_time(value: float, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number of seconds")
    try:
        timestamp = float(value)
    except OverflowError as error:
        raise ValueError(f"{field} must be finite") from error
    if not math.isfinite(timestamp) or timestamp < 0 or timestamp != value:
        raise ValueError(f"{field} must be finite, non-negative and exactly representable")
    return timestamp


class FifoTaskScheduler:
    """Own compute queues for one run, called in simulation event order.

    Callers supply virtual time and admitted assignments. In the dispatch
    phase, visit destinations in configured order and retry each destination
    after each successful dispatch until its queue is empty or blocked.

    For pipeline setup, inspect the head with waiting() and validate its
    assignment, start and completion before try_dispatch(provisional=True).
    Apply lifecycle updates and insert the completion event last. On a
    recoverable setup failure, undo pipeline effects and call
    rollback_dispatch(). On success, call finalize_dispatch(). Resolve the
    provisional result before leaving the handler or mutating scheduler
    queues again. The scheduler owns provisional grant cleanup until
    resolution. The caller enforces running and terminal task eligibility.
    """

    def __init__(
        self, resource_manager: CpuResourceManager, destinations: Iterable[DestinationInstance]
    ) -> None:
        self._resources = resource_manager
        self._queues: dict[DestinationInstance, list[QueueEntry]] = {}
        for destination in destinations:
            resource_manager.snapshot(destination)
            if destination in self._queues:
                raise ValueError("duplicate scheduler destination")
            self._queues[destination] = []
        self._next_sequence = 0
        self._provisional: tuple[DispatchResult, QueueEntry, ResourceReservation] | None = None

    @property
    def destinations(self) -> tuple[DestinationInstance, ...]:
        """Destination instances in configured dispatch order."""
        return tuple(self._queues)

    def _queue(self, destination: DestinationInstance) -> list[QueueEntry]:
        if not isinstance(destination, DestinationInstance) or destination not in self._queues:
            raise ValueError("destination must be a configured DestinationInstance")
        return self._queues[destination]

    def _require_resolved_dispatch(self) -> None:
        if self._provisional is not None:
            raise ValueError("resolve the provisional dispatch before changing queues")

    def enqueue(
        self,
        task: Task,
        destination: DestinationInstance,
        tier: CpuAllocationTier,
        compute_queue_entry_time_s: float,
    ) -> QueueEntry:
        """Enqueue an admitted assignment at or after arrival and before its deadline.

        Reject a task ID already waiting in any queue. The caller owns
        lifecycle eligibility and must prevent running or terminal tasks
        from being enqueued.
        """
        self._require_resolved_dispatch()
        queue = self._queue(destination)
        if not isinstance(task, Task):
            raise ValueError("task must be a Task")
        if not isinstance(tier, CpuAllocationTier):
            raise ValueError("tier must be a CpuAllocationTier")
        if (
            destination.kind is ExecutionDestination.LOCAL
            and destination.instance_id != task.device_id
        ):
            raise ValueError("local destination must be the originating device")

        entry_time = _virtual_time(compute_queue_entry_time_s, "compute_queue_entry_time_s")
        if not task.arrival_time_s <= entry_time < task.deadline_time_s:
            raise ValueError("queue entry must be at or after arrival and before the deadline")
        if any(
            task.task_id == entry.task.task_id for items in self._queues.values() for entry in items
        ):
            raise ValueError(f"task is already queued: {task.task_id!r}")

        entry = QueueEntry(task, destination, tier, entry_time, self._next_sequence)
        insort_right(queue, entry, key=_fifo_key)
        self._next_sequence += 1
        return entry

    def waiting(self, destination: DestinationInstance) -> tuple[QueueEntry, ...]:
        """Return an immutable FIFO snapshot for this destination."""
        return tuple(self._queue(destination))

    def try_dispatch(
        self, destination: DestinationInstance, now_s: float, *, provisional: bool = False
    ) -> DispatchResult:
        """Attempt only the FIFO head, leaving blocked or expired entries in place.

        Invoke expire_waiting in the deadline phase before dispatch. A
        successful result hands the grant to the caller. A recoverable failure
        before the scheduler commits removal releases the provisional grant
        and propagates the original exception with the head still in place.
        SchedulerInvariantError signals a fatal error.

        With provisional=True, a successful result must be finalized or
        rolled back before the next queue mutation. The scheduler retains
        only that result until resolution. Ordinary dispatch transfers the
        grant immediately and retains no rollback information.
        """
        self._require_resolved_dispatch()
        queue = self._queue(destination)
        now = _virtual_time(now_s, "now_s")
        if not queue:
            return DispatchResult(DispatchOutcome.EMPTY)
        entry = queue[0]
        if now < entry.compute_queue_entry_time_s:
            raise ValueError("dispatch time precedes the head's queue entry")
        if now >= entry.task.deadline_time_s:
            return DispatchResult(DispatchOutcome.EXPIRED, entry)

        try:
            grant = self._resources.reserve(entry.task.task_id, destination, entry.tier, now)
        except InsufficientCapacityError:
            return DispatchResult(DispatchOutcome.INSUFFICIENT_CAPACITY, entry)
        except (DuplicateReservationError, ValueError) as error:
            raise SchedulerInvariantError(
                "resource manager rejected a queued assignment"
            ) from error

        # Build the result before committing queue removal so failure can
        # leave the head and its original sequence in place.
        try:
            result = DispatchResult(DispatchOutcome.DISPATCHED, entry, grant)
            if provisional:
                self._provisional = (result, entry, grant)
        except BaseException:
            self._release_provisional(grant)
            raise
        del queue[0]
        return result

    def _release_provisional(self, grant: ResourceReservation) -> None:
        try:
            released = self._resources.release(grant.reservation_id)
        except BaseException as error:
            raise SchedulerInvariantError("could not release the provisional grant") from error
        if released is not ReleaseOutcome.RELEASED:
            raise SchedulerInvariantError(f"provisional grant release returned {released}")

    def _require_provisional(
        self, result: DispatchResult
    ) -> tuple[DispatchResult, QueueEntry, ResourceReservation]:
        pending = self._provisional
        if pending is None or result is not pending[0]:
            raise ValueError("result is not this scheduler's pending provisional dispatch")
        return pending

    def validate_provisional_dispatch(self, result: DispatchResult) -> None:
        """Check the returned entry and grant against the rollback authority."""
        _, entry, grant = self._require_provisional(result)
        if result.entry is not entry or result.reservation is not grant:
            raise SchedulerInvariantError("provisional dispatch entry or grant identity changed")

    def finalize_dispatch(self, result: DispatchResult) -> None:
        """Close a successful provisional dispatch and leave its grant active.

        Pass the original result after pipeline setup. Invalid or consumed
        results raise ValueError with no state change.
        """
        self._require_provisional(result)
        self._provisional = None

    def rollback_dispatch(self, result: DispatchResult) -> QueueEntry:
        """Release a pending provisional grant and restore its original FIFO entry.

        Pass the original result during synchronous setup, before handing the
        grant off to a running task. Invalid or consumed results raise
        ValueError. Cleanup or restoration failure raises SchedulerInvariantError
        and requires stopping the run.
        """
        _, entry, grant = self._require_provisional(result)
        try:
            # Prepare the restored queue before releasing the grant. Publish
            # it only after the Resource Manager confirms the release.
            restored = self._queues[entry.destination].copy()
            insort_right(restored, entry, key=_fifo_key)
        except BaseException as error:
            raise SchedulerInvariantError("could not prepare the restored queue") from error
        # A release attempt consumes rollback authority even when cleanup
        # cannot be confirmed and the caller must stop the run.
        self._provisional = None
        self._release_provisional(grant)
        try:
            self._queues[entry.destination] = restored
        except BaseException as error:
            raise SchedulerInvariantError("could not restore the queue after release") from error
        return entry

    def release_completed(self, reservation_id: str) -> ReleaseOutcome:
        """Request release after the caller validates a running task's completion.

        Raise ValueError if a provisional dispatch is unresolved or if the
        Resource Manager rejects the ID type. No queue entries are changed.
        The Resource Manager owns accounting and distinguishes RELEASED,
        ALREADY_RELEASED and UNKNOWN_RESERVATION. Only RELEASED confirms
        completion cleanup.
        """
        self._require_resolved_dispatch()
        return self._resources.release(reservation_id)

    def expire_waiting(
        self, destination: DestinationInstance, now_s: float
    ) -> tuple[QueueEntry, ...]:
        """Remove every waiting entry due by now and return them in FIFO order."""
        self._require_resolved_dispatch()
        queue = self._queue(destination)
        now = _virtual_time(now_s, "now_s")
        expired = []
        retained = []
        for entry in queue:
            if entry.task.deadline_time_s <= now:
                expired.append(entry)
            else:
                retained.append(entry)
        queue[:] = retained
        return tuple(expired)
