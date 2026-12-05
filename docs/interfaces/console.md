# EdgePilot Console

The console is a research workspace for v2 scenarios. Its routes retain run history, metrics, snapshots, effective network and CPU topology, policy details, and provenance in PostgreSQL. All task stage times are in virtual seconds. The run lifecycle timestamps and duration describe wall time. The optional EP-015 reports are frozen offline evidence.

## Start with Docker Compose

Requirements are Linux x86-64, Docker Engine, and Docker Compose. From the repository root:

```sh
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
fi
docker compose up --build --wait
```

Open <http://127.0.0.1:8080>. Choose **Simulation Lab → Custom JSON** and submit the included three-destination example. **Task Explorer** shows the stored snapshots, and **Experiment history** reopens them after API or stack restart. Change ports through `EDGEPILOT_CONSOLE_PORT`. `docker compose down` preserves the database volume. Preserve the original password in `.env` for that volume.

The database health check gates Alembic. The API starts after migration, and the web proxy starts when the database revision and dispatcher are ready. Compose publishes the web proxy on IPv4 loopback only. The API and PostgreSQL have no published host ports. The browser uses the same-origin proxy, and direct API CORS is disabled by default.

Trusted-local mode assumes the operator trusts the local machine and users. Hosted mode enables server-side operator authorization, same-origin writes, and pinned research artifacts. Keep both candidate profiles loopback-only. See the [deployment runbook](../development/deployment.md) and [security guide](../../SECURITY.md).

## Run with native processes

Use Python 3.11 with uv, Node 22.12+, and an accessible UTF-8 PostgreSQL database. The database role needs schema migration permission. Set `EDGEPILOT_DATABASE_URL` using a secret store or a private environment, in the form `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DB`. URL-encode credentials when using a URL. Alternatively set individual `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_DB`, and `POSTGRES_PASSWORD` values.

```sh
uv sync --locked --all-groups
uv run --no-sync alembic upgrade head
uv run --no-sync uvicorn edgepilot.console.api:create_app --factory --host 127.0.0.1 --port 8000
```

In a second terminal:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev -- --host 127.0.0.1
```

Open <http://127.0.0.1:5173>. Set `EDGEPILOT_API_PROXY` for a different API address. For the native production build, use `npm --prefix frontend run build` and serve `frontend/dist` with a same-origin `/api/` proxy. Review `deploy/nginx.conf` for the Compose example.

## API v1

| Method and route | Behavior |
| --- | --- |
| `GET /api/v1/health` | API liveness |
| `GET /api/v1/readiness` | Migrated database and dispatcher readiness |
| `GET /api/v1/session` | Deployment mode and current operator access |
| `POST /api/v1/session/login` | Hosted operator password exchange for a secure session cookie |
| `POST /api/v1/session/logout` | Revoke and clear the hosted operator cookie |
| `GET /api/v1/policies` | Explicit, four baseline and two DQN policy identities, config and availability |
| `POST /api/v1/scenarios/validate` | Validate a bounded submission and return the effective v2 scenario and optional generator parameters |
| `POST /api/v1/runs` | Persist a queued experiment, returning HTTP 202 and its UUID |
| `GET /api/v1/runs?limit=25&offset=0` | Reverse chronological paginated experiment history |
| `GET /api/v1/runs/{id}` | Status, effective scenario, policy configuration and provenance |
| `GET /api/v1/runs/{id}/result` | Console result v1 with embedded simulation result v2 and modeled energy |
| `GET /api/v1/artifacts/benchmark` | Frozen EP-015 workload-block summaries, condition breakdown, power and digest lineage |
| `GET /api/v1/artifacts/training` | Allowlisted reference and optimized training report IDs |
| `GET /api/v1/artifacts/training/{report_id}` | Recorded reward, mean loss, epsilon, optional before/after validation samples, configuration and model identity |

In the loopback hosted profile, health, readiness, session status and approved artifact reads are public. Policy inventory, validation, submission, run history, and results require the operator cookie. Writes require the configured HTTPS Origin. In trusted-local mode FastAPI generates OpenAPI at `/openapi.json` on the direct API endpoint. Scenario and run POST routes accept `{"policy":"earliest-delivery","source":{"workload":"mixed","conditions":"balanced","seed":17,"task_count":32}}`. The `source` can also be a complete [research scenario v2](research-simulator.md). Use assigned tasks with the `explicit` policy. Supply unassigned tasks for baselines and DQNs. DQN requests can set `inference_seed`; model selection remains operator-controlled.

Application errors use `{"error":{"code":"…","message":"…"}}`. Invalid scenarios return 422, unavailable runs or artifacts 404, unfinished or failed results and unconfigured DQN submissions 409, full queue 429, and unavailable persistence or dispatch 503. The nginx proxy can independently reject ingress over 256 KiB.

## Cloud demonstration

The [cloud candidate](../decisions/ADR-016-cloud-demo.md) adds `demo: true` to the session response. Browser requests go to the canonical frontend origin through its server-side gateway. The Railway deployment probe confirms startup checks. Application readiness also requires dispatcher ownership.

| Demo route | Purpose |
| --- | --- |
| `GET /api/v1/demo/policies` | List the four baselines and two verified DQN policies. |
| `POST /api/v1/demo/validate` | Validate a seeded generator request with 1–32 tasks and return its effective scenario. |
| `POST /api/v1/demo/runs` | Admit a generated experiment and issue or renew the visitor cookie. |
| `GET /api/v1/demo/runs/{id}` | Read the visitor-owned run status and effective scenario. |
| `GET /api/v1/demo/runs/{id}/result` | Read the visitor-owned result with simulation and energy evidence. |

Demo submissions use the generator shape from the operator interface. Each demo result is available in the submitting browser for 24 hours, and a response without matching visitor ownership returns 404. Demo history is accessed by run link. Operator history remains a private collection. Migration `0002_demo_ownership` adds a nullable visitor digest to runs. Existing rows stay private. See the [cloud deployment runbook](../development/cloud-deployment.md) for quota, artifact and provider settings.

## Execution and database lifecycle

Each request is limited to 256 KiB, 256 tasks, 16 destinations and 64 links. Set the combined queued and running capacity with `EDGEPILOT_MAX_ACTIVE` (default 8, range 1–32). The supported single API process runs one simulation at a time, FIFO. Set `EDGEPILOT_TIMEOUT_S` (default 30, range 1–120) for wall-clock simulation subprocess execution, including import and checkpoint loading. Timeout, failure, and interruption end the run with a structured reason. A restart preserves queued jobs and committed results, marks orphaned running jobs interrupted, and keeps their inputs available for inspection. Submit again to retry an unsuccessful experiment.

Alembic revision `0001_console_runs` creates `console_runs` with UUID identity, state, policy, lifecycle timestamps, wall duration, and JSONB documents for effective scenario, policy configuration, provenance, result and error. History and claims use indexed chronological keys. Run records retain the research source digest, the Git revision and dirty state when available, Python version, generator seed and configuration, and schema versions. For a container without Git, optionally set `EDGEPILOT_SOURCE_REVISION` at startup and supply the corresponding code revision. The digest is computed from the source, and the container dirty state is unknown. A queued run fails if the executing source digest differs from the submission digest.

## Read the EP-015 exports

Generate or copy the complete trusted EP-015 output directory using the [existing offline study commands](../development/ep-015-research-results.md). With the default Compose mount, place `protocol.json`, `selection.json`, `final.json`, and the selected/reference training reports under `results/ep-015/`. For a different host root containing an `ep-015/` subdirectory, set `EDGEPILOT_HOST_ARTIFACT_DIR`. Native API startup uses `EDGEPILOT_ARTIFACT_DIR=results/ep-015`. Restart the API to refresh the benchmark. Mount only operator-trusted exports and keep raw outputs ignored by Git.

The startup reader checks schema versions, report sizes, protocol and selection SHA-256 lineage, the expected number of runs, and the reference and selected learner identities. Training access checks the requested ID against the frozen model set and compares the report identity against selection. This verifies internal consistency of trusted local exports. The recorded digest fingerprints the bytes served as evidence. The console does not independently reproduce the held-out study during import.

To enable inference, configure `EDGEPILOT_REFERENCE_CHECKPOINT` and `EDGEPILOT_REFERENCE_SHA256`, or their `OPTIMIZED` counterparts. Use the digest from the corresponding candidate and learner seed in `selection.json` after verifying it against your trusted weights. In Compose, use paths under `/research/ep-015/`. The console never serves checkpoint bytes or runs training. Reference and optimized inference remain distinct from the study’s aggregate series, which summarize multiple learner seeds. Rely on the stored checkpoint hash and learner seed when comparing an individual console run.

Energy is synthetic evaluation-only active-stage accounting. The comparison preserves submitted tasks for completion rates, deadline-applicable tasks for misses, and completed tasks for delivery latency. Fixed destinations use Medium CPU while earliest delivery and DQN can choose tiers. Earliest delivery led the overall EP-015 study on completion and deadline misses. See the [study methodology and results](../development/ep-015-research-results.md) for the frozen split, populations, and limitations.

## Verification

Point `EDGEPILOT_TEST_DATABASE_URL` at a disposable migrated database to run the PostgreSQL coverage tests. Set `EDGEPILOT_TEST_ARTIFACT_DIR` for optional real research artifact and inference tests. For browser checks, start the API and web app and run:

```sh
npm --prefix frontend exec -- playwright install chromium
CONSOLE_E2E_URL=http://127.0.0.1:5173 npm --prefix frontend run e2e
```

Set `CONSOLE_E2E_ARTIFACTS=1` to exercise the actual EP-015 views. Set `CONSOLE_CHROMIUM_PATH` if using an existing Chromium or Chrome installation. The browser suite writes screenshots under `frontend/test-results/`.

## Product experience verification

The console uses shared graphite tokens and locally bundled Inter Variable. Lucide supplies interface icons, Plotly supplies scientific plots, and the topology uses native node buttons with a read-only graph. History filters act on the visible page of persisted runs. Use the run inspector to export a completed result as JSON.

Set `CONSOLE_VISUAL_DIR="$PWD/artifacts/ep-016-final/screens"` while running the browser suite against the Compose instance with EP-015 artifacts loaded. The visual suite captures all eleven pages at 1440, 1920 and 390 pixels. It checks document overflow, rendered charts, persisted results, mobile navigation, and page errors.

The overview defaults to the validated EP-015 comparison when the study is available. Differences between optimized and reference DQN rates are shown in percentage points. Experiment previews and JSON exports use persisted run endpoints. Infrastructure utilization is derived by the simulator over the recorded run, and Task Explorer can switch from a shared run axis to an axis focused on the selected task.

Policy error bars are sample standard deviations over workload seed blocks. Training preserves the recorded series and overlays a trailing 20-episode average of available observations. The energy trade-off pairs each policy’s published completion mean with its mean modeled active-stage joules per workload.

For the EP-016C browser captures, set `CONSOLE_VISUAL_DIR="$PWD/artifacts/ep-016c"`. With a separate empty artifact mount, set `CONSOLE_E2E_MISSING_ARTIFACTS=1` and pass `--grep "reports real missing artifacts"` to Playwright.

### Consolidated black research workspace candidate

The overview presents live API-projected EP-015 study metrics, a policy scorecard, recorded run outcomes, allocation tiers and resource utilization. The separate research archive transcribes EP-013, EP-014 and EP-015 published report values and explicitly distinguishes their different protocols from live API results. The architecture view exposes logical system layers and the repository's 14 ADRs without altering their statuses. The workload matrix is generated from the existing validated condition summaries. Replay reconstructs recorded task-stage boundaries and is not a complete event trace or physical telemetry.

When no run is selected, run-oriented views look for a completed experiment among the four latest submissions. Use Experiment History to select older runs. See the [project status](../development/project-status.md#ep-016-consolidated-presentation-candidate) for verification of the locked production build and Compose deployment.
