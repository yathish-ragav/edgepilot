# EdgePilot

**An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks**

[![CI](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/badge/package%20manager-uv-DE5FE9?style=flat&logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![MIT License](https://img.shields.io/badge/license-MIT-97CA00?style=flat)](LICENSE)

[Quick start](#quick-start) · [Demo results](#demonstration-results) · [Architecture](#system-architecture) · [Research](#research-direction) · [Contributing](#contributing)

## Overview

EdgePilot is a research project for comparing learned task offloading and CPU allocation policies with deterministic baselines. Its current implementation is a deterministic, local-only discrete-event simulator. It runs explicitly assigned workloads, models contention for CPU capacity, and exports task outcomes and timing metrics from an installed CLI.

## Research motivation

Offloading a task can free local compute capacity, but transfer time and destination queues can offset the benefit. Reserving more CPU for one task can shorten its compute time while reducing the capacity available to other tasks. Both decisions affect whether tasks meet their deadlines. EdgePilot starts with a reproducible local execution model so those effects can be inspected before networking and policy decisions are introduced.

## Current implementation

EP-009 delivered the runnable local simulator through PR #6 at merge checkpoint `08ce27b`. The delivery register and open technical debt are recorded in the [project status](docs/development/project-status.md).

| Capability | Delivered behavior |
| --- | --- |
| Scenario input | Versioned JSON validates ordered local devices, explicit task assignments, fixed CPU tiers, and virtual timestamps. |
| Scheduling and CPU | Strict FIFO per destination, fixed non-preemptive CPU grants, and concurrent compute when reservations fit within nominal capacity. |
| Task outcomes | Execution status and deadline outcome are tracked separately. Tasks can expire in the queue or complete after a deadline miss. |
| Inspection and replay | Immutable execution and resource snapshots, aggregate metrics, a console summary, and deterministic JSON export. |

## Quick start

Use Git, Python 3.11, and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run the following commands in a shell.

```sh
git clone https://github.com/yathish-ragav/edgepilot
cd edgepilot
uv sync --locked --all-groups
uv run --no-sync edgepilot --help
```

The sync command installs the project and its locked development dependencies. Run the remaining commands from the repository root.

### Run the demonstration

```sh
uv run --no-sync edgepilot run --scenario configs/scenarios/local-demo.json
```

### Scenario configuration

[The bundled demo](configs/scenarios/local-demo.json) uses scenario schema v1. It specifies a scenario ID, ordered devices with nominal CPU capacity in cycles/s, and ordered tasks with demand in cycles, arrival and deadline in virtual seconds, an explicit local destination, and a CPU tier. Low, medium, and high request 25%, 50%, and 75% of the destination's nominal capacity. Task order breaks arrival ties, and configured device order controls dispatch across destinations within a phase. The local workload uses explicit inputs and draws no random samples. See the [CLI and format reference](docs/interfaces/local-simulator.md) for the complete schema, validation rules, and metric definitions.

### Demonstration results

These are **synthetic, deterministic simulation results** from the installed CLI at the EP-009 checkpoint. The table uses JSON precision for timings that the console rounds.

| Metric | Observed value |
| --- | ---: |
| Submitted tasks | 4 |
| Completed tasks | 3 |
| Expired tasks | 1 |
| On-time completions | 2 |
| Deadline misses | 2 |
| Completion rate | 75% |
| On-time completion rate | 50% |
| Deadline miss rate | 50% |
| Mean completion latency | 3.3333333333333335 s |
| P95 completion latency | 4 s |
| Mean queue wait | 0.6666666666666666 s |
| Mean execution duration | 2.6666666666666665 s |
| Makespan | 4 s |
| Throughput | 0.75 tasks/s |

All four tasks arrive at 0 s. Both devices start with 100 cycles/s and finish with all 100 cycles/s available and zero allocated.

| Task | Tier | Start (s) | Terminal (s) | Deadline (s) | Execution / deadline |
| --- | --- | ---: | ---: | ---: | --- |
| `a-running` | Medium | 0 | 4 | 4 | Completed / met |
| `a-expiring-head` | High | — | 2 | 2 | Expired / missed |
| `a-waiting-tail` | Low | 2 | 4 | 3 | Completed / missed |
| `b-concurrent` | High | 0 | 2 | 3 | Completed / met |

On device A, the running task reserves 50 cycles/s. The next task needs 75 cycles/s and expires at the head of the queue. Its successor needs only 25 cycles/s, but strict FIFO holds it until the head expires. It starts at 2 s, passes its deadline at 3 s, and finishes at 4 s. This intentionally contended workload illustrates why the completed count includes a deadline miss.

### JSON result export

```sh
result_dir="$(mktemp -d)"
uv run --no-sync edgepilot run --scenario configs/scenarios/local-demo.json --output "$result_dir/local-demo.json"
uv run --no-sync edgepilot run --scenario configs/scenarios/local-demo.json --output "$result_dir/local-demo-replay.json"
cmp "$result_dir/local-demo.json" "$result_dir/local-demo-replay.json"
```

Result schema v1 contains the validated scenario, task snapshots in submission order, aggregate metrics, and final resource snapshots in device order. Undefined values serialize as `null`. The output parent must exist. Both demo exports compared byte-for-byte equal. See the [result schema](docs/interfaces/local-simulator.md#result-schema-version-1).

## System architecture

### Implemented local simulator

The CLI loads a validated scenario and invokes the runner. Each run creates fresh pipeline state. The pipeline coordinates lifecycle transitions, the event engine owns virtual time and event order, the scheduler owns waiting queues, and the CPU Resource Manager owns reservation accounting.

```mermaid
flowchart TD
    CLI["CLI"] -->|Load input| Loader["Scenario loader"]
    CLI -->|Run validated scenario| Runner["Scenario runner"]
    Runner -->|Submit and run| Pipeline["Local Execution Pipeline"]
    Pipeline -->|Schedule and process events| Engine["Discrete Event Engine"]
    Pipeline -->|Queue, dispatch, expire, release| FIFO["FIFO Scheduler"]
    FIFO -->|Reserve and release| CPU["CPU Resource Manager"]
    Runner -->|Aggregate task snapshots| Metrics["Metrics aggregation"]
    CLI -->|Export simulation result| JSON["JSON serialization"]
```

The runner collects immutable task and resource snapshots and combines them with the scenario and aggregate metrics. The CLI prints the summary and can pass the result to the JSON writer.

### Simulation execution model

The clock advances directly to the next event in virtual seconds. Events at the same timestamp run in phase order, with a monotonically increasing sequence number breaking ties within each phase. The phases are completion and CPU release, deadline checks, arrivals, then dispatch.

```mermaid
flowchart TD
    Arrival["Task arrives"] --> Queue["Queued at local destination"]
    Queue -->|Grant CPU at FIFO head| Running["Running with a fixed reservation"]
    Queue -->|Deadline while waiting| Expired["Expired and deadline missed"]
    Running -->|Finish by deadline and release CPU| Met["Completed and deadline met"]
    Running -->|Deadline passes during compute| Late["Running with deadline missed"]
    Late -->|Finish and release CPU| Missed["Completed and deadline missed"]
```

A successful dispatch reserves the requested tier and schedules completion after `required_cpu_cycles / allocated_cpu_cycles_per_s` seconds. The pipeline schedules completion before finalizing the provisional dispatch. A recoverable setup failure restores the queue position and rolls back the grant. Once running, the task holds the same allocation until completion releases it. A task completing exactly at its deadline meets it. A waiting task expires at its deadline, while a running task records a miss and continues to completion.

## Repository structure

| Path | Role |
| --- | --- |
| [`src/edgepilot/domain/`](src/edgepilot/domain/) | Immutable task, destination, lifecycle, and resource models. |
| [`src/edgepilot/simulation/`](src/edgepilot/simulation/) | Event engine (`engine.py`), local pipeline (`local.py`), and scenario runner (`scenario.py`). |
| [`src/edgepilot/scheduling/`](src/edgepilot/scheduling/) and [`src/edgepilot/resource_management/`](src/edgepilot/resource_management/) | FIFO queues and dispatch in `fifo.py`, CPU accounting in `cpu.py`. |
| [`src/edgepilot/interfaces/`](src/edgepilot/interfaces/) | `cli.py`, scenario loading in `scenario_json.py`, and export in `result_json.py`. |
| [`src/edgepilot/evaluation/metrics.py`](src/edgepilot/evaluation/metrics.py) | Local task outcome and timing aggregation. |
| [`configs/scenarios/`](configs/scenarios/) | Bundled local demo scenario. |
| [`tests/`](tests/) | Unit, integration, and CLI system tests. |
| [`docs/`](docs/) | Architecture proposals, ADRs, interface reference, workflow, and project status. |

## Engineering quality

The simulator uses Python 3.11 and the standard library at runtime. Hatchling builds the package, uv manages the locked environment, Ruff checks lint and formatting, and pytest with pytest-cov runs tests and measures statement coverage. GitHub Actions runs the checks on Ubuntu for pushes and pull requests targeting `main`. [Project configuration](pyproject.toml) · [CI workflow](.github/workflows/ci.yml)

- **Unit tests** cover component contracts, including event order, CPU accounting, FIFO scheduling, scenario validation, and metric calculations.
- **Integration tests** exercise the local pipeline under contention and verify scenario orchestration and outcomes.
- **System tests** exercise the CLI, deterministic JSON replay, and error reporting.

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q
uv run --no-sync pytest --cov=edgepilot --cov-report=term-missing
```

The local validation snapshot for this README recorded **217 passing tests** and **887/910 statements covered (97.47%)** overall. The local pipeline covered 234/254 statements (92.13%).

## Research direction

The intended study compares deterministic baselines and a learned policy on the same workload configurations and simulator rules. It will vary workload and contention conditions and compare deadline outcomes, latency, and throughput. Reproducible experiments will record configurations, seeds for stochastic workloads, source revisions, and evaluation procedures. The local demo verifies execution and measurement behavior under synthetic assumptions. Policy comparisons and hardware benchmarks require separate evidence.

### Planned edge-cloud and learning architecture

Every box below represents planned work or an extension to the current local simulator. Policy proposals are intended to share a safety and feasibility interface and a common execution path. ADR-004 remains proposed, and the remote execution details of ADR-005 remain open.

```mermaid
flowchart TD
    Baselines["Deterministic baseline policies"] --> Safety["Safety and feasibility"]
    DQN["RL environment and DQN policy"] --> Safety
    Safety --> Execution["Extended simulator execution"]
    Execution --> Network["Network transfer models"]
    Network --> Remote["Edge and cloud compute"]
    Execution --> Evaluation["Comparative evaluation"]
    Evaluation --> Store["Experiment persistence"]
    Store --> API["Application API"]
    API --> Frontend["Frontend"]
```

### Development roadmap

| Stage | Status and scope |
| --- | --- |
| Local simulator foundation | Delivered through EP-009, including the CLI and local metrics. |
| Repository documentation | This README is prepared for independent review before delivery. |
| Networked execution | Planned network models and edge/cloud execution. Remote transfer, cancellation, failures, and feasibility need further decisions. |
| Policy integration and evaluation | Planned shared safety interface, deterministic baselines, RL environment, DQN, and controlled comparisons. Observation, action, reward, and training details require approval. |
| Application interfaces | Planned persistence, API, and frontend. |

## Architecture decisions and documentation

| Decision | Status |
| --- | --- |
| [ADR-001 · Simulation time and execution model](docs/decisions/ADR-001-simulation-model.md) | Accepted |
| [ADR-002 · CPU resource representation and allocation](docs/decisions/ADR-002-cpu-resource-model.md) | Accepted |
| [ADR-003 · Task scheduling and queue management](docs/decisions/ADR-003-task-scheduling-policy.md) | Accepted |
| [ADR-004 · RL observation and action-space design](docs/decisions/ADR-004-rl-observation-action-space.md) | Proposed |
| [ADR-005 · End-to-end task execution pipeline](docs/decisions/ADR-005-task-execution-pipeline.md) | Proposed overall. Local subset approved. |

The [system overview](docs/architecture/system-overview.md) and [simulator component design](docs/architecture/simulator-component-design.md) describe the proposed broader architecture. The [local simulator reference](docs/interfaces/local-simulator.md) documents the current CLI, JSON formats, metrics, and Python interfaces.

## Contributing

Use a focused branch and pull request. Define observable acceptance criteria, review the applicable ADRs, and include local validation evidence and known limitations. Architectural and other high-impact changes go through independent review and owner approval before delivery. See the [development workflow](docs/development/workflow.md) and [repository instructions](AGENTS.md).

## License

EdgePilot is licensed under the [MIT License](LICENSE).
