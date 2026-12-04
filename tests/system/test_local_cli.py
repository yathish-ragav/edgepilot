import json
import subprocess
import sys
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "configs/scenarios/local-demo.json"
COMMAND = Path(sys.executable).with_name("edgepilot")


def cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([COMMAND, *args], check=False, capture_output=True, text=True, timeout=15)


def test_installed_help_and_usage() -> None:
    assert "execute a local JSON scenario" in cli("--help").stdout
    assert "--output" in cli("run", "--help").stdout
    invalid = cli("run")
    assert invalid.returncode == 2
    assert "--scenario" in invalid.stderr
    assert invalid.stdout == ""


def test_installed_demo_and_json_replay(tmp_path: Path) -> None:
    output = tmp_path / "demo.json"
    command = ("run", "--scenario", DEMO, "--output", output)
    observed = cli(*command)
    assert observed.returncode == 0, observed.stderr
    assert observed.stderr == ""
    assert "4 submitted, 3 completed, 1 expired" in observed.stdout
    assert "2 on-time completions, 2 misses" in observed.stdout
    assert "mean 3.33333, P95 4" in observed.stdout
    assert "Mean queue wait (s): 0.666667" in observed.stdout
    data = output.read_bytes()
    repeat = cli(*command)
    assert repeat.returncode == 0
    assert observed.stdout == repeat.stdout
    assert data == output.read_bytes()

    result = json.loads(data)
    assert set(result) == {"schema_version", "scenario", "tasks", "metrics", "resources"}
    assert result["schema_version"] == 1
    assert result["scenario"] == json.loads(DEMO.read_text(encoding="utf-8"))
    expired = result["tasks"][1]
    assert expired == {
        "assignment": {
            "task": {
                "task_id": "a-expiring-head",
                "device_id": "a",
                "input_data_bits": 0,
                "output_data_bits": 0,
                "required_cpu_cycles": 75,
                "priority": 0,
                "arrival_time_s": 0,
                "deadline_time_s": 2,
            },
            "destination": {"kind": "local", "instance_id": "a"},
            "tier": "high",
        },
        "status": "expired",
        "deadline_outcome": "missed",
        "compute_queue_entry_time_s": 0,
        "execution_start_time_s": None,
        "terminal_time_s": 2,
        "reservation_id": None,
        "allocated_cpu_cycles_per_s": None,
        "failure_reason": None,
    }
    assert result["metrics"]["throughput_tasks_per_s"] == 0.75
    assert result["resources"][0]["available_cpu_cycles_per_s"] == 100


@pytest.mark.parametrize("content", [None, b"{", b"\xff"])
def test_bad_scenario_input(tmp_path: Path, content: bytes | None) -> None:
    source = tmp_path / "scenario.json"
    if content is not None:
        source.write_bytes(content)
    output = tmp_path / "result.json"
    result = cli("run", "--scenario", source, "--output", output)
    assert result.returncode == 1
    assert result.stdout == ""
    assert f"cannot load scenario {source}" in result.stderr
    assert not output.exists()


@pytest.mark.parametrize("target", ["missing/result.json", "."])
def test_failed_output_is_reported(tmp_path: Path, target: str) -> None:
    output = tmp_path / target
    result = cli("run", "--scenario", DEMO, "--output", output)
    assert result.returncode == 1
    assert result.stdout == ""
    assert f"cannot write result {output}" in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_input_cannot_be_overwritten(tmp_path: Path) -> None:
    source = tmp_path / "scenario.json"
    contents = DEMO.read_bytes()
    source.write_bytes(contents)
    result = cli("run", "--scenario", source, "--output", source)
    assert result.returncode == 1
    assert result.stdout == ""
    assert "result path must differ from the input" in result.stderr
    assert source.read_bytes() == contents


def test_simulation_failure_has_no_success_report_or_output(tmp_path: Path) -> None:
    data = json.loads(DEMO.read_text(encoding="utf-8"))
    data["devices"][0]["nominal_cpu_cycles_per_s"] = 1e-300
    data["tasks"][0]["required_cpu_cycles"] = 1e300
    source = tmp_path / "scenario.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    output = tmp_path / "result.json"
    result = cli("run", "--scenario", source, "--output", output)
    assert result.returncode == 1
    assert result.stdout == ""
    assert "simulation failed" in result.stderr
    assert "unrepresentable compute timing" in result.stderr
    assert not output.exists()
