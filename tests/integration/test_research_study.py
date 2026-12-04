import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from edgepilot.evaluation.energy import PowerConfig
from edgepilot.rl import research_study as study
from edgepilot.rl.dqn import DQNConfig


def test_seed_partitions_and_frozen_protocol() -> None:
    protocol = study._protocol(PowerConfig())
    assert set(protocol["final_seeds"]).isdisjoint(protocol["historical_seeds"])
    assert len(protocol["final_seeds"]) == 5
    assert len(protocol["learner_seeds"]) == 3
    assert len(protocol["provenance"]["simulator_source_sha256"]) == 64
    assert len(protocol["profiles"]) == 8
    with pytest.raises(ValueError, match="disjoint"):
        study._validate_splits((1,), (1,), (2,), (3,))
    with pytest.raises(ValueError, match="distinct"):
        study._validate_splits((1, 1), (2,), (3,), (4,))


def test_miniature_study_repeats_and_pairs_workload_and_learner_seeds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = DQNConfig(hidden_layers=(8,), batch_size=2)
    monkeypatch.setattr(
        study, "CANDIDATES", {study.REFERENCE: (1, config), "candidate": (2, config)}
    )
    monkeypatch.setattr(study, "TASKS", 4)
    monkeypatch.setattr(study, "FINAL_SEEDS", (3_000_000, 3_000_001))
    final_results = []
    for repeat in range(2):
        directory = tmp_path / str(repeat)
        study.prepare(directory, PowerConfig(local_compute_w=5), workers=1)
        assert not (directory / "final.json").exists()
        selection_path = directory / "selection.json"
        selection = json.loads(selection_path.read_text())
        assert selection["selected"] == "candidate"
        for model in selection["models"]:
            report = json.loads((directory / model["training_report"]).read_text())
            assert report["environment_steps"] == 4 * len(report["episodes"])
            assert set(row["seed"] for row in report["episodes"]).isdisjoint(study.VALIDATION_SEEDS)
            assert (
                hashlib.sha256((directory / model["checkpoint"]).read_bytes()).hexdigest()
                == model["checkpoint_sha256"]
            )

        if repeat == 0:
            protocol_path = directory / "protocol.json"
            original_protocol = protocol_path.read_text()
            protocol_path.write_text(original_protocol + " ")
            with pytest.raises(ValueError, match="frozen protocol"):
                study.evaluate(directory)
            protocol_path.write_text(original_protocol)
            checkpoint_path = directory / selection["models"][0]["checkpoint"]
            original_checkpoint = checkpoint_path.read_bytes()
            checkpoint_path.write_bytes(original_checkpoint + b"tampered")
            with pytest.raises(ValueError, match="checkpoint digest"):
                study.evaluate(directory)
            checkpoint_path.write_bytes(original_checkpoint)
            assert not (directory / "final.json").exists()

        study.evaluate(directory)
        final = json.loads((directory / "final.json").read_text())
        assert final["schema_version"] == 1
        assert final["protocol"]["power"]["local_compute_w"] == 5
        assert len(final["scenarios"]) == 16
        assert len(final["runs"]) == 160
        assert Counter(row["scenario_id"] for row in final["runs"]) == {
            scenario_id: 10 for scenario_id in final["scenarios"]
        }
        assert Counter(row["policy"] for row in final["runs"]) == {
            "local-only": 16,
            "edge-only": 16,
            "cloud-only": 16,
            "earliest-delivery": 16,
            "reference_dqn": 48,
            "optimized_dqn": 48,
        }
        assert all(row["result"]["schema_version"] == 2 for row in final["runs"])
        assert len(final["conditions"]) == 8
        for name in ("reference_dqn", "optimized_dqn"):
            summary = final["summary"][name]
            assert summary["workload_seed_statistics"]["completion_rate"]["n"] == 2
            assert summary["learner_seed_statistics"]["completion_rate"]["n"] == 3
        final_results.append(
            (
                final["runs"],
                final["summary"],
                [model["checkpoint_sha256"] for model in selection["models"]],
            )
        )
        with pytest.raises(ValueError, match="frozen protocol"):
            study.evaluate(directory)
    assert final_results[0] == final_results[1]


def test_model_selection_uses_validation_and_declared_tie_breaks() -> None:
    def model(name: str, miss: float, completion: float) -> dict:
        return {
            "candidate": name,
            "validation": [
                {
                    "metrics": {
                        "deadline_miss_rate": miss,
                        "completion_rate": completion,
                        "mean_end_to_end_latency_s": 2,
                    }
                }
            ],
        }

    selected, scores = study.select_candidate(
        [
            model(study.REFERENCE, 0.05, 1),
            model("z", 0.2, 0.9),
            model("a", 0.2, 0.9),
            model("b", 0.2, 0.6),
            model("c", 0.3, 1),
        ]
    )
    assert selected == "a"
    assert scores[study.REFERENCE]["deadline_miss_rate"]["mean"] == 0.05
