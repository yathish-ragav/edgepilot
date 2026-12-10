"""Transactional PostgreSQL run storage."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    String,
    create_engine,
    delete,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from edgepilot.console.schemas import RunInfo

SCHEMA_REVISION = "0002_demo_ownership"
WORKER_LOCK = 613016
SUBMISSION_LOCK = 613017
DEMO_HOURLY = 24
VISITOR_HOURLY = 3
DEMO_RETENTION = timedelta(hours=24)
CLOUD_PRIVATE_LIMIT = 500


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "console_runs"
    __table_args__ = (
        CheckConstraint("status in ('queued','running','completed','failed')", name="run_status"),
        CheckConstraint("(status = 'completed') = (result IS NOT NULL)", name="run_result"),
        CheckConstraint("(status = 'failed') = (error IS NOT NULL)", name="run_error"),
        Index("console_runs_history", "created_at", "id"),
        Index("console_runs_queue", "status", "created_at", "id"),
        Index("console_runs_visitor_created", "visitor", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    visitor: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12))
    policy: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    wall_seconds: Mapped[float | None]
    scenario: Mapped[dict] = mapped_column(JSONB)
    configuration: Mapped[dict] = mapped_column(JSONB)
    provenance: Mapped[dict] = mapped_column(JSONB)
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))

    def info(self) -> RunInfo:
        return RunInfo.model_validate(self, from_attributes=True)


class QueueFull(Exception):
    pass


class SubmissionLimited(Exception):
    pass


def purge_demo(session: Session) -> None:
    session.execute(
        delete(Run).where(
            Run.visitor.is_not(None),
            Run.created_at <= now() - DEMO_RETENTION,
            Run.status != "running",
        )
    )


class Store:
    def __init__(self, url: URL) -> None:
        self.engine = create_engine(
            url,
            hide_parameters=True,
            pool_pre_ping=True,
            pool_size=6,
            max_overflow=2,
            pool_timeout=3,
            connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000"},
        )
        self.session = sessionmaker(self.engine, expire_on_commit=False)

    def ready(self) -> bool:
        with self.engine.connect() as conn:
            return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
                SCHEMA_REVISION
            )

    def submit(
        self,
        policy: str,
        configuration: dict,
        scenario: dict,
        provenance: dict,
        maximum: int,
        *,
        visitor: str | None = None,
        cloud: bool = False,
    ) -> RunInfo:
        with self.session.begin() as session:
            session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SUBMISSION_LOCK})
            count = select(func.count()).select_from(Run)
            inflight = Run.status.in_(("queued", "running"))
            active = session.scalar(count.where(inflight))
            if visitor is not None:
                recent = count.where(Run.created_at > now() - timedelta(hours=1))
                if (
                    session.scalar(recent.where(Run.visitor.is_not(None))) >= DEMO_HOURLY
                    or session.scalar(recent.where(Run.visitor == visitor)) >= VISITOR_HOURLY
                    or session.scalar(count.where(inflight, Run.visitor == visitor))
                ):
                    raise SubmissionLimited
            elif (
                cloud and session.scalar(count.where(Run.visitor.is_(None))) >= CLOUD_PRIVATE_LIMIT
            ):
                raise SubmissionLimited
            if active >= maximum:
                raise QueueFull
            row = Run(
                status="queued",
                visitor=visitor,
                policy=policy,
                configuration=configuration,
                scenario=scenario,
                provenance=provenance,
            )
            session.add(row)
            session.flush()
            return row.info()

    def history(self, limit: int, offset: int) -> list[RunInfo]:
        with self.session() as session:
            rows = session.scalars(
                select(Run)
                .where(Run.visitor.is_(None))
                .order_by(Run.created_at.desc(), Run.id.desc())
                .limit(limit)
                .offset(offset)
            )
            return [row.info() for row in rows]

    def get(self, run_id: UUID, *, visitor: str | None = None) -> Run | None:
        with self.session() as session:
            query = select(Run).where(Run.id == run_id, Run.visitor == visitor)
            if visitor is not None:
                query = query.where(Run.created_at > now() - DEMO_RETENTION)
            return session.scalar(query)
