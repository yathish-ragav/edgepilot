# EdgePilot

**An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks**

[![CI](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB)](pyproject.toml)
[![MIT License](https://img.shields.io/badge/license-MIT-6a9)](LICENSE)

EdgePilot is a reproducible research platform for studying where edge-cloud tasks should execute and how much CPU they should reserve. A deterministic simulator drives a CLI, a CPU-based DQN, four deterministic baselines, and a research console with persistent experiments, virtual-time replay, training analytics, and held-out comparisons.

[Quick start](#quick-start) · [Architecture](#architecture) · [DQN](#dqn-and-action-masking) · [Research](#research-evidence) · [Deployment](#deployment-and-security) · [Verification](#verification-and-repository-guide)

## Research console

The workspace connects each persisted experiment to its inputs, task snapshots and analytical energy accounting. The evidence views display the frozen EP-015 export when the approved files are provisioned.

![EdgePilot overview with EP-015 held-out completion, deadline misses and policy comparisons](docs/images/console-overview.png)

<details>
<summary>View replay of the bundled local, edge and cloud demonstration</summary>

![Virtual-time replay showing recorded task states, infrastructure and a CPU reservation](docs/images/console-replay.png)

</details>

## Quick start

Use Ubuntu x86-64, Git, Python 3.11, and uv. Console containers also require Docker Engine and Docker Compose v2.24.4+.

```bash
git clone https://github.com/yathish-ragav/edgepilot
cd edgepilot
uv sync --locked --all-groups
uv run --no-sync edgepilot --help
uv run --no-sync edgepilot run --scenario configs/scenarios/local-demo.json
uv run --no-sync edgepilot run --scenario configs/scenarios/remote-demo.json
```

The local demo delivers three of four tasks. The remote demo delivers one task each on Local, Edge and Cloud at virtual times 2, 4 and 6.5 seconds. Its cloud task completes after its deadline. The [curated remote demo result](frontend/public/evidence/remote-demo.json) is available from either console profile. [CLI v1 and JSON](docs/interfaces/local-simulator.md) · [Research CLI and JSON v2](docs/interfaces/research-simulator.md)

For a fresh local stack, copy `.env.example` to `.env`, set a generated PostgreSQL password and run:

```bash
docker compose up --build --wait
```

Open `http://127.0.0.1:8080/`. In **Simulation Lab**, submit the bundled Custom JSON demo, then inspect it in **Task Explorer**, **Replay**, or **Experiment History**. Follow the deployment runbook to attach the approved EP-015 exports and enable evidence or local DQN inference. [Console and API reference](docs/interfaces/console.md) · [Deployment and artifact provisioning](docs/development/deployment.md)

## Architecture

```mermaid
flowchart LR
    CLI[Scenario and research CLI] --> Inputs[Scenario decoder and workload generator]
    UI[React research console] --> API[FastAPI v1 adapter]
    API --> Inputs
    API <--> DB[(PostgreSQL experiment history)]
    DB <--> Worker[Single elected dispatcher]
    Worker --> Engine[Deterministic event engine]
    Inputs --> Engine
    Engine <--> Decision[Arrival decision and safety validation]
    Baselines[Explicit and baseline proposals] --> Decision
    DQN[Gymnasium adapter and CPU DQN] <--> Decision
    Engine --> Net[Directional static links]
    Engine --> FIFO[Per-destination FIFO scheduler]
    FIFO --> CPU[CPU reservation manager]
    Engine --> Evidence[Snapshots, metrics and analytical energy]
    Evidence --> Worker
    Evidence --> CLI
    Artifact[Verified offline study and weights] --> API
    Artifact --> Worker
```

The engine advances virtual seconds through discrete events. Accepted phase ordering handles simultaneous outcomes and dispatch. Event priorities and sequence numbers make ties reproducible. The CLI and console delegate to the same policy, safety, and simulation contracts. [System overview](docs/architecture/system-overview.md) · [Virtual time contract](docs/decisions/ADR-001-simulation-model.md)

### Task execution and resource ownership

1. An arrival uses an explicit assignment or receives a proposed destination and CPU tier. Safety checks action structure, locality, reachability, and representable timing.
2. A local task joins its device's queue. A remote task uploads across its configured directional link and joins the remote queue after upload completes.
3. Each destination dispatches strict FIFO. An eligible head reserves its full tier or waits. A following task cannot bypass a blocked head. Multiple reservations can coexist within nominal destination capacity.
4. A fixed non-preemptive grant gives compute time in seconds as required cycles divided by allocated cycles per second. Low, Medium and High request 25%, 50% and 75% of nominal destination capacity. Resource management releases each grant exactly once at compute completion.
5. Local compute completion delivers the task. Remote compute releases CPU before starting download, then records delivery. Pending work can expire. In-service work can finish and record a late delivery. Snapshots retain terminal status and deadline outcome separately.

[CPU model](docs/decisions/ADR-002-cpu-resource-model.md) · [FIFO contract](docs/decisions/ADR-003-task-scheduling-policy.md) · [Pipeline design](docs/decisions/ADR-005-task-execution-pipeline.md)

## DQN and action masking

The arrival-stepped environment encodes **24 state features** and **9 feasibility mask entries**. The network takes the resulting **33 inputs**, passes them through **two 128-unit hidden layers**, and produces Q-values for **9 joint actions**. The action space crosses Local, Edge and Cloud with Low, Medium and High CPU tiers. Exploration, greedy inference and target selection honor the mask. An all-zero mask routes through the simulator's no-proposal rejection path.

The learner uses experience replay, a target network, Huber loss, Adam and epsilon-greedy exploration on CPU. The simulation step sums terminal rewards observed before the next decision, including outcomes from earlier arrivals. For delivery, let `r = min(2, delivery latency / deadline budget)`.

| Outcome | Default reward |
| --- | --- |
| On-time delivery | `2 - 0.5 * r` |
| Late delivery | `0.5 - 0.5 * r` |
| Expiry or rejection | `-1` |

Training is offline through the CLI. Inference through the console consumes server-approved weights. [Observation and action space](docs/decisions/ADR-004-rl-observation-action-space.md) · [Reward](docs/decisions/ADR-010-rl-environment-reward.md) · [Training and evaluation](docs/decisions/ADR-011-dqn-training-evaluation.md)

## Research evidence

Experiments pair generated workloads across all compared policies, using compute-heavy, communication-heavy, latency-sensitive and mixed profiles under balanced and constrained infrastructure. Fixed-destination baselines use Medium CPU. Earliest-delivery and DQN can choose tiers. Recorded seed, scenario, revision, policy configuration and checkpoint identity support reproducibility. Completion uses submitted tasks. Deadline misses count expiry and late delivery among deadline-applicable tasks.

| Study | Design | Selected comparison |
| --- | --- | --- |
| [EP-013 baseline matrix](docs/development/ep-013-baseline-results.md) | 96 simulations, 24 paired 48-task workloads | Earliest-delivery completed 1,129 of 1,152 tasks and missed 205 deadlines. Fixed baselines completed 687–844 tasks. |
| [EP-014 first DQN](docs/development/ep-014-dqn-results.md) | 80 held-out simulations, 16 paired 32-task workloads, one trained seed | DQN completed 89.45% and missed 21.88%. Earliest-delivery completed 98.05% and missed 15.23%. |
| [EP-015 model selection and energy](docs/development/ep-015-research-results.md) | 400 held-out simulations, 40 paired 32-task workloads, three learner seeds | Lower learning rate won validation. The selected DQN led the reference on final completion and deadline misses. Earliest-delivery led both. |

### EP-015 held-out comparison

Values are workload-seed block means. The accompanying study reports sample variability across five blocks and separate variation across learner seeds. Latency covers delivered tasks, and each policy may deliver a different subset.

| Policy | Completion | Deadline misses | Mean latency | Mean run P95 |
| --- | ---: | ---: | ---: | ---: |
| Local-only | 71.80% | 56.48% | 6.651 s | 11.728 s |
| Edge-only | 63.59% | 52.34% | 5.278 s | 7.672 s |
| Cloud-only | 75.78% | 38.13% | 3.940 s | 5.920 s |
| Earliest-delivery | **98.83%** | **14.61%** | **2.467 s** | **4.131 s** |
| Reference DQN | 86.93% | 26.61% | 3.134 s | 5.609 s |
| Optimized DQN | 89.51% | 23.75% | 3.071 s | 5.442 s |

### Analytical energy and limitations

Energy is the sum of configured stage power in watts multiplied by observed active-stage duration in virtual seconds. The model accounts for local and remote compute, mobile upload and download, and active work spent before expiry. It reports device and total joules plus energy per submitted, completed and on-time task.

The evaluation represents synthetic virtual infrastructure and static directional links. Absolute joules depend on analytical power assumptions. Idle power, shared-link contention, retransmissions, and physical telemetry are outside the measurement model. Delayed outcomes distribute reward across arrival steps, and the DQN objective omits energy. [Energy methodology](docs/decisions/ADR-012-analytical-energy-accounting.md)

## Deployment and security

```mermaid
flowchart LR
    Browser[Browser] --> Nginx["nginx · loopback HTTP or staged HTTPS"]
    Nginx --> API["FastAPI · private port"]
    API --> Worker["Serial dispatcher and time-bounded job"]
    API --> DB[("PostgreSQL · private storage network")]
    Migration[Alembic migration job] --> DB
    Mount["Pinned EP-015 inventory · read-only"] --> API
    Mount --> Worker
```

Trusted-local mode assumes a trusted workstation. Hosted mode permits public access to approved evidence and requires a single operator session for submissions and experiment history. The candidate uses secure cookies, exact-origin checks on writes, ingress and queue limits, and separate operator-managed PostgreSQL storage. The simulation subprocess provides an execution time boundary and shares the API container security context. The hosted candidate remains loopback-bound. [Security](SECURITY.md) · [Deployment, backup and retention](docs/development/deployment.md) · [Accepted hosted ADR · loopback scope](docs/decisions/ADR-015-hosted-security.md)

## Verification and repository guide

CI checks Python locking, Ruff, coverage, PostgreSQL migrations, frontend lint and types, unit tests, production build and browser flows. The clean-wheel check installs locked runtime dependencies into a fresh Python 3.11 environment and compares the legacy CLI export with its recorded SHA-256.

```bash
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest --cov=edgepilot
npm --prefix frontend ci
npm --prefix frontend test
bash scripts/verify-wheel.sh
```

| Path | Responsibility |
| --- | --- |
| `src/edgepilot/domain`, `simulation` | Models, invariants, virtual time and execution |
| `src/edgepilot/scheduling`, `resource_management`, `networking` | FIFO, CPU accounting and directional links |
| `src/edgepilot/baselines`, `rl`, `safety`, `evaluation` | Policy proposals, validation, training and experiment metrics |
| `src/edgepilot/console`, `interfaces`, `frontend` | HTTP, persistence, CLI and research workspace |
| `tests`, `configs`, `deploy`, `release`, `docs` | Verification, scenarios, deployment, artifact inventory and decisions |

[Project status](docs/development/project-status.md) · [Engineering workflow](docs/development/workflow.md) · [Decision records](docs/decisions/) · [Changelog](CHANGELOG.md)

## Roadmap and license

The owner accepted EP-017 and ADR-015 within the verified single-operator HTTPS loopback scope and approved local preparation of the eleven-file EP-015 inventory. v1.0.0 remains a release candidate pending merge and separately authorized publication. Opening public ingress requires host-specific verification and separate approval. Future work includes real-time telemetry, dynamic networking, improved reinforcement learning policies, and physical edge-cloud orchestration with hardware validation.

Released under the [MIT License](LICENSE).
