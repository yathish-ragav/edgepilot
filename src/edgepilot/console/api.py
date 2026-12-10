"""Versioned HTTP routes for the local research console."""

import logging
import secrets
from asyncio import get_running_loop, timeout_at
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from threading import Event, Thread
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from edgepilot.console import artifacts
from edgepilot.console.application import policies, prepare, provenance
from edgepilot.console.config import Settings
from edgepilot.console.persistence import QueueFull, Run, Store, SubmissionLimited
from edgepilot.console.schemas import (
    DemoRequest,
    EffectiveScenario,
    ErrorEnvelope,
    ErrorInfo,
    PolicyInfo,
    RunDetail,
    RunInfo,
    RunRequest,
    RunResult,
)
from edgepilot.console.security import (
    COOKIE,
    DEMO_COOKIE,
    DEMO_PATH,
    DEMO_SESSION_SECONDS,
    PROBE_PATH,
    SESSION_SECONDS,
    HostedBoundary,
    Sessions,
    visitor_digest,
)
from edgepilot.console.worker import dispatch

LOGGER = logging.getLogger(__name__)
BODY_LIMIT = 256 * 1024
DEMO_BODY_LIMIT = 2048
ARTIFACT_ERRORS = (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError)


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.detail = ErrorEnvelope(error=ErrorInfo(code=code, message=message))


def _response(error: Problem) -> JSONResponse:
    return JSONResponse(status_code=error.status, content=error.detail.model_dump())


class LimitInput:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        limit = DEMO_BODY_LIMIT if scope["path"].startswith(f"{DEMO_PATH}/") else BODY_LIMIT
        if request.headers.get("content-type", "").partition(";")[0].strip().lower() != (
            "application/json"
        ):
            error = Problem(415, "unsupported_media_type", "Expected application/json.")
        else:
            body = bytearray()
            deadline = get_running_loop().time() + 5
            while True:
                try:
                    async with timeout_at(deadline):
                        message = await receive()
                except TimeoutError:
                    error = Problem(408, "request_timeout", "Request body timed out.")
                    break
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > limit:
                    error = Problem(
                        413, "request_too_large", f"Request exceeds {limit // 1024} KiB."
                    )
                    break
                body.extend(chunk)
                if not message.get("more_body", False):
                    try:
                        request.state.raw = body.decode("utf-8")
                    except UnicodeDecodeError:
                        error = Problem(422, "invalid_json", "Expected UTF-8 JSON.")
                        break

                    async def replay() -> Message:
                        return {"type": "http.request", "body": bytes(body), "more_body": False}

                    await self.app(scope, replay, send)
                    return
        await _response(error)(scope, receive, send)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    sessions = (
        Sessions(settings.security) if settings.mode == "hosted" and settings.security else None
    )
    store = Store(settings.database)
    worker_ready = Event()
    if sessions:
        settings = replace(settings, reference=None, optimized=None)
    pins: dict[str, str] | None = None
    benchmark: dict | None = None
    demo_policies: tuple[PolicyInfo, ...] = ()
    models: dict[str, artifacts.ModelIdentity] = {}

    def load_artifacts() -> None:
        nonlocal benchmark, models, pins, settings, demo_policies
        if settings.artifacts and (not sessions or settings.manifest_sha256):
            try:
                if settings.manifest_sha256:
                    pins = artifacts.release_manifest(settings.artifacts, settings.manifest_sha256)
                benchmark, models = artifacts.study(settings.artifacts, pins)
                if sessions and pins:
                    approved = {}
                    for key in ("reference", "optimized"):
                        try:
                            approved[key] = artifacts.release_checkpoint(
                                settings.artifacts, benchmark[key], models, pins
                            )
                        except ARTIFACT_ERRORS:
                            LOGGER.warning("Approved %s checkpoint is unavailable", key)
                    settings = replace(settings, **approved)
            except ARTIFACT_ERRORS:
                LOGGER.warning("Configured EP-015 artifact set is unavailable or invalid")
        if settings.demo:
            if not (benchmark and settings.reference and settings.optimized):
                raise RuntimeError(
                    "Cloud demo requires the approved benchmark and both checkpoints"
                )
            demo_policies = tuple(
                policy for policy in policies(settings) if policy.name != "explicit"
            )
            if not all(policy.available for policy in demo_policies):
                raise RuntimeError("Cloud demo checkpoint verification failed")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await run_in_threadpool(load_artifacts)
        if settings.demo:
            try:
                migrated = await run_in_threadpool(store.ready)
            except SQLAlchemyError:
                migrated = False
            if not migrated:
                raise RuntimeError("Cloud database migration or connectivity check failed")
        stop = Event()
        worker = Thread(target=dispatch, args=(store, settings, stop, worker_ready), daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            await run_in_threadpool(worker.join)
            store.engine.dispose()

    app = FastAPI(
        title="EdgePilot Console",
        version="1",
        lifespan=lifespan,
        openapi_url=None if sessions else "/openapi.json",
    )
    app.add_middleware(LimitInput)
    if sessions:
        app.add_middleware(
            HostedBoundary, sessions=sessions, gateway_secret=settings.gateway_secret
        )

    def session_payload(operator: bool) -> dict:
        data = {"mode": settings.mode, "operator": operator}
        if settings.demo:
            data["demo"] = True
        return data

    @app.get("/api/v1/session")
    def session(request: Request) -> dict:
        return session_payload(sessions is None or sessions.authorized(request.cookies.get(COOKIE)))

    if sessions:

        @app.post("/api/v1/session/login")
        def login(payload: LoginRequest) -> JSONResponse:
            status, token = sessions.login(payload.password)
            if token is None:
                if status == 429:
                    raise Problem(429, "login_rate_limited", "Wait before trying again.")
                raise Problem(401, "invalid_credentials", "Incorrect operator credential.")
            response = JSONResponse(session_payload(True))
            response.set_cookie(
                COOKIE,
                token,
                max_age=SESSION_SECONDS,
                httponly=True,
                secure=True,
                samesite="strict",
            )
            return response

        @app.post("/api/v1/session/logout")
        def logout(request: Request) -> JSONResponse:
            sessions.logout(request.cookies[COOKIE])
            response = JSONResponse(session_payload(False))
            response.delete_cookie(COOKIE, httponly=True, secure=True, samesite="strict")
            return response

    if settings.origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    @app.exception_handler(Problem)
    async def problem_handler(_: Request, error: Problem) -> JSONResponse:
        return _response(error)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        location = ".".join(map(str, first["loc"]))
        return _response(Problem(422, "invalid_request", f"{location}: {first['msg']}"))

    @app.exception_handler(SQLAlchemyError)
    async def database_handler(_: Request, error: SQLAlchemyError) -> JSONResponse:
        LOGGER.warning("Console database request failed (%s)", type(error).__name__)
        return _response(Problem(503, "database_unavailable", "Console database is unavailable."))

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if settings.demo:

        @app.get(PROBE_PATH)
        def deployment_ready() -> dict[str, str]:
            # Railway switches traffic before stopping the incumbent lock holder.
            # The lifespan has already verified schema and evidence.
            return {"status": "ready"}

    @app.get("/api/v1/readiness")
    def readiness() -> dict[str, str]:
        if not store.ready() or not worker_ready.is_set():
            raise Problem(503, "not_ready", "Database migration or dispatcher startup is pending.")
        return {"status": "ready"}

    def effective(payload: RunRequest, request: Request) -> EffectiveScenario:
        try:
            return prepare(payload, request.state.raw)
        except (ValueError, OverflowError, RecursionError) as error:
            raise Problem(422, "invalid_scenario", str(error)) from error

    @app.get("/api/v1/policies")
    def list_policies() -> list[PolicyInfo]:
        return list(policies(settings))

    @app.post("/api/v1/scenarios/validate", response_model_exclude_none=True)
    def validate(payload: RunRequest, request: Request) -> EffectiveScenario:
        return effective(payload, request)

    def enqueue(payload: RunRequest, request: Request, visitor: str | None = None) -> RunInfo:
        scenario = effective(payload, request)
        if not worker_ready.is_set():
            raise Problem(503, "not_ready", "Dispatcher is unavailable.")
        offered = demo_policies if visitor is not None else policies(settings)
        selected = next(policy for policy in offered if policy.name == payload.policy)
        if not selected.available:
            raise Problem(409, "policy_unavailable", selected.reason or "Policy is unavailable.")
        config = selected.configuration
        if payload.policy in ("reference_dqn", "optimized_dqn"):
            config = {**config, "inference_seed": payload.inference_seed}
        try:
            return store.submit(
                payload.policy,
                config,
                scenario.scenario.model_dump(mode="json", exclude_none=True),
                provenance(scenario),
                settings.max_active,
                visitor=visitor,
                cloud=settings.demo,
            )
        except QueueFull as error:
            raise Problem(
                429, "queue_full", "Active run limit reached. Try again later."
            ) from error

        except SubmissionLimited as error:
            message = (
                "Demo submission limit reached. Try again later."
                if visitor is not None
                else "Private history capacity reached."
            )
            raise Problem(429, "submission_limit", message) from error

    @app.post("/api/v1/runs", status_code=202)
    def submit(payload: RunRequest, request: Request) -> RunInfo:
        return enqueue(payload, request)

    @app.get("/api/v1/runs")
    def history(
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    ) -> list[RunInfo]:
        return store.history(limit, offset)

    def find(run_id: UUID, visitor: str | None = None) -> Run:
        row = store.get(run_id, visitor=visitor)
        if row is None:
            raise Problem(404, "run_not_found", "Run was not found.")
        return row

    def detail(row: Run) -> RunDetail:
        return RunDetail(
            run=row.info(),
            scenario=row.scenario,
            policy_configuration=row.configuration,
            provenance=row.provenance,
        )

    def completed(row: Run) -> RunResult:
        if row.result is None:
            raise Problem(409, "result_unavailable", f"Run status is {row.status}.")
        return RunResult(
            run=row.info(),
            scenario=row.scenario,
            provenance=row.provenance,
            **row.result,
        )

    @app.get("/api/v1/runs/{run_id}")
    def status(run_id: UUID) -> RunDetail:
        return detail(find(run_id))

    @app.get("/api/v1/runs/{run_id}/result")
    def result(run_id: UUID) -> RunResult:
        return completed(find(run_id))

    if settings.demo:

        @app.get(f"{DEMO_PATH}/policies")
        def list_demo_policies() -> tuple[PolicyInfo, ...]:
            return demo_policies

        @app.post(f"{DEMO_PATH}/validate", response_model_exclude_none=True)
        def validate_demo(payload: DemoRequest, request: Request) -> EffectiveScenario:
            return effective(payload, request)

        @app.post(f"{DEMO_PATH}/runs", status_code=202)
        def submit_demo(payload: DemoRequest, request: Request, response: Response) -> RunInfo:
            token = request.cookies.get(DEMO_COOKIE)
            digest = visitor_digest(token)
            if digest is None:
                token = secrets.token_urlsafe(32)
                digest = visitor_digest(token)
            assert digest is not None and token is not None
            info = enqueue(payload, request, digest)
            response.set_cookie(
                DEMO_COOKIE,
                token,
                max_age=DEMO_SESSION_SECONDS,
                httponly=True,
                secure=True,
                samesite="strict",
            )
            return info

        def owned(run_id: UUID, request: Request) -> Run:
            digest = visitor_digest(request.cookies.get(DEMO_COOKIE))
            if digest is None:
                raise Problem(404, "run_not_found", "Run was not found.")
            return find(run_id, digest)

        @app.get(f"{DEMO_PATH}/runs/{{run_id}}")
        def demo_status(run_id: UUID, request: Request) -> RunDetail:
            return detail(owned(run_id, request))

        @app.get(f"{DEMO_PATH}/runs/{{run_id}}/result")
        def demo_result(run_id: UUID, request: Request) -> RunResult:
            return completed(owned(run_id, request))

    @app.get("/api/v1/artifacts/benchmark")
    def benchmark_artifact() -> dict:
        if benchmark is None:
            raise Problem(404, "artifact_unavailable", "No validated EP-015 benchmark is loaded.")
        return benchmark

    @app.get("/api/v1/artifacts/training")
    def training_index() -> dict[str, artifacts.ModelIdentity]:
        return models

    @app.get("/api/v1/artifacts/training/{report_id}")
    def training_artifact(report_id: str) -> dict:
        if settings.artifacts is None or report_id not in models:
            raise Problem(404, "artifact_unavailable", "Training report is unavailable.")
        try:
            return artifacts.training(settings.artifacts, models[report_id], pins)
        except ARTIFACT_ERRORS as error:
            raise Problem(
                404, "artifact_unavailable", "Training report failed validation."
            ) from error

    return app
