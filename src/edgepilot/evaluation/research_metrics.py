"""Strict terminal metrics and reservation accounting for research runs."""

import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import mean

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    TaskStatus,
)
from edgepilot.resource_management import CpuResourceManager
from edgepilot.simulation.execution import DeadlineOutcome, ExecutionSnapshot


@dataclass(frozen=True, slots=True)
class StageStats:
    count: int
    mean_s: float | None


@dataclass(frozen=True, slots=True)
class DestinationStats:
    destination: DestinationInstance
    admitted_tasks: int
    cpu_utilization: float | None


@dataclass(frozen=True, slots=True)
class ResearchMetrics:
    submitted_tasks: int
    completed_tasks: int
    rejected_tasks: int
    expired_tasks: int
    on_time_completions: int
    deadline_misses: int
    deadline_applicable_tasks: int
    completion_rate: float | None
    deadline_miss_rate: float | None
    mean_end_to_end_latency_s: float | None
    p95_end_to_end_latency_s: float | None
    upload: StageStats
    download: StageStats
    compute: StageStats
    queue_wait: StageStats
    makespan_s: float | None
    throughput_tasks_per_s: float | None
    destinations: tuple[DestinationStats, ...]
    cpu_tiers: dict[CpuAllocationTier, int]


def _valid_time(value: float | None) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def _validate(record: ExecutionSnapshot) -> float:
    task = record.assignment.task
    arrival, end = task.arrival_time_s, record.terminal_time_s
    timestamps = (
        arrival,
        record.upload_start_time_s,
        record.upload_completion_time_s,
        record.compute_queue_entry_time_s,
        record.execution_start_time_s,
        record.compute_completion_time_s,
        record.download_start_time_s,
        record.download_completion_time_s,
        end,
    )
    present = [value for value in timestamps if value is not None]
    if not all(_valid_time(value) for value in (*present, task.deadline_time_s)):
        raise ValueError("execution timestamps must be finite and non-negative")
    if end is None or present != sorted(present):
        raise ValueError("missing terminal timestamp or unordered execution timestamps")

    upload_start, uploaded, queue, start, computed, download_start, downloaded = timestamps[1:-1]
    remote = record.assignment.destination.kind is not ExecutionDestination.LOCAL
    if record.status is TaskStatus.REJECTED:
        if end != arrival or any(value is not None for value in timestamps[1:-1]):
            raise ValueError("invalid admission rejection")
        expected = DeadlineOutcome.NOT_APPLICABLE
    elif record.status in (TaskStatus.COMPLETED, TaskStatus.EXPIRED):
        if remote:
            if upload_start != arrival or (queue is not None and queue != uploaded):
                raise ValueError("invalid remote admission timestamps")
            if queue is None and uploaded not in (None, task.deadline_time_s):
                raise ValueError("upload completed without entering the queue")
        elif queue != arrival or any(
            value is not None for value in (upload_start, uploaded, download_start, downloaded)
        ):
            raise ValueError("invalid local admission timestamps")

        if remote and upload_start != arrival:
            raise ValueError("remote upload must start at arrival")
        if record.status is TaskStatus.COMPLETED:
            expected = (
                DeadlineOutcome.MET if end <= task.deadline_time_s else DeadlineOutcome.MISSED
            )
            if queue is None or start is None or computed is None:
                raise ValueError("completed task is missing compute timestamps")
            if start >= computed or start >= task.deadline_time_s:
                raise ValueError("invalid reservation interval")
            if remote and (download_start != computed or downloaded != end):
                raise ValueError("completed remote task is missing valid download timestamps")
            if not remote and computed != end:
                raise ValueError("local completion must coincide with delivery")
        else:
            expected = DeadlineOutcome.MISSED
            if (
                end != task.deadline_time_s
                or (queue is not None and queue >= end)
                or any(value is not None for value in (start, computed, download_start, downloaded))
            ):
                raise ValueError("invalid expiry")
    else:
        raise ValueError("metrics require completed, expired or rejected execution")

    if record.deadline_outcome is not expected:
        raise ValueError("inconsistent deadline outcome")
    return end


def research_metrics(
    records: Sequence[ExecutionSnapshot], capacities: Mapping[DestinationInstance, float]
) -> ResearchMetrics:
    """Summarize drained runs. Undefined rates and empty means are None."""
    CpuResourceManager(capacities)
    counts: Counter[TaskStatus] = Counter()
    outcomes: Counter[DeadlineOutcome] = Counter()
    destinations: Counter[DestinationInstance] = Counter()
    tiers: Counter[CpuAllocationTier] = Counter()
    changes: dict[DestinationInstance, Counter[float]] = defaultdict(Counter)
    stages: dict[str, list[float]] = defaultdict(list)
    latencies = []
    arrivals = []
    terminals = []
    task_ids: set[str] = set()
    grants: set[str] = set()
    for record in records:
        terminal = _validate(record)
        assignment = record.assignment
        task = assignment.task
        if task.task_id in task_ids:
            raise ValueError("duplicate task snapshot")
        task_ids.add(task.task_id)
        arrivals.append(task.arrival_time_s)
        terminals.append(terminal)
        counts[record.status] += 1
        outcomes[record.deadline_outcome] += 1
        destination, tier = assignment.destination, assignment.tier
        if record.status is not TaskStatus.REJECTED:
            if (
                destination not in capacities
                or not record.assignment_selected
                or not isinstance(tier, CpuAllocationTier)
            ):
                raise ValueError("admitted task must have a configured assignment")
            destinations[destination] += 1
            tiers[tier] += 1
        if record.status is TaskStatus.COMPLETED:
            latencies.append(terminal - task.arrival_time_s)
        for name, begin, end in (
            ("upload", record.upload_start_time_s, record.upload_completion_time_s),
            ("download", record.download_start_time_s, record.download_completion_time_s),
            ("compute", record.execution_start_time_s, record.compute_completion_time_s),
            ("queue_wait", record.compute_queue_entry_time_s, record.execution_start_time_s),
        ):
            if begin is not None and end is not None:
                stages[name].append(end - begin)

        reservation = record.reservation_id
        start = record.execution_start_time_s
        if start is not None:
            completion = record.compute_completion_time_s
            assert completion is not None
            expected_rate = capacities[destination] * tier.fraction
            if (
                not isinstance(reservation, str)
                or not reservation
                or reservation in grants
                or not math.isfinite(expected_rate)
                or expected_rate <= 0
                or isinstance(record.allocated_cpu_cycles_per_s, bool)
                or record.allocated_cpu_cycles_per_s != expected_rate
            ):
                raise ValueError("invalid or duplicate CPU reservation")
            grants.add(reservation)
            units = int(tier.fraction * 4)
            changes[destination][start] += units
            changes[destination][completion] -= units
        elif reservation is not None or record.allocated_cpu_cycles_per_s is not None:
            raise ValueError("reservation is missing execution timestamps")

    span = max(terminals) - min(arrivals) if terminals else None
    destination_stats = tuple(
        DestinationStats(
            destination, destinations[destination], _utilization(changes[destination], span)
        )
        for destination in capacities
    )
    completed = counts[TaskStatus.COMPLETED]
    missed = outcomes[DeadlineOutcome.MISSED]
    met = outcomes[DeadlineOutcome.MET]
    applicable = missed + met
    latencies.sort()
    rank = (95 * len(latencies) + 99) // 100
    throughput = completed / span if span else None
    if throughput is not None and not math.isfinite(throughput):
        raise ValueError("throughput must be finite")

    def stage(name: str) -> StageStats:
        values = stages[name]
        return StageStats(len(values), mean(values) if values else None)

    return ResearchMetrics(
        submitted_tasks=len(records),
        completed_tasks=completed,
        rejected_tasks=counts[TaskStatus.REJECTED],
        expired_tasks=counts[TaskStatus.EXPIRED],
        on_time_completions=met,
        deadline_misses=missed,
        deadline_applicable_tasks=applicable,
        completion_rate=completed / len(records) if records else None,
        deadline_miss_rate=missed / applicable if applicable else None,
        mean_end_to_end_latency_s=mean(latencies) if latencies else None,
        p95_end_to_end_latency_s=latencies[rank - 1] if rank else None,
        upload=stage("upload"),
        download=stage("download"),
        compute=stage("compute"),
        queue_wait=stage("queue_wait"),
        makespan_s=span,
        throughput_tasks_per_s=throughput,
        destinations=destination_stats,
        cpu_tiers={tier: tiers[tier] for tier in CpuAllocationTier},
    )


def _utilization(changes: Mapping[float, int], span: float | None) -> float | None:
    if not span:
        return None
    occupied = 0
    previous = 0.0
    contributions = []
    for time, change in sorted(changes.items()):
        contributions.append(((time - previous) / span) * (occupied / 4) if occupied else 0)
        occupied += change
        if not 0 <= occupied <= 4:
            raise ValueError("reservation capacity exceeded")
        previous = time
    return math.fsum(contributions)
