"""Pure timing and outcome aggregation over local execution snapshots."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, fields
from statistics import mean

from edgepilot.domain.models import TaskStatus
from edgepilot.simulation.local import DeadlineOutcome, TaskExecutionSnapshot


@dataclass(frozen=True, slots=True)
class SimulationMetrics:
    submitted_tasks: int
    completed_tasks: int
    expired_tasks: int
    on_time_completions: int
    deadline_misses: int
    completion_rate: float | None
    on_time_completion_rate: float | None
    deadline_miss_rate: float | None
    mean_completion_latency_s: float | None
    p95_completion_latency_s: float | None
    mean_queue_wait_s: float | None
    mean_execution_duration_s: float | None
    makespan_s: float | None
    throughput_tasks_per_s: float | None


def aggregate_metrics(records: Sequence[TaskExecutionSnapshot]) -> SimulationMetrics:
    """Aggregate recorded outcomes and available timestamp pairs without imputing data."""
    submitted = len(records)
    completed = expired = on_time = missed = 0
    latencies: list[float] = []
    waits: list[float] = []
    durations: list[float] = []
    terminals: list[float] = []
    for record in records:
        arrival = record.assignment.task.arrival_time_s
        queue = record.compute_queue_entry_time_s
        start = record.execution_start_time_s
        end = record.terminal_time_s
        if any(
            not math.isfinite(value) for value in (arrival, queue, start, end) if value is not None
        ):
            raise ValueError("execution timestamps must be finite")
        if end is not None:
            terminals.append(end)
        if start is not None and queue is not None:
            waits.append(start - queue)
        missed += record.deadline_outcome is DeadlineOutcome.MISSED
        expired += record.status is TaskStatus.EXPIRED
        if record.status is TaskStatus.COMPLETED:
            completed += 1
            on_time += record.deadline_outcome is DeadlineOutcome.MET
            if end is not None:
                latencies.append(end - arrival)
                if start is not None:
                    durations.append(end - start)

    makespan = (
        max(terminals) - min(record.assignment.task.arrival_time_s for record in records)
        if terminals
        else None
    )
    latencies.sort()
    # Integer arithmetic for ceil(0.95 * sample count).
    rank = (95 * len(latencies) + 99) // 100
    metrics = SimulationMetrics(
        submitted_tasks=submitted,
        completed_tasks=completed,
        expired_tasks=expired,
        on_time_completions=on_time,
        deadline_misses=missed,
        completion_rate=completed / submitted if submitted else None,
        on_time_completion_rate=on_time / submitted if submitted else None,
        deadline_miss_rate=missed / submitted if submitted else None,
        mean_completion_latency_s=mean(latencies) if latencies else None,
        p95_completion_latency_s=latencies[rank - 1] if latencies else None,
        mean_queue_wait_s=mean(waits) if waits else None,
        mean_execution_duration_s=mean(durations) if durations else None,
        makespan_s=makespan,
        throughput_tasks_per_s=completed / makespan if makespan else None,
    )
    for field in fields(metrics):
        value = getattr(metrics, field.name)
        if value is not None and not math.isfinite(value):
            raise ValueError(f"{field.name} is outside the finite numeric range")
    return metrics
