import json
from dataclasses import replace
from pathlib import Path

import pytest

from edgepilot.baselines.policies import Baseline
from edgepilot.domain.models import (
    CpuAllocationTier,
    DestinationInstance,
    ExecutionDestination,
    Task,
    TaskStatus,
)
from edgepilot.evaluation import experiments
from edgepilot.evaluation.research_metrics import StageStats, research_metrics
from edgepilot.evaluation.workloads import Conditions, WorkloadKind, generate_scenario
from edgepilot.interfaces.research_json import decode_research, scenario_payload
from edgepilot.interfaces.scenario_json import parse_scenario
from edgepilot.networking import LinkConfig, LinkDirection, LinkKey
from edgepilot.safety.actions import Action
from edgepilot.simulation.execution import ExecutionPipeline
from edgepilot.simulation.policy import Observation
from edgepilot.simulation.research import ResearchScenario, run_research

CONFIGS = Path(__file__).resolve().parents[2] / "configs/scenarios"
REMOTE = CONFIGS / "remote-demo.json"
LOCAL = DestinationInstance(ExecutionDestination.LOCAL, "a")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "e")
CLOUD = DestinationInstance(ExecutionDestination.CLOUD, "c")
MEDIUM = CpuAllocationTier.MEDIUM
HIGH = CpuAllocationTier.HIGH


@pytest.mark.parametrize("kind", list(WorkloadKind))
def test_workload_replay_and_round_trip(kind: WorkloadKind) -> None:
    parameters = (kind, Conditions.BALANCED, 29, 48)
    result = generate_scenario(*parameters)
    assert result == generate_scenario(*parameters)
    assert result.workload != generate_scenario(kind, Conditions.BALANCED, 30, 48).workload
    constrained = generate_scenario(kind, Conditions.CONSTRAINED, 29, 48)
    assert result.workload == constrained.workload
    assert result.links != constrained.links and result.capacities != constrained.capacities
    assert decode_research(json.dumps(scenario_payload(result))) == result


def test_comparison_generates_once_per_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    generated: list[ResearchScenario] = []

    def generate(*args: object) -> ResearchScenario:
        scenario = generate_scenario(*args)
        generated.append(scenario)
        return scenario

    monkeypatch.setattr(experiments, "generate_scenario", generate)
    pairs = experiments.compare(WorkloadKind.MIXED, Conditions.BALANCED, (11, 29), 6)
    assert len(generated) == len(pairs) == 2
    for pair, scenario in zip(pairs, generated, strict=True):
        assert pair.scenario is scenario
        assert tuple(policy for policy, _ in pair.results) == tuple(Baseline)
        for _, result in pair.results:
            assert all(
                snapshot.assignment.task is task
                for snapshot, task in zip(result.tasks, scenario.workload, strict=True)
            )
    with pytest.raises(ValueError, match="distinct"):
        experiments.compare(WorkloadKind.MIXED, Conditions.BALANCED, (11, 11), 6)


def _scenario(*tasks: Task) -> ResearchScenario:
    route = LinkConfig(LinkKey("a", EDGE), LinkDirection(1000, 0.25), LinkDirection(1000, 0))
    return ResearchScenario(
        "decisions", ((LOCAL, 100), (EDGE, 100), (CLOUD, 1000)), (route,), tasks
    )


def test_heuristic_uses_running_cpu_at_arrival_and_ignores_future_arrivals() -> None:
    first = Task("first", "a", 0, 0, 750, 0, 0, 20)
    second = Task("second", "a", 0, 0, 75, 0, 0.25, 20)
    idle = run_research(_scenario(second), Baseline.EARLIEST_DELIVERY)
    assert idle.tasks[0].assignment.destination == LOCAL
    busy = run_research(_scenario(first, second), Baseline.EARLIEST_DELIVERY)
    assert [(t.assignment.destination, t.assignment.tier) for t in busy.tasks] == [
        (LOCAL, HIGH),
        (EDGE, HIGH),
    ]
    assert [t.terminal_time_s for t in busy.tasks] == [10, 1.5]


def test_earlier_same_time_arrival_changes_projection_before_dispatch() -> None:
    first = Task("first", "a", 0, 0, 750, 0, 0, 20)
    second = Task("second", "a", 0, 0, 75, 0, 0, 20)
    result = run_research(_scenario(first, second), Baseline.EARLIEST_DELIVERY)
    assert result.tasks[1].assignment.destination == EDGE


def test_policy_is_called_only_on_arrival_and_contention_is_admitted() -> None:
    observations: list[Observation] = []

    class FixedPolicy:
        def select(self, observation: Observation) -> Action:
            observations.append(observation)
            return Action(LOCAL, HIGH)

    tasks = tuple(Task(str(i), "a", 0, 0, 75, 0, i / 4, 10) for i in range(2))
    pipeline = ExecutionPipeline({LOCAL: 100}, policy=FixedPolicy())
    pipeline.submit_tasks(tasks)
    assert observations == []
    result = pipeline.run()
    assert [observation.now_s for observation in observations] == [0, 0.25]
    assert [t.execution_start_time_s for t in result] == [0, 1]
    assert all(t.status is TaskStatus.COMPLETED for t in result)


def test_ties_follow_destination_then_tier_order() -> None:
    from edgepilot.simulation.feasibility import FeasibilityEstimate, FeasibilityOutcome
    from edgepilot.simulation.policy import Candidate

    task = Task("t", "a", 0, 0, 1, 0, 0, 1)
    estimate = FeasibilityEstimate(FeasibilityOutcome.ON_TIME, 1)
    actions = (Action(EDGE, MEDIUM), Action(EDGE, HIGH), Action(LOCAL, MEDIUM))
    obs = Observation(task, 0, (EDGE, LOCAL), tuple(Candidate(a, estimate) for a in actions))
    assert Baseline.EARLIEST_DELIVERY.select(obs) == actions[0]


def test_fixed_destination_rejection_is_explicit_and_excluded_from_deadline_rate() -> None:
    task = Task("t", "a", 0, 0, 1, 0, 0, 1)
    scenario = _scenario(task)
    result = run_research(scenario, Baseline.CLOUD_ONLY)
    snapshot = result.tasks[0]
    assert snapshot.status is TaskStatus.REJECTED
    assert snapshot.assignment.destination == CLOUD and snapshot.assignment.tier is MEDIUM
    assert snapshot.failure_reason == "no configured route"
    assert result.metrics.rejected_tasks == 1
    assert result.metrics.completion_rate == 0
    assert result.metrics.deadline_miss_rate is None
    assert result.metrics.makespan_s == 0 and result.metrics.throughput_tasks_per_s is None
    assert all(
        d.cpu_utilization is None and d.admitted_tasks == 0 for d in result.metrics.destinations
    )
    assert sum(result.metrics.cpu_tiers.values()) == 0


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        (None, "policy proposed no action"),
        (Action(LOCAL, "high"), "invalid policy action or CPU tier"),
        (
            Action(DestinationInstance(ExecutionDestination.LOCAL, "b"), HIGH),
            "destination is not the origin",
        ),
    ],
)
def test_invalid_policy_action_is_rejected(action: Action | None, reason: str) -> None:
    class InvalidPolicy:
        def select(self, observation: Observation) -> Action | None:
            return action

    task = Task("t", "a", 0, 0, 1, 0, 0, 1)
    scenario = _scenario(task)
    scenario = replace(
        scenario,
        capacities=(
            *scenario.capacities,
            (DestinationInstance(ExecutionDestination.LOCAL, "b"), 100),
        ),
    )
    result = run_research(scenario, InvalidPolicy())
    assert result.tasks[0].status is TaskStatus.REJECTED
    assert result.tasks[0].failure_reason == reason


def test_analytical_metrics_and_actual_remote_reservation_intervals() -> None:
    scenario = decode_research(REMOTE.read_text())
    result = run_research(scenario)
    metrics = result.metrics
    assert [record.terminal_time_s for record in result.tasks] == [2, 4, 6.5]
    assert metrics.mean_end_to_end_latency_s == pytest.approx(12.5 / 3)
    assert metrics.p95_end_to_end_latency_s == 6.5
    assert metrics.completion_rate == 1 and metrics.deadline_miss_rate == pytest.approx(1 / 3)
    assert metrics.upload == StageStats(2, 2.5)
    assert metrics.download == StageStats(2, 2)
    assert metrics.compute == StageStats(3, 3.5 / 3)
    assert metrics.queue_wait == StageStats(3, 0)
    assert metrics.makespan_s == 6.5 and metrics.throughput_tasks_per_s == pytest.approx(3 / 6.5)
    assert [d.cpu_utilization for d in metrics.destinations] == pytest.approx(
        [1 / 6.5, 0.5 / 6.5, 0.25 / 6.5]
    )
    assert [d.admitted_tasks for d in metrics.destinations] == [1, 1, 1]
    assert metrics.cpu_tiers == {CpuAllocationTier.LOW: 0, MEDIUM: 3, HIGH: 0}


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"terminal_time_s": None}, "missing terminal"),
        ({"compute_completion_time_s": 1}, "unordered"),
        ({"upload_start_time_s": float("inf")}, "finite"),
        ({"download_completion_time_s": None}, "download"),
        ({"allocated_cpu_cycles_per_s": 0}, "invalid or duplicate CPU"),
    ],
)
def test_metrics_reject_inconsistent_completed_snapshots(changes: dict, match: str) -> None:
    scenario = decode_research(REMOTE.read_text())
    _, edge, _ = run_research(scenario).tasks
    with pytest.raises(ValueError, match=match):
        research_metrics([replace(edge, **changes)], dict(scenario.capacities))


def test_metrics_detect_concurrent_overcommit() -> None:
    task = Task("t", "a", 0, 0, 75, 0, 0, 10)
    scenario = _scenario(task)
    snapshot = run_research(scenario, Baseline.EARLIEST_DELIVERY).tasks[0]
    duplicate = replace(
        snapshot,
        reservation_id="other",
        assignment=replace(
            snapshot.assignment,
            task=replace(task, task_id="other"),
        ),
    )
    with pytest.raises(ValueError, match="reservation capacity exceeded"):
        research_metrics([snapshot, duplicate], dict(scenario.capacities))


def test_expired_upload_population_and_idle_utilization() -> None:
    task = Task("t", "a", 1000, 0, 1, 0, 0, 0.5)
    result = run_research(_scenario(task), Baseline.EDGE_ONLY)
    assert result.metrics.expired_tasks == 1 and result.metrics.deadline_miss_rate == 1
    assert result.metrics.makespan_s == 0.5 and result.metrics.throughput_tasks_per_s == 0
    assert result.metrics.upload == result.metrics.compute == StageStats(0, None)
    assert result.metrics.mean_end_to_end_latency_s is None
    assert all(d.cpu_utilization == 0 for d in result.metrics.destinations)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("9007199254740993", "without losing timestamp precision"),
        ("9007199254740992.5", "without losing timestamp precision"),
        ("9.007199254740993e15", "without losing timestamp precision"),
        ("1e-800", "underflows"),
        ("1e800", "finite"),
        ("false", "finite"),
    ],
)
def test_v2_checks_source_timestamp_before_normalization(raw: str, message: str) -> None:
    source = REMOTE.read_text().replace('"deadline_time_s": 8', f'"deadline_time_s": {raw}', 1)
    with pytest.raises(ValueError, match=message):
        decode_research(source)


def test_legacy_parser_rejects_bytes_and_lossy_integer_timestamp() -> None:
    source = (CONFIGS / "local-demo.json").read_text()
    with pytest.raises(ValueError, match="source must be a string"):
        parse_scenario(source.encode())
    huge_timestamp = json.loads(source)
    huge_timestamp["tasks"][0]["deadline_time_s"] = 9007199254740993
    with pytest.raises(ValueError, match="exactly representable"):
        parse_scenario(json.dumps(huge_timestamp))


def test_v2_scenario_replays_large_exact_integer_timestamps() -> None:
    task = Task("t", "a", 0, 0, 10000, 0, float(2**60), float(2**60 + 1024))
    scenario = _scenario(task)
    payload = scenario_payload(scenario)
    assert decode_research(json.dumps(payload)) == scenario


def test_heuristic_can_use_low_tier_when_high_tier_would_wait() -> None:
    first = Task("first", "a", 0, 0, 750, 0, 0, 20)
    second = Task("second", "a", 0, 0, 25, 0, 0.25, 20)
    scenario = ResearchScenario("tiers", ((LOCAL, 100),), (), (first, second))
    result = run_research(scenario, Baseline.EARLIEST_DELIVERY)
    a, b = result.tasks
    assert a.assignment.tier is HIGH and b.assignment.tier is CpuAllocationTier.LOW
    assert b.execution_start_time_s == 0.25 and b.terminal_time_s == 1.25
    assert result.metrics.destinations[0].cpu_utilization == pytest.approx(0.775)


def test_empty_research_populations_are_undefined() -> None:
    metrics = research_metrics((), {LOCAL: 100})
    assert metrics.submitted_tasks == 0
    assert metrics.completion_rate is metrics.deadline_miss_rate is None
    assert metrics.mean_end_to_end_latency_s is metrics.p95_end_to_end_latency_s is None
    assert metrics.makespan_s is metrics.throughput_tasks_per_s is None
    assert metrics.destinations[0].cpu_utilization is None


def test_legacy_result_scenario_replays_large_exact_integer_timestamps() -> None:
    from edgepilot.interfaces.result_json import serialize_result
    from edgepilot.simulation.scenario import run_scenario

    payload = json.loads((CONFIGS / "local-demo.json").read_text())
    task = payload["tasks"][0]
    task.update(arrival_time_s=2**60, deadline_time_s=2**60 + 8192, required_cpu_cycles=100000)
    payload["tasks"] = [task]
    scenario = parse_scenario(json.dumps(payload))
    effective = json.loads(serialize_result(run_scenario(scenario)))["scenario"]
    assert parse_scenario(json.dumps(effective)) == scenario
