"""EdgePilot Console database migrations."""

from alembic import context
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from edgepilot.console.config import database_url
from edgepilot.console.persistence import Base

if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(
        database_url(),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 10,
            "options": "-c lock_timeout=15000 -c statement_timeout=120000",
        },
    )
    with engine.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(613018)"))
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
