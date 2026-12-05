"""Operator configuration for the local console."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.engine import URL, make_url

from edgepilot.console.security import HostedSecurity


def database_url() -> URL:
    configured = os.getenv("EDGEPILOT_DATABASE_URL")
    url = (
        make_url(configured)
        if configured
        else URL.create(
            "postgresql+psycopg",
            username=os.getenv("POSTGRES_USER", "edgepilot"),
            password=os.getenv("POSTGRES_PASSWORD"),
            host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            database=os.getenv("POSTGRES_DB", "edgepilot"),
        )
    )
    if configured and url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise ValueError("Expected a postgresql+psycopg database URL")
    return url


@dataclass(frozen=True, slots=True)
class Checkpoint:
    path: Path
    sha256: str


def checkpoint(name: str) -> Checkpoint | None:
    path = os.getenv(f"EDGEPILOT_{name}_CHECKPOINT")
    digest = os.getenv(f"EDGEPILOT_{name}_SHA256")
    if not path and not digest:
        return None
    if not path or not digest or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError(f"Configure both {name} checkpoint path and lowercase SHA-256")
    return Checkpoint(Path(path), digest)


@dataclass(frozen=True, slots=True)
class Settings:
    database: URL = field(default_factory=database_url)
    timeout_s: int = 30
    max_active: int = 8
    artifacts: Path | None = None
    reference: Checkpoint | None = None
    optimized: Checkpoint | None = None
    origins: tuple[str, ...] = ()
    mode: str = "trusted-local"
    security: HostedSecurity | None = None
    manifest_sha256: str | None = None
    gateway_secret: str | None = field(default=None, repr=False)

    @property
    def demo(self) -> bool:
        return self.gateway_secret is not None

    def __post_init__(self) -> None:
        if self.mode not in {"trusted-local", "hosted"}:
            raise ValueError("Unknown deployment mode")
        if self.mode == "hosted" and (self.security is None or self.origins):
            raise ValueError("Hosted mode requires operator authentication and same-origin access")
        if self.mode == "hosted" and not self.database.password:
            raise ValueError("Hosted mode requires a database credential")
        if self.demo and (
            self.mode != "hosted"
            or not re.fullmatch("[a-f0-9]{64}", self.gateway_secret or "")
            or not self.artifacts
            or not self.manifest_sha256
            or self.timeout_s > 20
            or self.max_active > 4
        ):
            raise ValueError(
                "Cloud demo requires the hosted gateway, pinned evidence and bounded execution"
            )
        if self.manifest_sha256 and not re.fullmatch("[a-f0-9]{64}", self.manifest_sha256):
            raise ValueError("Expected a lowercase SHA-256 manifest pin")
        if not 1 <= self.timeout_s <= 120 or not 1 <= self.max_active <= 32:
            raise ValueError("Expected timeout 1–120 seconds and active capacity 1–32")
        if self.reference and self.optimized and self.reference.sha256 == self.optimized.sha256:
            raise ValueError("Reference and optimized checkpoints require distinct identities")
        if any(not origin.startswith(("http://", "https://")) for origin in self.origins):
            raise ValueError("CORS requires explicit HTTP(S) origins")

    @classmethod
    def from_env(cls) -> "Settings":
        artifacts = os.getenv("EDGEPILOT_ARTIFACT_DIR")
        mode = os.getenv("EDGEPILOT_MODE", "trusted-local")
        return cls(
            mode=mode,
            gateway_secret=os.getenv("EDGEPILOT_GATEWAY_SECRET"),
            security=HostedSecurity(
                os.getenv("EDGEPILOT_PUBLIC_ORIGIN", ""),
                os.getenv("EDGEPILOT_OPERATOR_VERIFIER", ""),
            )
            if mode == "hosted"
            else None,
            manifest_sha256=os.getenv("EDGEPILOT_MANIFEST_SHA256") or None,
            timeout_s=int(os.getenv("EDGEPILOT_TIMEOUT_S", "30")),
            max_active=int(os.getenv("EDGEPILOT_MAX_ACTIVE", "8")),
            artifacts=Path(artifacts) if artifacts else None,
            reference=checkpoint("REFERENCE"),
            optimized=checkpoint("OPTIMIZED"),
            origins=tuple(filter(None, os.getenv("EDGEPILOT_CORS_ORIGINS", "").split(","))),
        )
