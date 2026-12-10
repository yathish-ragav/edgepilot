<p align="center">
  <img src="frontend/public/edgepilot.svg" width="56" height="56" alt="">
</p>
<h1 align="center">EdgePilot</h1>
<p align="center"><strong>A reproducible simulator for edge–cloud task offloading and CPU allocation.</strong></p>
<p align="center">
  <a href="https://edgepilot-livid.vercel.app"><strong>Live console</strong></a>
  &nbsp;·&nbsp; <a href="#documentation">Documentation</a>
  &nbsp;·&nbsp; <a href="release/v1.0.0.md">v1.0.0 notes</a>
</p>
<p align="center">
  <a href="https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml"><img src="https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI on main"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11-416a8b" alt="Python 3.11"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-61745c" alt="MIT license"></a>
</p>

[![EdgePilot Overview showing simulation and replay entry points, a device-to-edge/cloud sketch, and held-out policy metrics](docs/images/console-overview.png)](https://edgepilot-livid.vercel.app/workspace#overview)

*Academic project — An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks.*

[Quick start](#quick-start) · [Architecture](#system-architecture) · [Research results](#held-out-research-results) · [Roadmap](#release-and-roadmap)

## Where should a task run?

A device can execute a task locally, send it to an edge node, or offload it to the cloud. A faster processor may cost more time in transit or in a destination queue. A larger CPU reservation can shorten one task’s compute time while delaying the next task. EdgePilot makes both decisions observable under repeatable workloads and compares learned policies with deterministic baselines.

- **Run an experiment.** In Simulation Lab, choose a workload, infrastructure preset, policy and seeds. The live console supports bounded preset runs and browser-owned JSON export. The local console also accepts custom scenario JSON.
- **Trace the outcome.** Inspect links and CPU allocations in Infrastructure Explorer, examine deadlines and stage timings in Task Explorer, or scrub through Replay to see when tasks move and capacity is released.
- **Compare policies.** Policy Benchmarks shows results on shared held-out workloads. Training Analytics shows archived reward, loss and exploration traces. Energy Analysis attributes modeled joules to active stages.

## Quick start

### Run from the CLI

Use Linux x86-64, Git, Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
git clone https://github.com/yathish-ragav/edgepilot.git
cd edgepilot
uv sync --locked --all-groups
uv run --no-sync edgepilot run --scenario configs/scenarios/remote-demo.json
```

The bundled scenario delivers three tasks, one each at the simulated local, edge and cloud destinations. Delivery occurs at virtual times **2 s, 4 s and 6.5 s**. The cloud delivery misses its deadline. See the [scenario](configs/scenarios/remote-demo.json) and its [recorded result](frontend/public/evidence/remote-demo.json).

### Run the console locally

With Docker Engine and Docker Compose v2.24.4+, copy `.env.example` to a new `.env` and set a generated PostgreSQL password. From the repository root, run:

```sh
docker compose up --build --wait
```

Open [localhost:8080](http://127.0.0.1:8080/) and select **Simulation Lab → Custom JSON** to run the bundled example. Native startup, optional pinned study provisioning, and the loopback HTTPS profile are covered in the [console guide](docs/interfaces/console.md) and [deployment runbook](docs/development/deployment.md).

## System architecture

The CLI runs scenarios directly. The React console submits experiments through FastAPI. A dispatcher claims persisted jobs and runs the same simulation in a bounded subprocess. Both paths use the same execution and measurement contracts.

```mermaid
flowchart TD
    UI["React console"] --> App["FastAPI and dispatcher"]
    App <-->|"Jobs and results"| DB[("PostgreSQL")]
    App -->|"Worker"| Run["Deterministic simulator"]
    CLI["Scenario CLI"] --> Run
    Run <-->|"At each arrival"| Decision["Policy and safety"]
    Run --> Result["Snapshots and metrics"]
```

The event engine owns virtual time. Scheduling owns destination queues. Resource management owns capacity and reservations. Policies propose actions from read-only state, with shared safety checks before execution. [Architecture guide](docs/architecture/v1.0.0.md)

### Task execution and CPU reservations

| Simulated destination | Path |
| --- | --- |
| Local device | FIFO queue → compute → delivery |
| Edge node or cloud | Upload → destination FIFO queue → compute → download → delivery |

Each remote transfer uses its configured direction’s propagation delay plus payload bits divided by bandwidth in bits/s. The event engine advances in virtual seconds, using same-time phases and sequence numbers for deterministic ordering. On each destination, only the FIFO head can dispatch. Low, Medium and High reserve **25%, 50% and 75%** of nominal capacity. Reservations can coexist within that capacity, stay fixed during compute, and release once at compute completion, before any download. Waiting tasks can expire. A task can also complete after its deadline.

[![Bundled replay at virtual time zero with two uploads, one active local CPU reservation, and per-destination capacity](docs/images/console-replay.png)](https://edgepilot-livid.vercel.app/workspace?recording=bundled#replay)

*At the first recorded boundary, the local task is computing while the edge and cloud tasks are uploading.*

[Virtual time](docs/decisions/ADR-001-simulation-model.md) · [CPU accounting](docs/decisions/ADR-002-cpu-resource-model.md) · [FIFO](docs/decisions/ADR-003-task-scheduling-policy.md) · [Directional links](docs/decisions/ADR-006-network-communication-model.md)

### The masked DQN

![Reference DQN with 24 state features and nine mask inputs, two 128-unit hidden layers, and nine destination-and-tier Q-values](frontend/public/diagrams/dqn-architecture.svg)

The Gymnasium environment pauses at each arrival. The EP-015 reference and optimized models take **24 state features and nine feasibility mask entries** and score nine actions spanning three destinations and three CPU tiers. The mask applies during exploration, greedy inference and target selection. An empty mask follows the simulator’s no-action rejection path. Valid actions still face queue contention and can miss deadlines.

Training runs offline on CPU using experience replay and a target network. The reward accumulates terminal outcomes between arrivals. On-time delivery earns the largest reward, late delivery earns less, and expiry or rejection incurs a penalty. Latency relative to the deadline budget reduces delivery reward. The hosted console uses approved checkpoints for inference. [Observation and action space](docs/decisions/ADR-004-rl-observation-action-space.md) · [Reward](docs/decisions/ADR-010-rl-environment-reward.md) · [Training protocol](docs/decisions/ADR-011-dqn-training-evaluation.md)

## Held-out research results

EP-015 recorded **21 model fits** and **356,352 arrival steps**. The final evaluation ran **400 paired simulations** on **40 shared workloads**, totaling **12,800 evaluated task instances**. Selection used separate validation workloads. Final workloads paired four task profiles and two infrastructure conditions across five seed blocks. Each DQN configuration was evaluated across three learner seeds.

| Policy | Completion | Deadline misses |
| --- | ---: | ---: |
| Local-only | 71.80% | 56.48% |
| Edge-only | 63.59% | 52.34% |
| Cloud-only | 75.78% | 38.13% |
| **Earliest delivery** | **98.83%** | **14.61%** |
| Reference DQN | 86.93% | 26.61% |
| Optimized DQN | 89.51% | 23.75% |

The optimized DQN completed more tasks and missed fewer deadlines than the reference DQN. **Earliest delivery remained the strongest overall comparator.** The table uses workload-block means. Completion divides deliveries by submissions. The deadline miss rate counts expiry and late delivery among deadline-applicable tasks. See the [frozen study](docs/development/ep-015-research-results.md#validation-and-held-out-results) for variability, latency, energy, and per-condition results.

<details>
<summary>Measurement scope</summary>

- **Simulation** reports task latency and makespan in virtual seconds. Energy sums configured stage power × virtual duration. Static links and analytical active-stage power limit what these results establish about physical networks, hardware energy or policy convergence.
- **Local laboratory measurements** describe the EP-019 production build running in a local Lighthouse harness. The Overview scored 100 desktop and 99 mobile in that pass. [Method and baseline](docs/development/ep-019-product-experience.md#production-build-laboratory-measurements)
- **Hosted observations** report application wall time. The owner-reported seed-14 optimized DQN run took 7.772 s wall time and had a simulated makespan of approximately 19.02 s. The earlier 18.165 s wall-time observation used seed 17. [Conditions and acceptance evidence](docs/development/ep-020-release-acceptance.md#owner-reported-production-observations)

</details>

### Reproduce a paired comparison

```sh
uv run --no-sync edgepilot compare --workload mixed --conditions balanced \
  --seeds 11 29 47 --tasks 48 --output /tmp/edgepilot-baselines.json
```

This small experiment runs the four deterministic baselines on shared scenarios and exports run provenance. For a study, record the effective scenario, seeds, checkout revision and policy or checkpoint identity. The [research CLI reference](docs/interfaces/research-simulator.md), [EP-015 protocol](docs/development/ep-015-research-results.md#protocol-and-reproduction), and [artifact manifest](release/ep-015-manifest.json) describe the frozen evaluation and its inputs.

## Hosted deployment

```mermaid
flowchart TD
    Browser["Browser"] -->|"Same-origin HTTPS"| Gateway["Vercel UI and gateway"]
    Gateway -->|"Authenticated HTTPS"| API["Railway FastAPI"]
    API --> Worker["Elected dispatcher and worker"]
    API <-->|"Private network"| DB[("Railway PostgreSQL")]
    Worker <-->|"Claims and results"| DB
    Blob["Private Vercel Blob"] -->|"Pinned startup archive"| API
```

The gateway adds the server-side credential for backend application routes. Visitor cookies scope result access to the submitting browser, and operator authentication protects private history and custom submissions. Startup verifies the pinned EP-015 archive. The local, edge and cloud nodes in the console are simulated destinations. **ADR-016 is Proposed, with provider acceptance open.** [Cloud runbook](docs/development/cloud-deployment.md) · [Acceptance record](docs/development/ep-020-release-acceptance.md)

## Documentation

| Area | Start here |
| --- | --- |
| Simulation | [CLI and scenario formats](docs/interfaces/research-simulator.md) · [Architecture and component ownership](docs/architecture/v1.0.0.md) |
| Console | [Docker and native setup, API v1](docs/interfaces/console.md) · [Deployment and recovery](docs/development/deployment.md) |
| Research | [Baseline matrix](docs/development/ep-013-baseline-results.md) · [First DQN](docs/development/ep-014-dqn-results.md) · [EP-015 study](docs/development/ep-015-research-results.md) |
| Engineering | [Decision records](docs/decisions/) · [Project status](docs/development/project-status.md) · [CI checks](.github/workflows/ci.yml) |

Python and uv support the simulator and locked CLI environment. Gymnasium and CPU PyTorch provide the learning interface and models. FastAPI, PostgreSQL and Alembic handle API access, run persistence and schema migrations. React, TypeScript, Vite and Plotly provide the console and interactive evidence views. CI checks formatting, tests, migrations, frontend builds, browser flows and wheel installation.

## Release and roadmap

**v1.0.0** is the first stable research simulation release, pending official publication. It establishes deterministic execution, offline policy evaluation and the inspection console as a foundation for subsequent releases. [Release notes](release/v1.0.0.md) · [Changelog](CHANGELOG.md)

The [roadmap](ROADMAP.md) proposes physical edge-node adapters for Raspberry Pi and other suitable boards or controllers, followed by hardware-in-the-loop experiments. Later phases explore live resource and network telemetry, dynamic links, real-time offloading and CPU allocation, distributed orchestration, and further learning-policy research. The deterministic simulator remains independently executable for regression testing and controlled comparisons.

## Contributing

Start with [Contributing](CONTRIBUTING.md) and the [engineering workflow](docs/development/workflow.md). For research use, cite [EdgePilot](CITATION.cff) with the exact revision and study protocol. Report vulnerabilities privately using the [security policy](SECURITY.md). EdgePilot is licensed under [MIT](LICENSE).
