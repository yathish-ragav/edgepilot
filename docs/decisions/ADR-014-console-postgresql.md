# ADR-014 · Console experiment persistence

**Status** — Accepted by the project owner within the verified EP-016 trusted-local, single-API, single-operator scope.

## Context

A submitted experiment needs a durable lifecycle, reproducible inputs and evidence, and predictable failure behavior for timeouts or restarts.

## Decision

Use PostgreSQL with SQLAlchemy, psycopg 3 and a versioned Alembic migration. A run has a UUID, timestamps, state, wall-clock execution duration, policy identity, effective v2 scenario, versioned result, provenance, and an optional structured failure. Store fixed lookup fields relationally and the research documents in JSONB. Index chronological history and ascending queue claims. Database constraints enforce terminal result and error presence.

The API starts with an explicit migration step. Submit capacity is checked in the same transaction as insertion under a transaction advisory lock. The separate session advisory lock pins one dispatcher's database connection. It persists the FIFO claim before running work, then commits result and terminal state together. On becoming dispatcher, mark previously running jobs interrupted and retain queued jobs for processing. Timeouts and execution errors become terminal failures. Subsequent submissions are new experiments with new IDs.

## Alternatives and consequences

An in-memory queue would lose accepted experiments during a restart. A standalone broker would add a second durability boundary. SQLite would simplify initial setup but would exercise different lock and recovery behavior from the selected local integration stack. PostgreSQL adds migrations, credentials and backups. SQLAlchemy and Alembic are MIT-licensed, and psycopg is LGPL-licensed. The psycopg binary extra simplifies installation and brings a bundled libpq that needs dependency maintenance.

The supported deployment uses one API service per database. PostgreSQL persists the runs independently of the frontend and API container. A single JSON result is returned on demand. Artifacts stay operator-managed outside PostgreSQL. Operators own retention and backups for the local database volume. Multi-API deployment, public security, backup and restore, and retention are outside the verified EP-016 scope.

## Validation

Run the initial migration against PostgreSQL and inspect schema drift with Alembic. Exercise committed results across application restart, interrupted claims, queued recovery, queue capacity, and failure with no partial result.
