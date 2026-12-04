"""Scenario inputs and one-shot orchestration for local simulations."""

from dataclasses import dataclass

from edgepilot.domain.models import DestinationInstance
from edgepilot.evaluation.metrics import SimulationMetrics, aggregate_metrics
from edgepilot.resource_management import ResourceSnapshot
from edgepilot.simulation.local import (
    LocalAssignment,
    LocalExecutionPipeline,
    TaskExecutionSnapshot,
)


@dataclass(frozen=True, slots=True)
class LocalScenario:
    """Validated input, with capacities and assignments in deterministic order."""

    scenario_id: str
    schema_version: int
    capacities: tuple[tuple[DestinationInstance, float], ...]
    assignments: tuple[LocalAssignment, ...]


@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Immutable input provenance, terminal snapshots, and derived metrics."""

    scenario: LocalScenario
    tasks: tuple[TaskExecutionSnapshot, ...]
    resources: tuple[ResourceSnapshot, ...]
    metrics: SimulationMetrics


def run_scenario(scenario: LocalScenario) -> SimulationResult:
    """Execute a validated scenario using fresh pipeline state."""
    pipeline = LocalExecutionPipeline(dict(scenario.capacities))
    pipeline.submit(scenario.assignments)
    tasks = pipeline.run()
    return SimulationResult(
        scenario, tasks, pipeline.resource_snapshots(), aggregate_metrics(tasks)
    )
