"""Add private-by-default visitor ownership to console runs."""

import sqlalchemy as sa
from alembic import op

revision = "0002_demo_ownership"
down_revision = "0001_console_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("console_runs", sa.Column("visitor", sa.String(64), nullable=True))
    op.create_index("console_runs_visitor_created", "console_runs", ["visitor", "created_at"])


def downgrade() -> None:
    # Dropping ownership must never promote visitor runs into private history.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM console_runs WHERE visitor IS NOT NULL) THEN
                RAISE EXCEPTION 'Archive and remove visitor rows before dropping ownership';
            END IF;
        END $$
    """)
    op.drop_index("console_runs_visitor_created", table_name="console_runs")
    op.drop_column("console_runs", "visitor")
