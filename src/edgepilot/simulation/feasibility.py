"""Read-only deadline projections for explicitly assigned remote tasks."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from heapq import heappop, heappush

from edgepilot.domain.models import CpuAllocationTier


class FeasibilityOutcome(StrEnum):
    ON_TIME = "on_time"
    LATE = "late"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class FeasibilityEstimate:
    outcome: FeasibilityOutcome
    delivery_time_s: float | None = None


@dataclass(frozen=True, slots=True)
class ProjectedCompute:
    """One waiting or uploading task in projected FIFO order."""

    ready_time_s: float
    deadline_time_s: float
    cpu_cycles: float
    tier: CpuAllocationTier


def stage_end(start_s: float, duration_s: float, stage: str, task_id: str) -> float:
    """Validate a stage boundary, allowing zero only for transfers."""
    end_s = start_s + duration_s
    if (
        not math.isfinite(end_s)
        or duration_s < 0
        or (duration_s == 0 and stage == "compute")
        or (duration_s > 0 and end_s <= start_s)
    ):
        raise ValueError(f"invalid or unrepresentable {stage} timing for {task_id!r}")
    return end_s


def estimate_delivery(
    *,
    now_s: float,
    nominal_cpu_cycles_per_s: float,
    running: Sequence[tuple[float, CpuAllocationTier]],
    predecessors: Sequence[ProjectedCompute],
    target: ProjectedCompute,
    download_duration_s: float,
) -> FeasibilityEstimate:
    """Project known work ahead of the target under strict FIFO.

    Running entries are (completion time, tier). Predecessors are in FIFO
    order, including known uploads that will enqueue first. A target that
    would expire before starting is late with no delivery timestamp.
    """
    releases: list[tuple[float, float]] = []
    available = 1.0
    for completion, tier in running:
        heappush(releases, (completion, tier.fraction))
        available -= tier.fraction

    clock = now_s
    try:
        for job in (*predecessors, target):
            clock = max(clock, job.ready_time_s)
            if clock >= job.deadline_time_s:
                if job is target:
                    return FeasibilityEstimate(FeasibilityOutcome.LATE)
                continue
            demand = job.tier.fraction
            while releases and (releases[0][0] <= clock or available < demand):
                if releases[0][0] >= job.deadline_time_s and releases[0][0] > clock:
                    clock = job.deadline_time_s
                    break
                completion, released = heappop(releases)
                clock = max(clock, completion)
                available += released

            if clock >= job.deadline_time_s:
                if job is target:
                    return FeasibilityEstimate(FeasibilityOutcome.LATE)
                continue
            if available < demand:
                return FeasibilityEstimate(FeasibilityOutcome.UNAVAILABLE)

            duration = job.cpu_cycles / (nominal_cpu_cycles_per_s * demand)
            completion = stage_end(clock, duration, "compute", "projection")
            if job is target:
                delivery = stage_end(completion, download_duration_s, "download", "projection")
                outcome = (
                    FeasibilityOutcome.ON_TIME
                    if delivery <= job.deadline_time_s
                    else FeasibilityOutcome.LATE
                )
                return FeasibilityEstimate(outcome, delivery)
            available -= demand
            heappush(releases, (completion, demand))
    except (ValueError, OverflowError, ZeroDivisionError):
        return FeasibilityEstimate(FeasibilityOutcome.UNAVAILABLE)
    raise AssertionError("projection must include its target")
