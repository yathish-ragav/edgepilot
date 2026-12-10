FROM ghcr.io/astral-sh/uv:0.13.12 AS uv
FROM python:3.11-slim
COPY --from=uv /uv /bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,id=edgepilot-uv,target=/root/.cache/uv uv sync --locked --no-dev --group console --no-install-project
COPY src ./src
COPY alembic.ini ./
COPY migrations ./migrations
COPY release/ep-015-manifest.json ./release/ep-015-manifest.json
COPY scripts/cloud-artifacts.py ./scripts/cloud-artifacts.py
RUN --mount=type=cache,id=edgepilot-uv,target=/root/.cache/uv uv sync --locked --no-dev --group console && useradd --system --uid 10001 console
USER console
CMD ["uvicorn", "edgepilot.console.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log", "--limit-concurrency", "64"]
