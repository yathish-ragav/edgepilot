"""Persist bounded research console runs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_console_runs"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "console_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("policy", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("wall_seconds", sa.Float()),
        sa.Column("scenario", JSONB, nullable=False),
        sa.Column("configuration", JSONB, nullable=False),
        sa.Column("provenance", JSONB, nullable=False),
        sa.Column("result", JSONB),
        sa.Column("error", JSONB),
        sa.CheckConstraint(
            "status in ('queued','running','completed','failed')", name="run_status"
        ),
        sa.CheckConstraint("(status = 'completed') = (result IS NOT NULL)", name="run_result"),
        sa.CheckConstraint("(status = 'failed') = (error IS NOT NULL)", name="run_error"),
    )
    op.create_index("console_runs_history", "console_runs", ["created_at", "id"])
    op.create_index("console_runs_queue", "console_runs", ["status", "created_at", "id"])


def downgrade() -> None:
    op.drop_table("console_runs")
