# EdgePilot

**An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks**

[![CI](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/yathish-ragav/edgepilot/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/badge/package%20manager-uv-DE5FE9?style=flat&logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![MIT License](https://img.shields.io/badge/license-MIT-97CA00?style=flat)](LICENSE)

[Quick start](#quick-start) · [Demo results](#demonstration-results) · [Architecture](#system-architecture) · [Research](#research-direction) · [Contributing](#contributing)

## Overview

EdgePilot is a research project for comparing learned task offloading and CPU allocation policies with deterministic baselines. Its deterministic discrete-event simulator runs local, edge, and cloud tasks through a shared execution pipeline. The CLI supports explicit scenarios, CPU DQN training, and paired comparisons with four deterministic baselines on held-out workloads.

## Research motivation

Offloading a task can free local compute capacity, but transfer time and destination queues can offset the benefit. Reserving more CPU for one task can shorten its compute time while reducing the capacity available to other tasks. Both decisions affect whether tasks meet their deadlines. EdgePilot models these trade-offs using virtual time, directional links, destination queues, and fixed CPU reservations.

## Current implementation

EP-013 delivered research scenarios, baseline policies, and comparative evaluation through PR #10. EP-014 delivered CPU DQN training and held-out evaluation through PR #11 at `a442b61`. [Project status](docs/development/project-status.md)

| Capability | Implemented behavior |
| --- | --- |
| Scenario input | JSON v1 supports explicit local workloads. JSON v2 adds ordered local, edge, and cloud instances, directional links, and explicit or policy-selected assignments. |
| Scheduling and CPU | Strict FIFO per destination, fixed non-preemptive CPU grants, and concurrent compute when reservations fit within nominal capacity. Remote downloads begin after CPU release. |
| Workload generation | Deterministic, seeded compute-heavy, communication-heavy, latency-sensitive, and mixed workloads under balanced or constrained CPU and network conditions. |
| Admission safety | Checks action structure, configured destinations, matching local origin, remote route availability, and representable stage timing. Valid tasks can wait for CPU, and unreachable fixed destinations produce recorded rejections. |
| Outcome metrics | Separates execution status from deadline outcome. V2 reports latency, stage timing, throughput, makespan, time-weighted CPU utilization, and destination and tier distributions. |
| CPU DQN | Gymnasium arrival decisions, nine masked destination-tier actions, chronological rewards, and CPU training with checkpoint export and held-out evaluation. |
| Inspection and replay | Immutable snapshots, console summaries, and deterministic JSON exports. Paired runs record effective inputs, seed, policy configuration, and source provenance. |

## Quick start

Use Ubuntu x86-64, Git, Python 3.11, and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run the following commands in a shell.

```sh
git clone https://github.com/yathish-ragav/edgepilot
cd edgepilot
uv sync --locked --all-groups
uv run --no-sync edgepilot --help
```

The sync command installs the project, CPU-only PyTorch, Gymnasium, NumPy, and the locked development dependencies. Run the remaining commands from the repository root.

### Run the demonstration

```sh
uv run --no-sync edgepilot run --scenario configs/scenarios/local-demo.json
uv run --no-sync edgepilot run --scenario configs/scenarios/remote-demo.json
```

### Scenario configuration

[The bundled demo](configs/scenarios/local-demo.json) uses scenario schema v1. It specifies a scenario ID, ordered devices with nominal CPU capacity in cycles/s, and ordered tasks with demand in cycles, arrival and deadline in virtual seconds, an explicit local destination, and a CPU tier. Low, medium, and high request 25%, 50%, and 75% of the destination's nominal capacity. Task order breaks arrival ties, and configured device order controls dispatch across destinations within a phase. The local workload uses explicit inputs and draws no random samples. See the [CLI and format reference](docs/interfaces/local-simulator.md) for the complete schema, validation rules, and metric definitions.

[The v2 demo](configs/scenarios/remote-demo.json) uses explicit assignments and directional upload and download rates and delays. Its tasks deliver at 2 s locally, 4 s on edge, and 6.5 s on cloud. The cloud task misses its deadline and still completes. For policy-selected v2 workloads, omit the destination and tier from every task and pass `--policy`. [Research scenario reference](docs/interfaces/research-simulator.md)

### Demonstration results

These are **synthetic, deterministic simulation results** from the installed CLI using the v1 local demo. The table uses JSON precision for timings that the console rounds.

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

### Implemented simulator

The CLI loads a validated scenario and invokes the runner. Each run creates fresh pipeline state. The pipeline coordinates lifecycle transitions, the event engine owns virtual time and event order, the scheduler owns waiting queues, and the CPU Resource Manager owns reservation accounting.

```mermaid
flowchart TD
    CLI["CLI"] -->|Load input| Loader["Scenario loader"]
    CLI -->|Run validated scenario| Runner["Scenario runner"]
    Runner -->|Submit and run| Pipeline["Shared Execution Pipeline"]
    Pipeline -->|Validate arrivals| Safety["Admission safety"]
    Pipeline -->|Model remote transfers| Network["Static directional links"]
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
    Arrival["Task arrives"] --> Safety["Validate assignment"]
    Safety -->|Invalid action| Rejected["Rejected"]
    Safety -->|Local| Queue["Destination FIFO"]
    Safety -->|Edge or cloud| Upload["Upload"]
    Upload -->|Upload complete before deadline| Queue
    Upload -->|Deadline reached| Expired["Expired"]
    Queue -->|Deadline reached| Expired
    Queue -->|Grant CPU at FIFO head| Running["Compute with a fixed reservation"]
    Running -->|Release CPU for remote result| Download["Download"]
    Running -->|Release CPU for local result| Delivered["Delivered"]
    Download --> Delivered
```

A successful dispatch reserves the requested tier and schedules completion after `required_cpu_cycles / allocated_cpu_cycles_per_s` seconds. The pipeline schedules completion before finalizing the provisional dispatch. A recoverable setup failure restores the queue position and rolls back the grant. Once running, the task holds the same allocation until completion releases it. Delivery at the deadline is on time. A task still uploading or queued at its deadline expires. A task computing or downloading at its deadline records a miss and can still deliver.

## Repository structure

| Path | Role |
| --- | --- |
| [`src/edgepilot/domain/`](src/edgepilot/domain/) | Immutable task, destination, lifecycle, and resource models. |
| [`src/edgepilot/simulation/`](src/edgepilot/simulation/) | Event engine, shared execution pipeline, local adapter, and scenario runners. |
| [`src/edgepilot/scheduling/`](src/edgepilot/scheduling/) and [`src/edgepilot/resource_management/`](src/edgepilot/resource_management/) | FIFO queues and dispatch in `fifo.py`, CPU accounting in `cpu.py`. |
| [`src/edgepilot/interfaces/`](src/edgepilot/interfaces/) | CLI, scenario validation, and v1 and v2 JSON export. |
| [`src/edgepilot/networking/`](src/edgepilot/networking/) | Static directional routes and transfer durations. |
| [`src/edgepilot/baselines/`](src/edgepilot/baselines/) and [`src/edgepilot/safety/`](src/edgepilot/safety/) | Baseline decisions and shared admission checks. |
| [`src/edgepilot/evaluation/`](src/edgepilot/evaluation/) | Metrics, seeded workload generation, and paired experiments. |
| [`configs/scenarios/`](configs/scenarios/) | Bundled local v1 and remote v2 demonstration scenarios. |
| [`tests/`](tests/) | Unit, integration, and CLI system tests. |
| [`docs/`](docs/) | Architecture proposals, ADRs, interface reference, workflow, and project status. |

## Engineering quality

The simulator uses Python 3.11 and the standard library at runtime. Hatchling builds the package, uv manages the locked environment, Ruff checks lint and formatting, and pytest with pytest-cov runs tests and measures statement coverage. GitHub Actions runs the checks on Ubuntu for pushes and pull requests targeting `main`. [Project configuration](pyproject.toml) · [CI workflow](.github/workflows/ci.yml)

- **Unit tests** cover component contracts, including event order, CPU accounting, FIFO scheduling, scenario validation, and metric calculations.
- **Integration tests** exercise local and remote execution, arrival-time policy decisions, contention, and metric populations.
- **System tests** exercise the CLI, the reference v1 JSON hash, v2 replay, paired comparison exports, and error reporting.

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest --cov=edgepilot --cov-report=term-missing
```

EP-013 independent review returned **APPROVE WITH MINOR COMMENTS** with zero blockers. It reproduced **192 simulations** and verified **330 passing tests** and **95.79% statement coverage**. [Validation record](docs/development/project-status.md#ep-013-validation-and-review)

## Research direction

### Baseline algorithms

- `local-only` selects the originating device at Medium.
- `edge-only` selects the first configured edge instance at Medium.
- `cloud-only` selects the first configured cloud instance at Medium.
- `earliest-delivery` selects the valid destination and tier with the earliest predicted delivery from current reservations, queues, and known uploads. Ties follow configured destination order, then Low, Medium, High.

Each policy acts once per task at arrival. The comparison generates a workload once per seed and shares it across all four policies. The shared scheduler and resource manager control admission to compute and reserve CPU.

### Paired baseline results

The matrix used four profiles, two infrastructure conditions, and seeds 11, 29, and 47. One pass ran 96 simulations with 1,152 tasks per policy. Deadline misses include expired tasks and late results. Latency is pooled across completed tasks for each policy. [Per-condition results and methodology](docs/development/ep-013-baseline-results.md)

| Policy | Completed | Expired | Deadline misses | Mean latency (s) | P95 latency (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local-only | 809 | 343 | 679 | 4.7268 | 16.3000 |
| Edge-only | 687 | 465 | 645 | 4.3519 | 12.0981 |
| Cloud-only | 844 | 308 | 480 | 3.8056 | 10.5694 |
| Earliest predicted delivery | 1,129 | 23 | 205 | 2.5931 | 8.5489 |

Local-only led on constrained communication-heavy workloads, with 139 completions and 19 deadline misses versus 138 and 21 for earliest-delivery. All configured routes were reachable in this matrix. The results describe synthetic tasks and static, independent transfer durations. The policies differ in both destination selection and tier selection. Hardware and energy measurements require separate experiments.

```sh
mkdir -p results/ep-013
for workload in compute-heavy communication-heavy latency-sensitive mixed; do
  for conditions in balanced constrained; do
    uv run --no-sync edgepilot compare --workload "$workload" --conditions "$conditions" \
      --seeds 11 29 47 --tasks 48 \
      --output "results/ep-013/${workload}-${conditions}.json" || exit
  done
done
```

### Train and evaluate a DQN

```sh
output_dir="$(mktemp -d)"
uv run --no-sync edgepilot dqn-train --episodes 128 --tasks 32 --seed 17 \
  --checkpoint "$output_dir/dqn.pt" --output "$output_dir/training.json"
uv run --no-sync edgepilot dqn-evaluate --tasks 32 \
  --checkpoint "$output_dir/dqn.pt" --output "$output_dir/evaluation.json"
```

The reference run used 4,096 arrival decisions. On 512 held-out tasks per policy, DQN completed 89.45% with a 21.88% deadline miss rate. Earliest-delivery reached 98.05% completion with a 15.23% miss rate. [Experiment methodology, full comparison, and limitations](docs/development/ep-014-dqn-results.md)

### Multi-seed research study

EP-015 adds a two-phase validation and held-out study, with analytical mobile and remote energy calculated from actual execution intervals using synthetic power assumptions. On the five new paired seed blocks, the selected DQN completed 89.51% with 23.75% deadline misses, compared with 86.93% and 26.61% for the reference configuration. Earliest-delivery led with 98.83% completion and 14.61% misses. [Protocol, results, and reproduction commands](docs/development/ep-015-research-results.md)

## EdgePilot Console

EP-016 adds a local, dark-first research workspace for seeded and custom v2 scenarios. Use it to inspect simulated topology, task stage snapshots, modeled energy, and experiment history. Point the API at trusted EP-015 exports for held-out policy comparisons and offline training analytics. DQN inference requires an explicitly configured checkpoint and SHA-256 for the selected model.

From the repository root on Linux x86-64 with Docker and Compose:

```sh
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
fi
docker compose up --build --wait
```

Open <http://127.0.0.1:8080>. In **Simulation Lab**, choose **Custom JSON** and run the included local, edge, and cloud example. PostgreSQL retains the experiment across API restarts. [Native startup, API, limits, and EP-015 artifact setup](docs/interfaces/console.md)

### Edge-cloud and learning architecture

The deterministic baseline and DQN paths share the simulator. The console calls the research execution APIs and stores per-run evidence in PostgreSQL. The RL contracts are Accepted within the reviewed EP-014 scope.

```mermaid
flowchart TD
    Baselines["Deterministic baseline policies"] --> Safety["Admission safety"]
    DQN["RL environment and DQN policy"] --> Safety
    Safety --> Execution["Shared simulator execution"]
    Execution --> Network["Static network and edge/cloud compute"]
    Execution --> Evaluation["Paired evaluation and JSON exports"]
    Frontend["React research console"] --> API["FastAPI console API"]
    API --> Execution
    API --> Store["PostgreSQL experiment persistence"]
    API --> Artifacts["Read-only EP-015 exports"]
```

### Development roadmap

| Stage | Status and scope |
| --- | --- |
| Local simulator foundation | Delivered through EP-009, including the CLI and local metrics. |
| Networked execution | Delivered through EP-012, including directional links and the integrated local, edge, and cloud pipeline. |
| Baseline evaluation | Delivered through EP-013 in PR #10 at `98762fb`. |
| RL environment and DQN | Delivered through EP-014 in PR #11 at `a442b61`. |
| Energy accounting and final evaluation | EP-015 delivered in PR #12 at `c433e59`. Independent review reported zero findings and confirmed 361 passing tests, 95.02% statement coverage, and replay of all 400 final runs. |
| Research console and local deployment | EP-016 is an owner-approved delivery candidate pending merge. Its versioned API, PostgreSQL persistence, React frontend, and Compose deployment support trusted-local use. |
| Public deployment and release | EP-017 covers access control, isolation, artifact integrity, retention, resource-abuse protections, and release preparation. |

## Architecture decisions and documentation

| Decision | Status |
| --- | --- |
| [ADR-001 · Simulation time and execution model](docs/decisions/ADR-001-simulation-model.md) | Accepted |
| [ADR-002 · CPU resource representation and allocation](docs/decisions/ADR-002-cpu-resource-model.md) | Accepted |
| [ADR-003 · Task scheduling and queue management](docs/decisions/ADR-003-task-scheduling-policy.md) | Accepted |
| [ADR-004 · RL observation and action-space design](docs/decisions/ADR-004-rl-observation-action-space.md) | Accepted within the reviewed EP-014 scope. |
| [ADR-005 · End-to-end task execution pipeline](docs/decisions/ADR-005-task-execution-pipeline.md) | Proposed overall. Deterministic local and remote subsets approved. |
| [ADR-006 · Network communication model](docs/decisions/ADR-006-network-communication-model.md) | Accepted for the standalone network model. |
| [ADR-007 · Research scenarios and results](docs/decisions/ADR-007-research-scenarios.md) | Proposed |
| [ADR-008 · Research metrics](docs/decisions/ADR-008-research-metrics.md) | Proposed |
| [ADR-009 · Baseline policies and safety](docs/decisions/ADR-009-baseline-policy-safety.md) | Proposed |
| [ADR-010 · Arrival-stepped environment and reward](docs/decisions/ADR-010-rl-environment-reward.md) | Accepted within the reviewed EP-014 scope. |
| [ADR-011 · CPU DQN training and evaluation](docs/decisions/ADR-011-dqn-training-evaluation.md) | Accepted within the reviewed EP-014 scope. |
| [ADR-012 · Analytical energy accounting](docs/decisions/ADR-012-analytical-energy-accounting.md) | Accepted within the reviewed EP-015 scope of synthetic active-stage energy accounting. |
| [ADR-013 · Console modular monolith](docs/decisions/ADR-013-console-modular-monolith.md) | Accepted within the verified EP-016 trusted-local, single-API, single-operator scope. |
| [ADR-014 · Console PostgreSQL persistence](docs/decisions/ADR-014-console-postgresql.md) | Accepted within the verified EP-016 trusted-local, single-API, single-operator scope. |

The [system overview](docs/architecture/system-overview.md) and [simulator component design](docs/architecture/simulator-component-design.md) describe the proposed broader architecture. The [local simulator reference](docs/interfaces/local-simulator.md) covers v1. The [research simulator reference](docs/interfaces/research-simulator.md) covers v2 and paired experiments.

## Contributing

Use a focused branch and pull request. Define observable acceptance criteria, review the applicable ADRs, and include local validation evidence and known limitations. Architectural and other high-impact changes go through independent review and owner approval before delivery. See the [development workflow](docs/development/workflow.md) and [repository instructions](AGENTS.md).

## License

EdgePilot is licensed under the [MIT License](LICENSE).
