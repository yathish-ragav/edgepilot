import hashlib
import json
import os
from pathlib import Path
from time import monotonic, sleep

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from edgepilot.console.api import create_app  # noqa: E402
from edgepilot.console.config import Checkpoint, Settings  # noqa: E402
from edgepilot.console.persistence import Run, Store, now  # noqa: E402


def wait_for(client: TestClient, path: str, *, statuses: set[str] | None = None) -> dict:
    deadline = monotonic() + 12
    while monotonic() < deadline:
        response = client.get(f"/api/v1/{path}")
        if response.status_code == 200:
            data = response.json()
            if statuses is None or data["run"]["status"] in statuses:
                return data
        sleep(0.05)
    pytest.fail(f"Timed out waiting for {path}: {response.text}")


@pytest.fixture
def settings() -> Settings:
    database_url = os.getenv("EDGEPILOT_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Requires a migrated PostgreSQL test database (EDGEPILOT_TEST_DATABASE_URL)")
    return Settings(database=make_url(database_url))


def test_round_trip_restart_and_restart_recovery(settings: Settings) -> None:
    scenario = json.loads(Path("configs/scenarios/remote-demo.json").read_text())
    with TestClient(create_app(settings)) as client:
        wait_for(client, "readiness")
        response = client.post("/api/v1/runs", json={"policy": "explicit", "source": scenario})
        assert response.status_code == 202, response.text
        run_id = response.json()["id"]
        result = wait_for(client, f"runs/{run_id}/result")
        assert result["run"]["wall_seconds"] > 0
        snapshots = {row["task_id"]: row for row in result["simulation"]["tasks"]}
        assert snapshots["edge-task"]["terminal_time_s"] == 4
        assert snapshots["cloud-task"]["terminal_time_s"] == 6.5
        assert result["simulation"]["metrics"]["deadline_misses"] == 1
        assert result["energy"]["total_j"] > 0

    store = Store(settings.database)
    with store.session.begin() as session:
        rows = [
            Run(
                status=status,
                policy="explicit",
                scenario=scenario,
                configuration={},
                provenance=result["provenance"],
                started_at=now() if status == "running" else None,
            )
            for status in ("running", "queued")
        ]
        session.add_all(rows)
        session.flush()
        interrupted, queued = (row.id for row in rows)
    store.engine.dispose()

    with TestClient(create_app(settings)) as client:
        wait_for(client, "readiness")
        assert client.get(f"/api/v1/runs/{run_id}/result").json() == result
        assert client.get(f"/api/v1/runs/{interrupted}").json()["run"]["error"]["code"] == (
            "interrupted"
        )
        completed = wait_for(client, f"runs/{queued}/result")
        assert completed["simulation"] == result["simulation"]
        assert any(row["id"] == run_id for row in client.get("/api/v1/runs").json())


def test_model_unavailable_and_failed_execution(settings: Settings, tmp_path: Path) -> None:
    path = tmp_path / "invalid-weights.pt"
    payload = b"not a torch checkpoint"
    path.write_bytes(payload)
    configured = Settings(
        database=settings.database,
        reference=Checkpoint(path, hashlib.sha256(payload).hexdigest()),
    )
    request = {
        "source": {"workload": "mixed", "conditions": "balanced", "seed": 1, "task_count": 2}
    }
    with TestClient(create_app(configured)) as client:
        wait_for(client, "readiness")
        absent = client.post("/api/v1/runs", json={**request, "policy": "optimized_dqn"})
        assert absent.status_code == 409
        assert absent.json()["error"]["code"] == "policy_unavailable"
        accepted = client.post("/api/v1/runs", json={**request, "policy": "reference_dqn"})
        assert accepted.status_code == 202, accepted.text
        url = f"runs/{accepted.json()['id']}"
        failed = wait_for(client, url, statuses={"failed"})
        assert failed["run"]["error"]["code"] == "execution_failed"
        assert client.get(f"/api/v1/{url}/result").status_code == 409


def test_real_ep015_artifacts_and_inference(settings: Settings) -> None:
    value = os.getenv("EDGEPILOT_TEST_ARTIFACT_DIR")
    if not value:
        pytest.skip("Requires the operator's EP-015 exports")
    root = Path(value)
    selection = json.loads((root / "selection.json").read_text())
    models = {item["candidate"]: item for item in selection["models"] if item["learner_seed"] == 17}

    def config(candidate: str) -> Checkpoint:
        return Checkpoint(
            root / models[candidate]["checkpoint"], models[candidate]["checkpoint_sha256"]
        )

    configured = Settings(
        database=settings.database,
        artifacts=root,
        reference=config("reference-128"),
        optimized=config(selection["selected"]),
    )
    with TestClient(create_app(configured)) as client:
        wait_for(client, "readiness")
        study = wait_for(client, "artifacts/benchmark")
        assert study["run_count"] == 400
        assert study["summary"]["optimized_dqn"]["completion_rate"]["mean"] == pytest.approx(
            0.8951, abs=0.00005
        )
        training = wait_for(client, f"artifacts/training/{study['optimized']}-17")
        assert len(training["episodes"]) > 128
        for policy, trusted in (
            ("reference_dqn", configured.reference),
            ("optimized_dqn", configured.optimized),
        ):
            request = {
                "policy": policy,
                "inference_seed": 123,
                "source": {
                    "workload": "mixed",
                    "conditions": "balanced",
                    "seed": 1,
                    "task_count": 5,
                },
            }
            response = client.post("/api/v1/runs", json=request)
            assert response.status_code == 202, response.text
            result = wait_for(client, f"runs/{response.json()['id']}/result")
            assert result["run"]["policy"] == policy
            assert result["policy_configuration"]["checkpoint_sha256"] == trusted.sha256
            assert result["policy_configuration"]["inference_seed"] == 123
            assert result["simulation"]["metrics"]["submitted_tasks"] == 5


def test_dispatcher_enforces_capacity_and_kills_timed_out_child(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess
    import sys

    normal = subprocess.Popen

    def slow_worker(args: list[str], *pos, **kwargs) -> subprocess.Popen:
        if args == [sys.executable, "-m", "edgepilot.console.worker"]:
            args = [sys.executable, "-c", "from time import sleep; sleep(20)"]
        return normal(args, *pos, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", slow_worker)
    request = {
        "policy": "earliest-delivery",
        "source": {"workload": "mixed", "conditions": "balanced", "seed": 3, "task_count": 2},
    }
    with TestClient(
        create_app(Settings(database=settings.database, max_active=1, timeout_s=2))
    ) as client:
        wait_for(client, "readiness")
        first = client.post("/api/v1/runs", json=request)
        assert first.status_code == 202, first.text
        rejected = client.post("/api/v1/runs", json=request)
        assert rejected.status_code == 429
        status = wait_for(client, f"runs/{first.json()['id']}", statuses={"failed"})["run"]
        assert status["error"]["code"] == "timeout"
        assert 1.8 <= status["wall_seconds"] < 5
