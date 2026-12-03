"""Core domain models for EdgePilot.

These models contain no simulator, scheduler, networking, or RL logic.
"""

import math
from dataclasses import dataclass
from enum import StrEnum


def _require_non_empty(value: str, field_name: str) -> None:
    if not value.strip():
        raise ValueError(f"{field_name} must not be empty")


def _require_finite(value: float, field_name: str) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be finite")


def _require_non_negative(value: float, field_name: str) -> None:
    _require_finite(value, field_name)
    if value < 0:
        raise ValueError(f"{field_name} must be non-negative")


def _require_positive(value: float, field_name: str) -> None:
    _require_finite(value, field_name)
    if value <= 0:
        raise ValueError(f"{field_name} must be positive")


class ExecutionDestination(StrEnum):
    """Available task execution destinations."""

    LOCAL = "local"
    EDGE = "edge"
    CLOUD = "cloud"


@dataclass(frozen=True, slots=True)
class DestinationInstance:
    """Identify one execution destination within a scenario."""

    kind: ExecutionDestination
    instance_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ExecutionDestination):
            raise ValueError("kind must be an ExecutionDestination")
        if not isinstance(self.instance_id, str):
            raise ValueError("instance_id must be a string")
        _require_non_empty(self.instance_id, "instance_id")


class CpuAllocationTier(StrEnum):
    """Discrete CPU allocation tiers."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @property
    def fraction(self) -> float:
        """Return the fraction of nominal destination CPU capacity."""
        return {
            CpuAllocationTier.LOW: 0.25,
            CpuAllocationTier.MEDIUM: 0.50,
            CpuAllocationTier.HIGH: 0.75,
        }[self]


class TaskStatus(StrEnum):
    """Task lifecycle states used by the execution pipeline."""

    CREATED = "created"
    PENDING_VALIDATION = "pending_validation"
    UPLOADING = "uploading"
    QUEUED = "queued"
    RUNNING = "running"
    DOWNLOADING = "downloading"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class Task:
    """Immutable description of a computational task.

    Data sizes are measured in bits, computational demand in CPU cycles,
    and timestamps in virtual seconds.
    """

    task_id: str
    device_id: str
    input_data_bits: float
    output_data_bits: float
    required_cpu_cycles: float
    priority: float
    arrival_time_s: float
    deadline_time_s: float

    def __post_init__(self) -> None:
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.device_id, "device_id")

        _require_non_negative(self.input_data_bits, "input_data_bits")
        _require_non_negative(self.output_data_bits, "output_data_bits")
        _require_positive(self.required_cpu_cycles, "required_cpu_cycles")
        _require_non_negative(self.priority, "priority")
        _require_non_negative(self.arrival_time_s, "arrival_time_s")
        _require_finite(self.deadline_time_s, "deadline_time_s")

        if self.deadline_time_s <= self.arrival_time_s:
            raise ValueError("deadline_time_s must be later than arrival_time_s")


@dataclass(frozen=True, slots=True)
class ResourceReservation:
    """A CPU capacity reservation held by a running task."""

    reservation_id: str
    task_id: str
    destination: ExecutionDestination | DestinationInstance
    allocated_cpu_cycles_per_s: float
    reserved_at_s: float

    def __post_init__(self) -> None:
        _require_non_empty(self.reservation_id, "reservation_id")
        _require_non_empty(self.task_id, "task_id")
        _require_positive(
            self.allocated_cpu_cycles_per_s,
            "allocated_cpu_cycles_per_s",
        )
        _require_non_negative(self.reserved_at_s, "reserved_at_s")
