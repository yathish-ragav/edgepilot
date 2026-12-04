import json
from pathlib import Path

from edgepilot.interfaces.cli import main


def test_cli_training_and_paired_held_out_evaluation(tmp_path: Path) -> None:
    model, training, evaluation, config = (
        tmp_path / name for name in ("model.pt", "training.json", "evaluation.json", "config.json")
    )
    config.write_text(json.dumps({"dqn": {"hidden_layers": [8], "batch_size": 2}}))
    assert (
        main(
            [
                "dqn-train",
                "--episodes",
                "2",
                "--tasks",
                "4",
                "--config",
                str(config),
                "--checkpoint",
                str(model),
                "--output",
                str(training),
            ]
        )
        == 0
    )
    report = json.loads(training.read_text())
    assert report["environment_steps"] == 8
    assert report["optimizer_updates"] == 7
    assert all(row["losses"] for row in report["episodes"])
    assert {row["seed"] for row in report["episodes"]} == {0, 1}
    validation_seeds = {row["seed"] for row in report["validation_before"]}
    assert validation_seeds.isdisjoint({0, 1})
    assert (
        main(
            [
                "dqn-evaluate",
                "--tasks",
                "4",
                "--checkpoint",
                str(model),
                "--output",
                str(evaluation),
            ]
        )
        == 0
    )
    held_out = json.loads(evaluation.read_text())
    assert held_out["checkpoint_sha256"] == report["checkpoint_sha256"]
    assert len(held_out["runs"]) == 16
    for run in held_out["runs"]:
        assert run["seed"] not in {*validation_seeds, 0, 1}
        assert set(run["results"]) == {
            "dqn",
            "local-only",
            "edge-only",
            "cloud-only",
            "earliest-delivery",
        }
        for result in run["results"].values():
            assert result["metrics"]["submitted_tasks"] == 4
            assert all(snapshot["terminal_time_s"] is not None for snapshot in result["tasks"])
            assert all(pool["allocated_cpu_cycles_per_s"] == 0 for pool in result["resources"])
