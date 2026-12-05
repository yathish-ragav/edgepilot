"""Single-operator authentication and the hosted API access boundary."""

import hashlib
import re
import secrets
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

DEMO_COOKIE = "__Host-edgepilot-demo"
DEMO_SESSION_SECONDS = 24 * 60 * 60
DEMO_PATH = "/api/v1/demo"
PROBE_PATH = "/api/v1/deployment-ready"
COOKIE = "__Host-edgepilot"
SESSION_SECONDS = 8 * 60 * 60
PUBLIC_READS = frozenset(
    {
        "/api/v1/health",
        "/api/v1/readiness",
        "/api/v1/session",
        "/api/v1/artifacts/benchmark",
        "/api/v1/artifacts/training",
    }
)
DEMO_RESULT = re.compile(r"/api/v1/demo/runs/[a-f0-9-]{36}(?:/result)?")


def visitor_digest(token: str | None) -> str | None:
    if token is not None and re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return hashlib.sha256(token.encode("ascii")).hexdigest()
    return None


LOGIN = "/api/v1/session/login"


def password_digest(password: str, salt: str) -> str:
    return hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64 * 1024**2
    ).hex()


@dataclass(frozen=True, slots=True)
class HostedSecurity:
    origin: str
    verifier: str = field(repr=False)

    def __post_init__(self) -> None:
        origin = urlsplit(self.origin)
        if (
            not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?", self.origin)
            or not origin.hostname
            or origin.port == 0
        ):
            raise ValueError("Hosted mode requires a canonical HTTPS origin")
        if not re.fullmatch(r"[a-f0-9]{32}:[a-f0-9]{128}", self.verifier):
            raise ValueError("Hosted mode requires a salted scrypt operator verifier")


class Sessions:
    def __init__(self, config: HostedSecurity) -> None:
        self.config = config
        self._lock = Lock()
        self._token: str | None = None
        self._expires = 0.0
        self._next_attempt = 0.0

    def authorized(self, token: str | None) -> bool:
        with self._lock:
            return (
                self._token is not None
                and token is not None
                and monotonic() < self._expires
                and secrets.compare_digest(self._token, hashlib.sha256(token.encode()).hexdigest())
            )

    def login(self, password: str) -> tuple[int, str | None]:
        with self._lock:
            now = monotonic()
            if now < self._next_attempt:
                return 429, None
            self._next_attempt = now + 1
        salt, expected = self.config.verifier.split(":")
        if not secrets.compare_digest(password_digest(password, salt), expected):
            return 401, None
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._token = hashlib.sha256(token.encode()).hexdigest()
            self._expires = monotonic() + SESSION_SECONDS
        return 200, token

    def logout(self, token: str) -> None:
        with self._lock:
            if self._token == hashlib.sha256(token.encode()).hexdigest():
                self._token = None


class HostedBoundary:
    def __init__(self, app: ASGIApp, sessions: Sessions, gateway_secret: str | None) -> None:
        self.app = app
        self.sessions = sessions
        self.gateway_secret = gateway_secret

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        path, method = scope["path"], request.method
        public_read = method == "GET" and (
            path in PUBLIC_READS or re.fullmatch(r"/api/v1/artifacts/training/[a-z0-9-]+", path)
        )
        probe = method == "GET" and path in {"/api/v1/health", PROBE_PATH}
        demo_route = self.gateway_secret is not None and (
            (method == "POST" and path in {f"{DEMO_PATH}/runs", f"{DEMO_PATH}/validate"})
            or (
                method == "GET" and (path == f"{DEMO_PATH}/policies" or DEMO_RESULT.fullmatch(path))
            )
        )
        keys = request.headers.getlist("x-edgepilot-gateway")
        if (
            self.gateway_secret is not None
            and not probe
            and not (
                len(keys) == 1
                and secrets.compare_digest(
                    keys[0].encode("latin1"), self.gateway_secret.encode("ascii")
                )
            )
        ):
            status, code, message = 403, "gateway_required", "Use the EdgePilot frontend."
        elif method not in {"GET", "HEAD", "OPTIONS"} and request.headers.getlist("origin") != [
            self.sessions.config.origin
        ]:
            status, code, message = 403, "invalid_origin", "Expected the configured HTTPS origin."
        elif not (
            public_read
            or demo_route
            or (probe and self.gateway_secret is not None)
            or (method == "POST" and path == LOGIN)
            or self.sessions.authorized(request.cookies.get(COOKIE))
        ):
            status, code, message = 401, "operator_required", "Sign in as the operator."
        else:

            async def private_response(message: Message) -> None:
                if message["type"] == "http.response.start":
                    MutableHeaders(scope=message)["Cache-Control"] = "no-store"
                await send(message)

            await self.app(scope, receive, private_response)
            return
        await JSONResponse(
            status_code=status,
            content={"error": {"code": code, "message": message}},
            headers={"Cache-Control": "no-store"},
        )(scope, receive, send)
