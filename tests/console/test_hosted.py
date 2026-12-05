from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.engine import URL

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from edgepilot.console.api import create_app  # noqa: E402
from edgepilot.console.artifacts import release_manifest  # noqa: E402
from edgepilot.console.config import Settings  # noqa: E402
from edgepilot.console.security import HostedSecurity, password_digest  # noqa: E402

ORIGIN = "https://edgepilot.example"
PASSWORD = "test-only operator credential"
SALT = "42" * 16
DATABASE = URL.create("postgresql+psycopg", password="ephemeral-test-only")


@pytest.fixture
def hosted(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    configuration = HostedSecurity(ORIGIN, f"{SALT}:{password_digest(PASSWORD, SALT)}")
    monkeypatch.setenv("EDGEPILOT_MODE", "hosted")
    return TestClient(
        create_app(Settings(mode="hosted", security=configuration, database=DATABASE)),
        base_url=ORIGIN,
    )


def test_hosted_configuration_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EDGEPILOT_MODE", "hosted")
    monkeypatch.delenv("EDGEPILOT_PUBLIC_ORIGIN", raising=False)
    with pytest.raises(ValueError, match="HTTPS origin"):
        Settings.from_env()
    with pytest.raises(ValueError, match="operator authentication"):
        Settings(mode="hosted", database=DATABASE)
    with pytest.raises(ValueError, match="scrypt"):
        HostedSecurity(ORIGIN, "insecure")
    with pytest.raises(ValueError, match="HTTPS origin"):
        HostedSecurity("https://edgepilot.example/path", "insecure")


def test_public_reads_and_private_routes(hosted: TestClient) -> None:
    assert hosted.get("/api/v1/session").json() == {"mode": "hosted", "operator": False}
    assert hosted.get("/api/v1/health").status_code == 200
    assert hosted.get("/api/v1/artifacts/benchmark").status_code == 404
    assert hosted.get("/api/v1/artifacts/training").json() == {}
    for path in ("runs", f"runs/{uuid4()}", f"runs/{uuid4()}/result", "policies", "openapi.json"):
        assert hosted.get(f"/api/v1/{path}").status_code == 401
    for path in ("scenarios/validate", "runs", "session/logout"):
        assert (
            hosted.post(f"/api/v1/{path}", json={}, headers={"Origin": ORIGIN}).status_code == 401
        )


def test_session_csrf_cookie_attributes_and_revocation(hosted: TestClient) -> None:
    login = "/api/v1/session/login"
    headers = {"Origin": ORIGIN}
    assert hosted.post(login, json={"password": PASSWORD}).status_code == 403
    response = hosted.post(login, json={"password": PASSWORD}, headers=headers)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    cookie = response.headers["set-cookie"]
    for attribute in ("__Host-edgepilot=", "HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert attribute in cookie
    assert "Domain=" not in cookie
    session_cookie = cookie.split(";")[0]
    assert hosted.get("/api/v1/policies").status_code == 200
    assert hosted.post("/api/v1/runs", json={}).status_code == 403
    assert (
        hosted.post(
            "/api/v1/runs", json={}, headers={"Origin": "https://attacker.example"}
        ).status_code
        == 403
    )
    assert hosted.post("/api/v1/runs", json={}, headers=headers).status_code == 422
    assert (
        hosted.post(
            "/api/v1/runs",
            content=b"x" * (256 * 1024 + 1),
            headers={**headers, "Content-Type": "application/json"},
        ).status_code
        == 413
    )
    assert hosted.post("/api/v1/session/logout", json={}, headers=headers).status_code == 200
    hosted.cookies.clear()
    assert hosted.get("/api/v1/policies", headers={"Cookie": session_cookie}).status_code == 401


def test_login_throttles_attempts(hosted: TestClient) -> None:
    url = "/api/v1/session/login"
    assert (
        hosted.post(url, headers={"Origin": ORIGIN}, json={"password": "wrong"}).status_code == 401
    )
    assert (
        hosted.post(url, headers={"Origin": ORIGIN}, json={"password": PASSWORD}).status_code == 429
    )


def test_release_manifest_requires_independent_pin(tmp_path: Path) -> None:
    pin = "6fc2806b002f618b9eb2d53ee85ccd4ef18d3eecd6b686213cb19944a3ebaf39"
    original = Path("release/ep-015-manifest.json").read_bytes()
    manifest = tmp_path / "release-manifest.json"
    manifest.write_bytes(original)
    assert len(release_manifest(tmp_path, pin)) == 11
    manifest.write_bytes(original.replace(b"EP-015", b"EP-016"))
    with pytest.raises(ValueError, match="does not match"):
        release_manifest(tmp_path, pin)
