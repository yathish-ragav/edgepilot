import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from edgepilot.console.api import create_app  # noqa: E402
from edgepilot.console.application import checkpoint_bytes, prepare  # noqa: E402
from edgepilot.console.config import Checkpoint, Settings  # noqa: E402
from edgepilot.console.schemas import RunRequest  # noqa: E402

GENERATED = {
    "policy": "earliest-delivery",
    "source": {"workload": "mixed", "conditions": "balanced", "seed": 17, "task_count": 12},
}
DEMO = Path("configs/scenarios/remote-demo.json")


def test_validation_uses_core_generator_and_explicit_scenario() -> None:
    client = TestClient(create_app(Settings()))
    validated = client.post("/api/v1/scenarios/validate", json=GENERATED)
    assert validated.status_code == 200, validated.text
    assert validated.json() == client.post("/api/v1/scenarios/validate", json=GENERATED).json()
    assert validated.json()["generator"]["seed"] == 17
    assert len(validated.json()["scenario"]["tasks"]) == 12
    custom = {"policy": "explicit", "source": json.loads(DEMO.read_text())}
    assert client.post("/api/v1/scenarios/validate", json=custom).status_code == 200
    custom["policy"] = "edge-only"
    response = client.post("/api/v1/scenarios/validate", json=custom)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_scenario"


def test_validation_rejects_duplicate_precision_and_large_bodies() -> None:
    client = TestClient(create_app(Settings()))
    url = "/api/v1/scenarios/validate"
    headers = {"Content-Type": "application/json"}
    raw = '{"policy":"explicit","source":' + DEMO.read_text() + "}"
    too_precise = raw.replace('"deadline_time_s": 8', '"deadline_time_s": 8.00000000000000001')
    assert client.post(url, content=too_precise, headers=headers).status_code == 422
    duplicate = raw.replace('"scenario_id":', '"scenario_id": "first", "scenario_id":')
    assert client.post(url, content=duplicate, headers=headers).status_code == 422
    assert client.post(url, content=b"x" * (256 * 1024 + 1), headers=headers).status_code == 413
    assert client.post(url, data={"path": "/tmp/weights.pt"}).status_code == 415
    bad = {**GENERATED, "source": {**GENERATED["source"], "task_count": True}}
    assert client.post(url, json=bad).status_code == 422


def test_artifacts_unavailable_and_dqn_digest_status(tmp_path: Path) -> None:
    weights = tmp_path / "verified.pt"
    weights.write_bytes(b"test")
    config = Checkpoint(weights, hashlib.sha256(b"test").hexdigest())
    client = TestClient(create_app(Settings(optimized=config)))
    assert (
        client.get("/api/v1/artifacts/benchmark").json()["error"]["code"] == "artifact_unavailable"
    )
    assert client.get("/api/v1/artifacts/training/unlisted").status_code == 404

    def catalog() -> dict:
        return {item["name"]: item for item in client.get("/api/v1/policies").json()}

    assert not catalog()["reference_dqn"]["available"]
    assert catalog()["optimized_dqn"]["available"]
    weights.write_bytes(b"changed")
    assert not catalog()["optimized_dqn"]["available"]
    with pytest.raises(ValueError, match="digest mismatch"):
        checkpoint_bytes(config)


def test_explicit_without_assignments_is_invalid() -> None:
    with pytest.raises(ValueError, match="assigned tasks"):
        prepare(RunRequest.model_validate({**GENERATED, "policy": "explicit"}))
