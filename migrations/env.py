"""EdgePilot Console database migrations."""

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from edgepilot.console.config import database_url
from edgepilot.console.persistence import Base

if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(database_url(), poolclass=NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
