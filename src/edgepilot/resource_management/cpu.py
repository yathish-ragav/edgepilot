"""Instance-scoped CPU reservations for a single simulation run."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from edgepilot.domain.models import CpuAllocationTier, DestinationInstance, ResourceReservation

_CAPACITY_UNITS = 4


class InsufficientCapacityError(Exception):
    """The requested tier is temporarily unavailable at the destination."""


class DuplicateReservationError(Exception):
    """The task already holds an active CPU reservation."""


class ReleaseOutcome(StrEnum):
    """Result of releasing a reservation ID within this run."""

    RELEASED = "released"
    ALREADY_RELEASED = "already_released"
    UNKNOWN_RESERVATION = "unknown_reservation"


@dataclass(frozen=True, slots=True)
class ResourceSnapshot:
    """A point-in-time view of one destination's capacity in cycles per second."""

    destination: DestinationInstance
    nominal_cpu_cycles_per_s: float
    allocated_cpu_cycles_per_s: float
    available_cpu_cycles_per_s: float


@dataclass(slots=True)
class _CapacityPool:
    nominal_cpu_cycles_per_s: float
    used_units: int = 0

    def rate(self, units: int) -> float:
        return self.nominal_cpu_cycles_per_s * (units / _CAPACITY_UNITS)


@dataclass(frozen=True, slots=True)
class _ActiveReservation:
    task_id: str
    destination: DestinationInstance
    units: int


def _finite_number(value: float, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a finite number")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{field_name} must be a finite number") from error
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number")
    return number


class CpuResourceManager:
    """Own the CPU ledger for one run, called in simulation event order."""

    def __init__(self, capacities: Mapping[DestinationInstance, float]) -> None:
        """Configure nominal capacities in cycles per second."""
        self._pools: dict[DestinationInstance, _CapacityPool] = {}
        for destination, capacity in capacities.items():
            if not isinstance(destination, DestinationInstance):
                raise ValueError("destination must be a DestinationInstance")
            nominal = _finite_number(capacity, "nominal_cpu_cycles_per_s")
            if nominal <= 0:
                raise ValueError("nominal_cpu_cycles_per_s must be positive")
            pool = _CapacityPool(nominal)
            # Rounded subnormal quarters could make the sum of grants exceed nominal.
            if pool.rate(1) * _CAPACITY_UNITS != nominal:
                raise ValueError("nominal CPU capacity must have a representable quarter")
            self._pools[destination] = pool

        self._active: dict[str, _ActiveReservation] = {}
        self._active_tasks: set[str] = set()
        self._released: set[str] = set()
        self._next_id = 1

    def _pool(self, destination: DestinationInstance) -> _CapacityPool:
        if not isinstance(destination, DestinationInstance):
            raise ValueError("destination must be a DestinationInstance")
        try:
            return self._pools[destination]
        except KeyError as error:
            raise ValueError(f"unknown destination: {destination!r}") from error

    def reserve(
        self,
        task_id: str,
        destination: DestinationInstance,
        tier: CpuAllocationTier,
        reserved_at_s: float,
    ) -> ResourceReservation:
        """Grant a fixed tier or raise ValueError, DuplicateReservationError,
        or InsufficientCapacityError.
        """
        pool = self._pool(destination)
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be a non-empty string")
        if not isinstance(tier, CpuAllocationTier):
            raise ValueError("tier must be a CpuAllocationTier")
        timestamp = _finite_number(reserved_at_s, "reserved_at_s")
        if timestamp < 0:
            raise ValueError("reserved_at_s must be non-negative")
        if task_id in self._active_tasks:
            raise DuplicateReservationError(f"task already holds a reservation: {task_id!r}")

        units = int(tier.fraction * _CAPACITY_UNITS)
        if pool.used_units + units > _CAPACITY_UNITS:
            raise InsufficientCapacityError(f"insufficient CPU capacity at {destination!r}")

        reservation_id = f"reservation-{self._next_id}"
        reservation = ResourceReservation(
            reservation_id=reservation_id,
            task_id=task_id,
            destination=destination,
            allocated_cpu_cycles_per_s=pool.rate(units),
            reserved_at_s=timestamp,
        )
        self._active[reservation_id] = _ActiveReservation(task_id, destination, units)
        self._active_tasks.add(task_id)
        pool.used_units += units
        self._next_id += 1
        return reservation

    def release(self, reservation_id: str) -> ReleaseOutcome:
        """Release an active grant once and distinguish released and unknown IDs."""
        if not isinstance(reservation_id, str):
            raise ValueError("reservation_id must be a string")
        active = self._active.pop(reservation_id, None)
        if active is None:
            if reservation_id in self._released:
                return ReleaseOutcome.ALREADY_RELEASED
            return ReleaseOutcome.UNKNOWN_RESERVATION

        self._pools[active.destination].used_units -= active.units
        self._active_tasks.remove(active.task_id)
        self._released.add(reservation_id)
        return ReleaseOutcome.RELEASED

    def snapshot(self, destination: DestinationInstance) -> ResourceSnapshot:
        """Return an immutable snapshot of a configured destination."""
        pool = self._pool(destination)
        return ResourceSnapshot(
            destination=destination,
            nominal_cpu_cycles_per_s=pool.nominal_cpu_cycles_per_s,
            allocated_cpu_cycles_per_s=pool.rate(pool.used_units),
            available_cpu_cycles_per_s=pool.rate(_CAPACITY_UNITS - pool.used_units),
        )
