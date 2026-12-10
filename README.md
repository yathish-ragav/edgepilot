# EdgePilot

**An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks**

[![CI](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB)](pyproject.toml)
[![PyTorch CPU](https://img.shields.io/badge/PyTorch-CPU-EE4C2C)](pyproject.toml)
[![MIT License](https://img.shields.io/badge/license-MIT-6a9)](LICENSE)

EdgePilot studies a joint decision in edge-cloud computing. When a device submits a task, should it compute locally, send the task to an edge node, or offload it to the cloud? How much CPU should the destination reserve? Offloading can reduce compute time while introducing transfer delays. Larger reservations can finish individual tasks sooner while delaying others in the destination queue.

The deterministic simulator puts those trade-offs under experimental control. Run scenarios from the CLI or research console, inspect each decision and its consequences, and compare a masked CPU DQN with four deterministic baselines on shared workloads.

**[Open the live console](https://edgepilot-livid.vercel.app)** · **[Read the EP-015 study](docs/development/ep-015-research-results.md)** · [Documentation](docs/development/project-status.md) · [Quick start](#quick-start) · [Architecture](#architecture) · [DQN](#dqn-and-action-masking) · [Research](#research-evidence) · [Deployment](#deployment-and-security) · [Verification](#verification-and-repository-guide)

## Research console

Start with the bundled recording or submit a seeded preset in **Simulation Lab**. The public deployment accepts preset runs and gives the submitting browser access to its results and JSON export. A trusted local console also supports custom scenario JSON.

| Workspace | What to inspect |
| --- | --- |
| Simulation Lab | Select a workload profile, infrastructure preset, policy and seeds. Inspect submitted, completed and deadline-missed tasks. |
| Infrastructure Explorer | Inspect destinations, directional links and CPU allocations. |
| Task Explorer | Filter task outcomes and inspect upload, queue, compute and download timing. |
| Replay | Animate recorded stage boundaries and inspect task movement and reserved CPU on the virtual timeline. |
| Policy Benchmarks | Compare held-out policies across workload profiles and infrastructure conditions. |
| Training Analytics | Examine frozen learning traces and their model provenance. |
| Energy Analysis | Compare modeled joules by stage or policy and examine normalization by task outcome. |

The screenshots show the final EP-019 production build in local verification with the approved study and bundled replay.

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

For native console development with an existing PostgreSQL instance, migrate the database and start FastAPI and Vite on loopback using the [native startup commands](docs/interfaces/console.md). To compare policies from the CLI, use the seeded research commands in the [research simulator guide](docs/interfaces/research-simulator.md).

## Architecture

![System architecture showing application, decision and safety, execution, and evidence responsibilities](frontend/public/diagrams/system-architecture.svg)

The scenario CLI calls the research application directly. The React console calls FastAPI, which persists jobs in PostgreSQL. An elected dispatcher claims jobs and runs the same simulator in a bounded CPU subprocess. Offline study artifacts feed the evidence views and supply approved inference weights.
The engine advances virtual seconds through discrete events. Accepted phase ordering handles simultaneous outcomes and dispatch. Event priorities and sequence numbers make ties reproducible. The CLI and console delegate to the same policy, safety, and simulation contracts. [System overview](docs/architecture/system-overview.md) · [Virtual time contract](docs/decisions/ADR-001-simulation-model.md)

### Task execution and resource ownership

![Task lifecycle from arrival through local or remote delivery and terminal outcomes](frontend/public/diagrams/execution-lifecycle.svg)

1. An arrival uses an explicit assignment or receives a proposed destination and CPU tier. Safety checks action structure, locality, reachability, and representable timing.
2. A local task joins its device's queue. A remote task uploads across its configured directional link and joins the remote queue after upload completes.
3. Each destination dispatches strict FIFO. An eligible head reserves its full tier or waits. A following task cannot bypass a blocked head. Multiple reservations can coexist within nominal destination capacity.
4. A fixed non-preemptive grant gives compute time in seconds as required cycles divided by allocated cycles per second. Low, Medium and High request 25%, 50% and 75% of nominal destination capacity. Resource management releases each grant exactly once at compute completion.
5. Local compute completion delivers the task. Remote compute releases CPU before starting download, then records delivery. Pending work can expire. In-service work can finish and record a late delivery. Snapshots retain terminal status and deadline outcome separately.

[CPU model](docs/decisions/ADR-002-cpu-resource-model.md) · [FIFO contract](docs/decisions/ADR-003-task-scheduling-policy.md) · [Pipeline design](docs/decisions/ADR-005-task-execution-pipeline.md)

## DQN and action masking

![DQN diagram showing 24 observations, nine mask entries, two hidden layers and nine joint actions](frontend/public/diagrams/dqn-architecture.svg)

The arrival-stepped environment encodes **24 state features** and **9 feasibility mask entries**. The reference and selected EP-015 models take the resulting **33 inputs**, pass them through **two 128-unit hidden layers**, and produce Q-values for **9 joint actions**. The action space crosses Local, Edge and Cloud with Low, Medium and High CPU tiers. Exploration, greedy inference and target selection honor the mask. An all-zero mask routes through the simulator's no-proposal rejection path.

Hard feasibility checks action validity and intrinsic timing. FIFO, current reservations and subsequent arrivals can still make a valid decision late. The learner uses experience replay, a target network, Huber loss, Adam and epsilon-greedy exploration on CPU. The simulation step sums terminal rewards observed before the next decision, including outcomes from earlier arrivals. For delivery, let `r = min(2, delivery latency / deadline budget)`.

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

The frozen study records **21 model fits**, **356,352 arrival steps**, **400 final paired simulations**, **40 shared workloads**, and **12,800 evaluated task instances**. Model selection used validation workloads before final held-out evaluation. The optimized DQN improved on the reference in completion and deadline misses. **Earliest delivery remains the strongest overall comparator.**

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

Each configured upload and download duration is propagation latency plus payload bits divided by that direction’s bandwidth in bits/s. The evaluation uses synthetic virtual infrastructure and static directional links. Virtual latency and makespan describe simulated events. Wall-clock duration measures application execution in its host environment. The study measures policy outcomes under the tested protocol, with DQN convergence and physical energy savings outside its evidence. Absolute joules depend on analytical power assumptions. Idle power, shared-link contention, retransmissions, and physical telemetry are outside the measurement model. Delayed outcomes distribute reward across arrival steps, and the DQN objective omits energy. [Energy methodology](docs/decisions/ADR-012-analytical-energy-accounting.md)

## Deployment and security

![Cloud deployment showing Vercel ingress, the Railway API and worker, private PostgreSQL and pinned artifact provisioning](frontend/public/diagrams/cloud-deployment.svg)

Vercel serves the UI and proxies same-origin API traffic to Railway using a server-only gateway credential. Railway runs the API and dispatcher, reaches PostgreSQL over a private network, and provisions the pinned EP-015 archive at startup. Visitor cookies scope access to individual runs. Operator authentication protects private history and custom submissions. ADR-016 remains Proposed pending provider acceptance. The separately supported Compose profiles are trusted-local HTTP and single-operator loopback HTTPS staging. [Security](SECURITY.md) · [Cloud operations](docs/development/cloud-deployment.md) · [Compose and recovery](docs/development/deployment.md) · [Production acceptance](docs/development/ep-020-release-acceptance.md)

### Technology stack

| Technology | Responsibility |
| --- | --- |
| Python 3.11, uv | Typed simulator and CLI, locked Linux x86-64 dependencies |
| Gymnasium, NumPy, CPU PyTorch | Arrival-stepped environment, state encoding, offline training and checkpoint inference |
| FastAPI, SQLAlchemy, PostgreSQL, Alembic | Versioned API, transactional admission and history, schema migrations |
| React, TypeScript, Vite, Plotly | Research workspace, recorded replay and interactive charts |
| Docker Compose, nginx | Local service topology and loopback TLS staging |
| Vercel, Railway | Public HTTPS ingress and gateway, persistent simulation services |

## Verification and repository guide

CI checks Python locking, Ruff, coverage, PostgreSQL migrations, frontend lint and types, unit tests, production build and browser flows. The clean-wheel check installs locked runtime dependencies into a fresh Python 3.11 environment and compares the legacy CLI export with its recorded SHA-256.

```bash
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest --cov=edgepilot
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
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

## Release history

**v1.0.0** is the first stable research simulation release, pending official publication. It brings together deterministic simulation, offline policy research, and the EP-019 console. Earlier implementation and evaluation milestones are recorded in the project register. [Changelog](CHANGELOG.md) · [v1.0.0 release notes](release/v1.0.0.md) · [Milestone register](docs/development/project-status.md)

## Roadmap

Proposed work starts with hardware adapters and measured Raspberry Pi experiments, then adds telemetry-driven decisions and multi-node orchestration. The deterministic simulator remains independently runnable for regression and policy verification. [Development phases](ROADMAP.md)

## Contributing, license and citation

Use the engineering workflow for focused changes, deterministic regressions and review. The source code is licensed under MIT. Research work should cite the software revision and the EP-015 study where relevant, including the scenario configuration, workload and learner seeds, and model identity. [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE) · [Citation metadata](CITATION.cff)
