"""Attributable analytical energy for drained research executions."""

import math
from dataclasses import dataclass, fields

from edgepilot.domain.models import ExecutionDestination
from edgepilot.simulation.execution import ExecutionSnapshot
from edgepilot.simulation.research import ResearchResult


@dataclass(frozen=True, slots=True)
class PowerConfig:
    """Synthetic watts at nominal CPU allocation or during an active transfer."""

    local_compute_w: float = 3.0
    edge_compute_w: float = 18.0
    cloud_compute_w: float = 40.0
    device_transmit_w: float = 1.2
    device_receive_w: float = 0.8

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            try:
                valid = type(value) in (int, float) and math.isfinite(value) and value >= 0
            except OverflowError:
                valid = False
            if not valid:
                raise ValueError(f"{field.name} must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class EnergyBreakdown:
    device_compute_j: float
    device_upload_j: float
    device_download_j: float
    remote_compute_j: float

    @property
    def device_j(self) -> float:
        return math.fsum((self.device_compute_j, self.device_upload_j, self.device_download_j))

    @property
    def total_j(self) -> float:
        return math.fsum((self.device_j, self.remote_compute_j))


def task_energy(record: ExecutionSnapshot, power: PowerConfig) -> EnergyBreakdown:
    """Integrate only observed stages of a validated terminal snapshot."""
    kind = record.assignment.destination.kind
    nominal = {
        ExecutionDestination.LOCAL: power.local_compute_w,
        ExecutionDestination.EDGE: power.edge_compute_w,
        ExecutionDestination.CLOUD: power.cloud_compute_w,
    }[kind]

    def duration(start: float | None, end: float | None) -> float:
        return end - start if start is not None and end is not None else 0.0

    compute = (nominal * record.assignment.tier.fraction) * duration(
        record.execution_start_time_s, record.compute_completion_time_s
    )
    upload_end = record.upload_completion_time_s
    if upload_end is None:
        upload_end = record.terminal_time_s
    upload = power.device_transmit_w * duration(record.upload_start_time_s, upload_end)
    download = power.device_receive_w * duration(
        record.download_start_time_s, record.download_completion_time_s
    )
    return EnergyBreakdown(
        compute if kind is ExecutionDestination.LOCAL else 0.0,
        upload,
        download,
        compute if kind is not ExecutionDestination.LOCAL else 0.0,
    )


@dataclass(frozen=True, slots=True)
class EnergyMetrics:
    breakdown: EnergyBreakdown
    device_j: float
    total_j: float
    mean_j_per_submitted: float | None
    j_per_completed: float | None
    j_per_on_time_completed: float | None


def energy_metrics(result: ResearchResult, power: PowerConfig) -> EnergyMetrics:
    """Normalize whole-run attributable energy by the indicated task populations."""
    rows = [task_energy(record, power) for record in result.tasks]
    try:
        breakdown = EnergyBreakdown(
            device_compute_j=math.fsum(row.device_compute_j for row in rows),
            device_upload_j=math.fsum(row.device_upload_j for row in rows),
            device_download_j=math.fsum(row.device_download_j for row in rows),
            remote_compute_j=math.fsum(row.remote_compute_j for row in rows),
        )
        device, total = breakdown.device_j, breakdown.total_j
    except OverflowError as error:
        raise ValueError("modeled energy exceeds the numeric range") from error
    if not math.isfinite(total):
        raise ValueError("modeled energy must be finite")

    def per_task(count: int) -> float | None:
        return total / count if count else None

    metrics = result.metrics
    return EnergyMetrics(
        breakdown,
        device,
        total,
        per_task(metrics.submitted_tasks),
        per_task(metrics.completed_tasks),
        per_task(metrics.on_time_completions),
    )
