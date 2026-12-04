"""Backward-compatible local execution over the shared pipeline core."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields

from edgepilot.domain.models import DestinationInstance, ExecutionDestination, Task, TaskStatus
from edgepilot.simulation.execution import (
    _TERMINAL,
    ExecutionAssignment,
    ExecutionSnapshot,
    _Completion,
    _ExecutionCore,
)
from edgepilot.simulation.execution import (
    DeadlineOutcome as DeadlineOutcome,
)
from edgepilot.simulation.execution import (
    PipelineInvariantError as PipelineInvariantError,
)
from edgepilot.simulation.execution import (
    _Arrival as _Arrival,
)
from edgepilot.simulation.execution import (
    _Deadline as _Deadline,
)


@dataclass(frozen=True, slots=True)
class LocalAssignment(ExecutionAssignment):
    """A task and its explicitly selected local instance and CPU tier."""


@dataclass(frozen=True, slots=True)
class TaskExecutionSnapshot:
    """Raw local execution state, with timestamps in virtual seconds."""

    assignment: LocalAssignment
    status: TaskStatus = TaskStatus.CREATED
    deadline_outcome: DeadlineOutcome = DeadlineOutcome.PENDING
    compute_queue_entry_time_s: float | None = None
    execution_start_time_s: float | None = None
    terminal_time_s: float | None = None
    reservation_id: str | None = None
    allocated_cpu_cycles_per_s: float | None = None
    failure_reason: str | None = None


_LOCAL_FIELDS = tuple(field.name for field in fields(TaskExecutionSnapshot))


class LocalExecutionPipeline(_ExecutionCore):
    """Run explicitly assigned local tasks and expose the original snapshot shape."""

    def __init__(self, capacities: Mapping[DestinationInstance, float]) -> None:
        capacities = dict(capacities)
        for destination in capacities:
            if (
                not isinstance(destination, DestinationInstance)
                or destination.kind is not ExecutionDestination.LOCAL
            ):
                raise ValueError("capacities must use local DestinationInstance keys")
        super().__init__(capacities)

    def submit(self, workload: Iterable[LocalAssignment]) -> None:
        """Validate and submit one batch of explicitly assigned local tasks."""
        self._submit(workload)

    def _validate_assignment(self, assignment: ExecutionAssignment) -> None:
        if not isinstance(assignment, LocalAssignment) or not isinstance(assignment.task, Task):
            raise ValueError("workload entries must be LocalAssignment objects containing a Task")
        if (
            not isinstance(assignment.destination, DestinationInstance)
            or assignment.destination.kind is not ExecutionDestination.LOCAL
        ):
            raise ValueError("assignment must target a local DestinationInstance")
        super()._validate_assignment(assignment)

    def _is_retired_compute(self, record: ExecutionSnapshot, payload: _Completion) -> bool:
        # Local callers historically treat all completions for a terminal task as stale.
        return record.status in _TERMINAL or super()._is_retired_compute(record, payload)

    def snapshots(self) -> tuple[TaskExecutionSnapshot, ...]:
        """Return immutable local snapshots in submission order."""
        return tuple(
            TaskExecutionSnapshot(**{name: getattr(record, name) for name in _LOCAL_FIELDS})
            for record in self._execution_snapshots()
        )

    def run(self) -> tuple[TaskExecutionSnapshot, ...]:
        """Drain a submitted workload once and return its terminal snapshots."""
        self._run()
        return self.snapshots()
