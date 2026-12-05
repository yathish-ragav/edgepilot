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
    def __init__(self, app: ASGIApp, sessions: Sessions) -> None:
        self.app = app
        self.sessions = sessions

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        path, method = scope["path"], request.method
        public_read = method == "GET" and (
            path in PUBLIC_READS or re.fullmatch(r"/api/v1/artifacts/training/[a-z0-9-]+", path)
        )
        if method not in {"GET", "HEAD", "OPTIONS"} and request.headers.getlist("origin") != [
            self.sessions.config.origin
        ]:
            status, code, message = 403, "invalid_origin", "Expected the configured HTTPS origin."
        elif not (
            public_read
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
