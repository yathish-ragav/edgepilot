"""Single database-elected dispatcher with a disposable process per simulation."""

import json
import logging
import os
import resource
import signal
import subprocess
import sys
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
from threading import Event
from time import monotonic

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from edgepilot.console.application import execute, runtime_source
from edgepilot.console.config import Checkpoint, Settings
from edgepilot.console.persistence import WORKER_LOCK, Run, Store, now, purge_demo

LOGGER = logging.getLogger(__name__)
DEMO_RESULT_BYTES = 512 * 1024
CLOUD_RECOVERY_WAIT = timedelta(seconds=25)


def _simulate(row: Run, settings: Settings, stop: Event, deadline: float | None) -> dict:
    checkpoint = settings.reference if row.policy == "reference_dqn" else settings.optimized
    payload = json.dumps(
        {
            "scenario": row.scenario,
            "policy": row.policy,
            "configuration": row.configuration,
            "timeout_s": settings.timeout_s,
            "deadline": deadline,
            "source_sha256": row.provenance["simulator_source_sha256"],
            "checkpoint": asdict(checkpoint) if checkpoint else None,
        },
        default=str,
        allow_nan=False,
    )
    with subprocess.Popen(
        [sys.executable, "-m", "edgepilot.console.worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        env={
            **{
                key: value
                for key, value in os.environ.items()
                if key in {"PATH", "LANG", "LC_ALL", "EDGEPILOT_SOURCE_REVISION"}
            },
            **(
                {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
                if settings.demo
                else {}
            ),
        },
    ) as process:
        limit = deadline if deadline is not None else monotonic() + settings.timeout_s
        try:
            while not stop.is_set() and (remaining := limit - monotonic()) > 0:
                try:
                    result, _ = process.communicate(payload, timeout=min(0.2, remaining))
                except subprocess.TimeoutExpired:
                    payload = None
                    continue
                if process.returncode in (-signal.SIGALRM, -signal.SIGXCPU):
                    raise TimeoutError
                if process.returncode:
                    raise ValueError("Execution process failed")
                if row.visitor is not None and len(result.encode("utf-8")) > DEMO_RESULT_BYTES:
                    raise ValueError("Demo result exceeds its storage limit")
                return json.loads(result)
            if stop.is_set():
                raise InterruptedError
            raise TimeoutError
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()


def dispatch(store: Store, settings: Settings, stop: Event, ready: Event) -> None:
    while not stop.is_set():
        try:
            with store.engine.connect() as conn:
                locked = conn.scalar(
                    text("SELECT pg_try_advisory_lock(:key)"), {"key": WORKER_LOCK}
                )
                if locked:
                    try:
                        conn.commit()
                        _consume(Session(bind=conn, expire_on_commit=False), settings, stop, ready)
                    finally:
                        ready.clear()
                        # Closing the physical connection releases the session advisory lock.
                        conn.invalidate()
        except Exception:
            LOGGER.warning("Console dispatcher lost its database session")
        stop.wait(0.5)


def _consume(session: Session, settings: Settings, stop: Event, ready: Event) -> None:
    with session, session.begin():
        if settings.demo:
            # A severed database connection can release the election lock while the
            # old process is still finishing its bounded child execution.
            latest = session.scalar(
                select(Run.started_at)
                .where(Run.status == "running")
                .order_by(Run.started_at.desc().nulls_last())
                .limit(1)
            )
            if latest is not None:
                database_now = session.scalar(select(func.clock_timestamp()))
                remaining = latest + CLOUD_RECOVERY_WAIT - database_now
                if stop.wait(max(0, remaining.total_seconds())):
                    return
        session.execute(
            update(Run)
            .where(Run.status == "running")
            .values(
                status="failed",
                finished_at=now(),
                error={"code": "interrupted", "message": "Dispatcher restarted during execution."},
            )
        )
    ready.set()
    next_cleanup = 0.0
    with session:
        while not stop.is_set():
            claim_started = monotonic()
            with session.begin():
                if settings.demo and monotonic() >= next_cleanup:
                    purge_demo(session)
                    next_cleanup = monotonic() + 60
                row = session.scalar(
                    select(Run)
                    .where(Run.status == "queued")
                    .order_by(Run.created_at, Run.id)
                    .limit(1)
                )
                if row:
                    row.status = "running"
                    row.started_at = (
                        session.scalar(select(func.clock_timestamp())) if settings.demo else now()
                    )
            if row is None:
                stop.wait(0.15)
                continue
            started = monotonic()
            try:
                if settings.demo and monotonic() - claim_started > 2:
                    raise TimeoutError
                # Parent and child share the host's monotonic clock. A delayed
                # child still expires on the original claim's deadline.
                deadline = claim_started + settings.timeout_s if settings.demo else None
                result = _simulate(row, settings, stop, deadline)
            except TimeoutError:
                error = {"code": "timeout", "message": "Simulation exceeded its wall-clock budget."}
            except InterruptedError:
                error = {"code": "interrupted", "message": "Dispatcher stopped during execution."}
            except (OSError, ValueError):
                LOGGER.warning("Simulation failed for run %s", row.id)
                error = {
                    "code": "execution_failed",
                    "message": "Simulator failed. Check scenario and trusted model configuration.",
                }
            else:
                error = None
            with session.begin():
                row.status = "failed" if error else "completed"
                row.finished_at = now()
                row.wall_seconds = monotonic() - started
                row.error = error
                if error is None:
                    row.configuration = result["policy_configuration"]
                    row.provenance = {**row.provenance, "execution_source": result.pop("source")}
                    row.result = result


def main() -> None:
    payload = json.load(sys.stdin)
    # Bound an orphan too if the API process is killed during a run.
    deadline = payload["deadline"]
    if deadline is None:
        signal.alarm(payload["timeout_s"] + 1)
    else:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        signal.setitimer(signal.ITIMER_REAL, remaining)
    resource.setrlimit(resource.RLIMIT_CPU, (payload["timeout_s"] + 1,) * 2)
    config = payload["checkpoint"]
    trusted = Checkpoint(Path(config["path"]), config["sha256"]) if config else None
    source = runtime_source()
    if source["simulator_source_sha256"] != payload["source_sha256"]:
        raise ValueError("Queued simulator source identity has changed")
    result = execute(payload["scenario"], payload["policy"], payload["configuration"], trusted)
    print(json.dumps({**result, "source": source}, allow_nan=False))


if __name__ == "__main__":
    main()
