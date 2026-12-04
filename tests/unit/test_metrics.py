from dataclasses import replace

import pytest

from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
    TaskStatus,
)
from edgepilot.evaluation.metrics import SimulationMetrics, aggregate_metrics
from edgepilot.simulation.local import DeadlineOutcome, LocalAssignment, TaskExecutionSnapshot


def snapshot(
    status: TaskStatus,
    outcome: DeadlineOutcome,
    *,
    arrival: float = 0,
    start: float | None,
    end: float | None,
) -> TaskExecutionSnapshot:
    task = Task("task", "a", 0, 0, 10, 0, arrival, arrival + 10)
    destination = DestinationInstance(ExecutionDestination.LOCAL, "a")
    return TaskExecutionSnapshot(
        assignment=LocalAssignment(task, destination, CpuAllocationTier.LOW),
        status=status,
        deadline_outcome=outcome,
        compute_queue_entry_time_s=arrival,
        execution_start_time_s=start,
        terminal_time_s=end,
    )


def test_metrics_populations_and_denominators() -> None:
    records = [
        snapshot(TaskStatus.COMPLETED, DeadlineOutcome.MET, arrival=2, start=3, end=6),
        snapshot(TaskStatus.COMPLETED, DeadlineOutcome.MISSED, start=2, end=12),
        snapshot(TaskStatus.EXPIRED, DeadlineOutcome.MISSED, start=None, end=10),
    ]
    assert aggregate_metrics(records) == SimulationMetrics(
        submitted_tasks=3,
        completed_tasks=2,
        expired_tasks=1,
        on_time_completions=1,
        deadline_misses=2,
        completion_rate=2 / 3,
        on_time_completion_rate=1 / 3,
        deadline_miss_rate=2 / 3,
        mean_completion_latency_s=8,
        p95_completion_latency_s=12,
        mean_queue_wait_s=1.5,
        mean_execution_duration_s=6.5,
        makespan_s=12,
        throughput_tasks_per_s=2 / 12,
    )


def test_nearest_rank_selects_rank_19_of_20() -> None:
    records = [
        snapshot(TaskStatus.COMPLETED, DeadlineOutcome.MET, start=0, end=end)
        for end in reversed(range(1, 21))
    ]
    assert aggregate_metrics(records).p95_completion_latency_s == 19


def test_empty_metrics() -> None:
    assert aggregate_metrics(()) == SimulationMetrics(0, 0, 0, 0, 0, *(None,) * 9)


def test_single_sample_and_zero_makespan() -> None:
    record = snapshot(TaskStatus.COMPLETED, DeadlineOutcome.MET, start=0, end=0)
    result = aggregate_metrics([record])
    assert (
        result.makespan_s
        == result.mean_completion_latency_s
        == result.p95_completion_latency_s
        == 0
    )
    assert result.throughput_tasks_per_s is None
    assert result.completion_rate == result.on_time_completion_rate == 1


def test_unavailable_timestamps_and_pending_outcome() -> None:
    record = snapshot(TaskStatus.COMPLETED, DeadlineOutcome.PENDING, start=2, end=None)
    metrics = aggregate_metrics([replace(record, compute_queue_entry_time_s=None)])
    assert metrics.completed_tasks == 1
    assert metrics.on_time_completions == metrics.deadline_misses == 0
    assert metrics.mean_queue_wait_s is None
    assert metrics.mean_execution_duration_s is None
    assert metrics.mean_completion_latency_s is None
    assert metrics.makespan_s is None


def test_expiration_can_determine_makespan() -> None:
    record = snapshot(TaskStatus.EXPIRED, DeadlineOutcome.MISSED, start=None, end=10)
    metrics = aggregate_metrics([record])
    assert metrics.makespan_s == 10
    assert metrics.throughput_tasks_per_s == 0
    assert metrics.mean_completion_latency_s is metrics.mean_execution_duration_s is None


@pytest.mark.parametrize(("end", "message"), [(float("nan"), "timestamps"), (5e-324, "throughput")])
def test_reject_non_finite_metrics(end: float, message: str) -> None:
    record = snapshot(TaskStatus.COMPLETED, DeadlineOutcome.MET, start=0, end=end)
    with pytest.raises(ValueError, match=message):
        aggregate_metrics([record])
