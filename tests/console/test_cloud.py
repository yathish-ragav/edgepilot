"""Cloud boundary and dispatcher behavior against an isolated PostgreSQL database."""

import hashlib
import io
import os
import runpy
import tarfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from time import sleep

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, select  # noqa: E402
from test_postgres import settings, wait_for  # noqa: E402, F401

from edgepilot.console.api import create_app  # noqa: E402
from edgepilot.console.config import Settings  # noqa: E402
from edgepilot.console.persistence import (  # noqa: E402
    DEMO_HOURLY,
    QueueFull,
    Run,
    Store,
    SubmissionLimited,
    now,
)
from edgepilot.console.security import HostedSecurity, password_digest  # noqa: E402

ORIGIN = "https://console.example.test"
GATEWAY = "89" * 32
PASSWORD = "test operator"
SALT = "af" * 16
MANIFEST = "6fc2806b002f618b9eb2d53ee85ccd4ef18d3eecd6b686213cb19944a3ebaf39"
REQUEST = {
    "policy": "earliest-delivery",
    "source": {"workload": "mixed", "conditions": "balanced", "seed": 17, "task_count": 5},
}
HEADERS = {"Origin": ORIGIN, "X-EdgePilot-Gateway": GATEWAY}


@pytest.fixture
def cloud(settings: Settings) -> Settings:  # noqa: F811
    path = os.getenv("EDGEPILOT_TEST_ARTIFACT_DIR")
    if not path:
        pytest.skip("Requires provisioned EP-015 artifacts")
    return Settings(
        database=settings.database,
        artifacts=Path(path),
        manifest_sha256=MANIFEST,
        mode="hosted",
        security=HostedSecurity(ORIGIN, f"{SALT}:{password_digest(PASSWORD, SALT)}"),
        gateway_secret=GATEWAY,
        timeout_s=20,
        max_active=4,
    )


def browser(app, **kwargs) -> TestClient:
    return TestClient(app, base_url=ORIGIN, headers=HEADERS, **kwargs)


def test_preset_demo_ownership_models_and_private_history(cloud: Settings) -> None:
    app = create_app(cloud)
    with browser(app) as visitor:
        stranger = browser(app)
        operator = browser(app)
        wait_for(visitor, "readiness")
        assert visitor.get("/api/v1/session").json() == {
            "mode": "hosted",
            "operator": False,
            "demo": True,
        }
        railway = TestClient(app, base_url="https://api.example.test")
        assert railway.get("/api/v1/deployment-ready").status_code == 200
        assert (
            railway.post(
                "/api/v1/demo/runs",
                headers={"Origin": ORIGIN, "X-Forwarded-For": "127.0.0.1"},
                json=REQUEST,
            ).status_code
            == 403
        )
        assert (
            visitor.post(
                "/api/v1/demo/runs",
                headers={"Origin": "https://preview.example.test"},
                json=REQUEST,
            ).status_code
            == 403
        )
        assert (
            visitor.options("/api/v1/demo/runs").headers.get("access-control-allow-origin") is None
        )
        for source in (
            {**REQUEST["source"], "task_count": 33},
            {**REQUEST["source"], "task_count": "5"},
            {**REQUEST["source"], "conditions": "unknown"},
            {**REQUEST["source"], "unexpected": True},
            {"schema_version": 2},
        ):
            assert (
                visitor.post("/api/v1/demo/runs", json={**REQUEST, "source": source}).status_code
                == 422
            )
        assert (
            visitor.post("/api/v1/demo/runs", json={**REQUEST, "policy": "explicit"}).status_code
            == 422
        )
        assert visitor.post("/api/v1/demo/runs", json={"extra": "x" * 2100}).status_code == 413
        assert visitor.get("/api/v1/runs").status_code == 401
        assert visitor.get("/api/v1/artifacts/benchmark").json()["run_count"] == 400

        public_ids = []
        for policy in ("reference_dqn", "optimized_dqn", "earliest-delivery"):
            response = visitor.post("/api/v1/demo/runs", json={**REQUEST, "policy": policy})
            assert response.status_code == 202, response.text
            assert response.headers["cache-control"] == "no-store"
            cookie = response.headers["set-cookie"]
            assert all(
                value in cookie for value in ("HttpOnly", "Secure", "SameSite=strict", "Path=/")
            )
            run_id = response.json()["id"]
            public_ids.append(run_id)
            result = wait_for(visitor, f"demo/runs/{run_id}/result")
            assert result["run"]["policy"] == policy
            assert result["simulation"]["metrics"]["submitted_tasks"] == 5
            if policy.endswith("_dqn"):
                policy_info = next(
                    item
                    for item in visitor.get("/api/v1/demo/policies").json()
                    if item["name"] == policy
                )
                assert (
                    result["policy_configuration"]["checkpoint_sha256"]
                    == (policy_info["configuration"]["checkpoint_sha256"])
                )
            assert stranger.get(f"/api/v1/demo/runs/{run_id}/result").status_code == 404
        assert visitor.post("/api/v1/demo/runs", json=REQUEST).json()["error"]["code"] == (
            "submission_limit"
        )
        assert (
            operator.post("/api/v1/session/login", json={"password": PASSWORD}).status_code == 200
        )
        private = operator.post("/api/v1/runs", json=REQUEST)
        assert private.status_code == 202, private.text
        private_id = private.json()["id"]
        wait_for(operator, f"runs/{private_id}/result")
        assert visitor.get(f"/api/v1/demo/runs/{private_id}").status_code == 404
        assert operator.get(f"/api/v1/runs/{public_ids[0]}").status_code == 404
        history = {item["id"] for item in operator.get("/api/v1/runs").json()}
        assert private_id in history
        assert not history.intersection(public_ids)

    with browser(create_app(cloud), cookies=dict(visitor.cookies)) as restarted:
        wait_for(restarted, "readiness")
        assert restarted.get(f"/api/v1/demo/runs/{public_ids[0]}/result").status_code == 200
        assert restarted.get("/api/v1/runs").status_code == 401


def test_overlap_keep_incumbent_and_purge_expired_results(cloud: Settings) -> None:
    store = Store(cloud.database)
    with ExitStack() as overlap:
        incumbent = overlap.enter_context(browser(create_app(cloud)))
        wait_for(incumbent, "readiness")
        with browser(create_app(cloud)) as successor:
            assert successor.get("/api/v1/deployment-ready").status_code == 200
            assert successor.get("/api/v1/readiness").status_code == 503
            assert successor.post("/api/v1/demo/runs", json=REQUEST).status_code == 503
            assert incumbent.get("/api/v1/readiness").status_code == 200
            overlap.close()
            wait_for(successor, "readiness")
    with store.session.begin() as session:
        old = Run(
            visitor="ee" * 32,
            status="failed",
            policy="earliest-delivery",
            scenario={},
            configuration={},
            provenance={},
            error={"code": "timeout", "message": "test"},
            created_at=now() - timedelta(hours=25),
        )
        interrupted = Run(
            visitor="ef" * 32,
            status="running",
            policy="earliest-delivery",
            scenario={},
            configuration={},
            provenance={},
            started_at=now() - timedelta(seconds=26),
        )
        session.add_all([old, interrupted])
        session.flush()
        old_id, interrupted_id = old.id, interrupted.id

    with browser(create_app(cloud)) as successor:
        wait_for(successor, "readiness")
        with store.session() as session:
            assert session.get(Run, interrupted_id).error["code"] == "interrupted"
        # Wait until the periodic maintenance transaction has committed.
        for _ in range(30):
            with store.session() as session:
                if session.get(Run, old_id) is None:
                    break
            sleep(0.05)
        else:
            pytest.fail("Expired public run was retained")
    store.engine.dispose()


def test_global_quota_is_atomic_and_ignores_new_visitor_tokens(cloud: Settings) -> None:
    store = Store(cloud.database)
    with store.session.begin() as session:
        session.execute(delete(Run).where(Run.visitor.is_not(None)))
        session.add_all(
            Run(
                visitor=f"{key:064x}",
                status="failed",
                policy="earliest-delivery",
                scenario={},
                configuration={},
                provenance={},
                error={"code": "timeout", "message": "test"},
            )
            for key in range(DEMO_HOURLY - 1)
        )

    def admit(key: int) -> bool:
        try:
            store.submit("earliest-delivery", {}, {}, {}, 4, visitor=f"{key:064x}", cloud=True)
            return True
        except SubmissionLimited:
            return False

    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            assert sum(pool.map(admit, range(100, 105))) == 1
        with store.session.begin() as session:
            rows = list(session.scalars(select(Run).where(Run.visitor.is_not(None))))
            assert len(rows) == DEMO_HOURLY
    finally:
        with store.session.begin() as session:
            session.execute(delete(Run).where(Run.visitor.is_not(None)))
        store.engine.dispose()


def test_demo_and_private_admission_share_the_exact_active_capacity(cloud: Settings) -> None:
    store = Store(cloud.database)
    private = store.submit("earliest-delivery", {}, {}, {}, 4, cloud=True)
    try:
        with pytest.raises(QueueFull):
            store.submit("earliest-delivery", {}, {}, {}, 1, visitor="fe" * 32, cloud=True)
    finally:
        with store.session.begin() as session:
            session.execute(delete(Run).where(Run.id == private.id))
        store.engine.dispose()


def test_cloud_startup_fails_closed_on_wrong_manifest(cloud: Settings) -> None:
    invalid = replace(cloud, manifest_sha256="0" * 64)
    with pytest.raises(RuntimeError, match="approved benchmark"), browser(create_app(invalid)):
        pytest.fail("Invalid cloud artifacts allowed startup")


def test_database_provider_dialect_preserves_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    from edgepilot.console.config import database_url

    monkeypatch.setenv("EDGEPILOT_DATABASE_URL", "postgres://user:p%40ss@db.example:5432/console")
    url = database_url()
    assert (url.drivername, url.password, url.host) == ("postgresql+psycopg", "p@ss", "db.example")


@pytest.mark.parametrize(
    "name, kind",
    [
        ("../checkpoint.pt", tarfile.REGTYPE),
        ("/checkpoint.pt", tarfile.REGTYPE),
        ("surplus.pt", tarfile.REGTYPE),
        ("checkpoint.pt", tarfile.SYMTYPE),
        ("checkpoint.pt", tarfile.LNKTYPE),
    ],
)
def test_archive_rejects_unsafe_members(name: str, kind: bytes) -> None:
    script = runpy.run_path("scripts/cloud-artifacts.py")
    inventory = {"checkpoint.pt": hashlib.sha256(b"").hexdigest()}
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        member = tarfile.TarInfo(name)
        member.type = kind
        member.linkname = "../target"
        archive.addfile(member)
    with pytest.raises(ValueError, match="archive member"):
        script["verify_members"](buffer.getvalue(), inventory)


def test_archive_rejects_wrong_digest(tmp_path: Path) -> None:
    script = runpy.run_path("scripts/cloud-artifacts.py")
    destination = tmp_path / "not-created"
    with pytest.raises(ValueError, match="archive pin"):
        script["provision"](b"unapproved archive", destination)
    assert not destination.exists()
