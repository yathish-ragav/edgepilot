import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

CONFIGS = Path(__file__).resolve().parents[2] / "configs/scenarios"
COMMAND = Path(sys.executable).with_name("edgepilot")


def cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([COMMAND, *args], check=False, capture_output=True, text=True, timeout=15)


def test_v1_hash_and_remote_cli(tmp_path: Path) -> None:
    target = tmp_path / "result.json"
    for scenario in ("local-demo.json", "remote-demo.json"):
        run = cli("run", "--scenario", CONFIGS / scenario, "--output", target)
        assert run.returncode == 0, run.stderr
        if scenario == "local-demo.json":
            expected = "ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c"
            assert hashlib.sha256(target.read_bytes()).hexdigest() == expected
        else:
            assert "3/3 completed" in run.stdout
            result = json.loads(target.read_bytes())
            assert result["schema_version"] == 2
            assert [task["terminal_time_s"] for task in result["tasks"]] == [2, 4, 6.5]


def test_cli_comparison_provenance_pairing_and_replay(tmp_path: Path) -> None:
    output = tmp_path / "comparison.json"
    args = (
        "compare",
        "--workload",
        "mixed",
        "--conditions",
        "constrained",
        "--seeds",
        "11",
        "29",
        "--tasks",
        "8",
        "--output",
        output,
    )
    completed = cli(*args)
    assert completed.returncode == 0, completed.stderr
    assert len(completed.stdout.splitlines()) == 8
    content = output.read_bytes()
    assert cli(*args).stdout == completed.stdout
    assert output.read_bytes() == content
    runs = json.loads(content)["runs"]
    for seed in (11, 29):
        paired = [run for run in runs if run["workload_seed"] == seed]
        assert [run["policy"]["name"] for run in paired] == [
            "local-only",
            "edge-only",
            "cloud-only",
            "earliest-delivery",
        ]
        assert all(run["scenario"] == paired[0]["scenario"] for run in paired)
    for run in runs:
        provenance = run["provenance"]
        assert len(provenance["source_revision"]) == 40
        assert len(provenance["simulator_source_sha256"]) == 64
        assert type(provenance["dirty_tree"]) is bool

    replay_scenario = tmp_path / "replay.json"
    replay_scenario.write_text(json.dumps(runs[-1]["scenario"]))
    replay_result = tmp_path / "replay-result.json"
    replay = cli(
        "run",
        "--scenario",
        replay_scenario,
        "--policy",
        "earliest-delivery",
        "--output",
        replay_result,
    )
    assert replay.returncode == 0, replay.stderr
    result = json.loads(replay_result.read_bytes())
    assert result["metrics"] == runs[-1]["metrics"]
    assert result["tasks"] == runs[-1]["tasks"]


@pytest.mark.parametrize("seeds", [("11", "11"), ("x",)])
def test_invalid_comparison_configuration(tmp_path: Path, seeds: tuple[str, ...]) -> None:
    output = tmp_path / "comparison.json"
    result = cli(
        "compare",
        "--workload",
        "mixed",
        "--conditions",
        "balanced",
        "--seeds",
        *seeds,
        "--output",
        output,
    )
    assert result.returncode != 0
    assert not output.exists()
