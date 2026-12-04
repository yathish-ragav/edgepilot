import json
from dataclasses import replace
from pathlib import Path

import pytest

from edgepilot.domain.models import TaskStatus
from edgepilot.evaluation.metrics import SimulationMetrics
from edgepilot.interfaces.result_json import serialize_result, write_result
from edgepilot.interfaces.scenario_json import load_scenario
from edgepilot.simulation.local import DeadlineOutcome
from edgepilot.simulation.scenario import run_scenario

DEMO = Path(__file__).resolve().parents[2] / "configs/scenarios/local-demo.json"


def test_demo_tasks_resources_and_metrics() -> None:
    scenario = load_scenario(DEMO)
    result = run_scenario(scenario)
    expected = [
        ("a-running", 0, 4, 50, "reservation-1", TaskStatus.COMPLETED, DeadlineOutcome.MET),
        ("a-expiring-head", None, 2, None, None, TaskStatus.EXPIRED, DeadlineOutcome.MISSED),
        ("a-waiting-tail", 2, 4, 25, "reservation-3", TaskStatus.COMPLETED, DeadlineOutcome.MISSED),
        ("b-concurrent", 0, 2, 75, "reservation-2", TaskStatus.COMPLETED, DeadlineOutcome.MET),
    ]
    assert [
        (
            record.assignment.task.task_id,
            record.execution_start_time_s,
            record.terminal_time_s,
            record.allocated_cpu_cycles_per_s,
            record.reservation_id,
            record.status,
            record.deadline_outcome,
        )
        for record in result.tasks
    ] == expected
    assert all(record.compute_queue_entry_time_s == 0 for record in result.tasks)
    assert [
        (
            pool.destination.instance_id,
            pool.nominal_cpu_cycles_per_s,
            pool.available_cpu_cycles_per_s,
            pool.allocated_cpu_cycles_per_s,
        )
        for pool in result.resources
    ] == [("a", 100, 100, 0), ("b", 100, 100, 0)]
    assert result.metrics == SimulationMetrics(
        4, 3, 1, 2, 2, 3 / 4, 1 / 2, 1 / 2, 10 / 3, 4, 2 / 3, 8 / 3, 4, 3 / 4
    )
    replay = run_scenario(scenario)
    assert replay == result
    assert serialize_result(replay) == serialize_result(result)


@pytest.mark.parametrize("keep_devices", [True, False])
def test_empty_run(keep_devices: bool) -> None:
    original = load_scenario(DEMO)
    scenario = replace(
        original, assignments=(), capacities=original.capacities if keep_devices else ()
    )
    result = run_scenario(scenario)
    payload = json.loads(serialize_result(result))
    assert payload["tasks"] == payload["scenario"]["tasks"] == []
    assert len(payload["resources"]) == (2 if keep_devices else 0)
    assert payload["metrics"]["submitted_tasks"] == 0
    assert payload["metrics"]["completion_rate"] is None
    assert payload["metrics"]["makespan_s"] is None


def test_export_rejects_nonfinite_before_touching_existing_result(tmp_path: Path) -> None:
    result = run_scenario(load_scenario(DEMO))
    invalid = replace(result, metrics=replace(result.metrics, makespan_s=float("inf")))
    output = tmp_path / "result.json"
    output.write_text("previous", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON compliant"):
        write_result(output, invalid)
    assert output.read_text(encoding="utf-8") == "previous"


def test_failed_replace_preserves_old_result_and_removes_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run_scenario(load_scenario(DEMO))
    output = tmp_path / "result.json"
    output.write_text("previous", encoding="utf-8")

    def fail_replace(source: Path, target: Path) -> None:
        assert source.parent == target.parent
        assert json.loads(source.read_text(encoding="utf-8"))["schema_version"] == 1
        raise OSError("replace failed")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        write_result(output, result)
    assert output.read_text(encoding="utf-8") == "previous"
    assert list(tmp_path.iterdir()) == [output]
