"""Run explicit or policy-driven scenarios over the same execution pipeline."""

from dataclasses import dataclass
from typing import cast

from edgepilot.domain.models import DestinationInstance, Task
from edgepilot.evaluation.research_metrics import ResearchMetrics, research_metrics
from edgepilot.networking import LinkConfig, StaticNetwork
from edgepilot.resource_management import ResourceSnapshot
from edgepilot.simulation.execution import ExecutionAssignment, ExecutionPipeline, ExecutionSnapshot
from edgepilot.simulation.policy import Policy


@dataclass(frozen=True, slots=True)
class ResearchScenario:
    scenario_id: str
    capacities: tuple[tuple[DestinationInstance, float], ...]
    links: tuple[LinkConfig, ...]
    workload: tuple[Task, ...] | tuple[ExecutionAssignment, ...]


@dataclass(frozen=True, slots=True)
class ResearchResult:
    tasks: tuple[ExecutionSnapshot, ...]
    resources: tuple[ResourceSnapshot, ...]
    metrics: ResearchMetrics


def run_research(scenario: ResearchScenario, policy: Policy | None = None) -> ResearchResult:
    network = StaticNetwork((destination for destination, _ in scenario.capacities), scenario.links)
    capacities = dict(scenario.capacities)
    pipeline = ExecutionPipeline(capacities, network, policy=policy)
    # Submission validates the entry type for the chosen mode before publishing events.
    if policy is None:
        pipeline.submit(cast(tuple[ExecutionAssignment, ...], scenario.workload))
    else:
        pipeline.submit_tasks(cast(tuple[Task, ...], scenario.workload))
    tasks = pipeline.run()
    return ResearchResult(tasks, pipeline.resource_snapshots(), research_metrics(tasks, capacities))
