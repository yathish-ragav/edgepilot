# EdgePilot project status

**Academic title** — An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks

**Repository** — [yathish-ragav/edgepilot](https://github.com/yathish-ragav/edgepilot)

The project aims to build a reproducible edge-cloud simulator and compare learned offloading and CPU allocation policies with deterministic baselines under controlled conditions.

## Milestone register

| Milestone | Status | Scope and repository evidence |
| --- | --- | --- |
| EP-001 | Delivered | Project foundation, immutable domain models, and domain tests (`9f1eb9c`). |
| EP-002 | Delivered | Engineering governance and development workflow (`e0f335a`). |
| EP-003 | Delivered | Simulator architecture and approved local contracts (`e892d3f`). |
| EP-004 | Delivered | Automated lint, formatting, tests, and coverage (`85c99e0`). |
| EP-005 | Delivered | Deterministic CPU Resource Manager (`0c40bd3`, merged in `2fb39ac`). |
| EP-006 | Delivered | Deterministic discrete-event engine (`4d90814`, merged in `a1cc533`). |
| EP-007 | Delivered | Per-destination FIFO scheduler and provisional dispatch (`c20c1ab`, merged in `391a8dd`). |
| EP-008 | Delivered | Deterministic local execution pipeline and scheduler completion release (`cbcafe1`, merged in PR #5 at `f55ee1a`). |
| EP-009 | Delivered | Runnable local simulator, scenario and result JSON v1, CLI, and initial aggregated metrics (`ed98e6d`, merged in PR #6 at `08ce27b`). |
| EP-010 | Implemented and independently reviewed | EP-010A completed the architecture-driven README, reproducible CLI instructions, and verified demo results. EP-010B returned APPROVE WITH MINOR COMMENTS with zero blocking findings. Delivery is pending PR merge. |
| Later milestones | Proposed | Remote execution, networking, safety and policy integration, RL environment, DQN, baseline comparisons, research evaluation, application interfaces, and deployment. |

The foundation, governance, architecture, and CI work merged in `da36779`. The delivered checkpoint is EP-009 at `08ce27b`, estimated at **40/100**. Progress after the EP-010 merge is projected at **42/100**. These are owner/coordinator planning estimates.

## Architecture register

| Component | Implemented responsibility |
| --- | --- |
| Domain models | Define immutable task, destination, tier, reservation, and lifecycle representations with domain validation. |
| CPU Resource Manager | Owns per-destination capacity accounting, fixed-tier grants, and deterministic reservation IDs and release outcomes. |
| Discrete-event engine | Owns virtual time, the event calendar, phase barriers, and insertion-order tie-breaking. |
| FIFO scheduler | Owns waiting queues, head-only dispatch, expiration, and provisional finalization or rollback. `release_completed(reservation_id: str) -> ReleaseOutcome` forwards validated completion release requests to the CPU Resource Manager and requires any provisional dispatch to be resolved first. |
| Local execution pipeline | Validates explicitly assigned local batches, coordinates lifecycle and deadline outcomes, and provides immutable snapshots. It inserts completion before finalizing the exact provisional dispatch result and restores lifecycle state and FIFO position on recoverable setup failure. Normal completion requires confirmed release through the scheduler. |
| Local simulator application | Loads validated, ordered scenario inputs, creates one fresh pipeline per run, aggregates timing and outcome metrics from immutable snapshots, and exposes a CLI with optional deterministic JSON export. See the [local simulator formats](../interfaces/local-simulator.md). |

| Decision | Status |
| --- | --- |
| [ADR-001](../decisions/ADR-001-simulation-model.md) | Accepted |
| [ADR-002](../decisions/ADR-002-cpu-resource-model.md) | Accepted |
| [ADR-003](../decisions/ADR-003-task-scheduling-policy.md) | Accepted |
| [ADR-004](../decisions/ADR-004-rl-observation-action-space.md) | Proposed |
| [ADR-005](../decisions/ADR-005-task-execution-pipeline.md) | Proposed overall. Local subset approved. |

## Validation and review

- At the EP-008 checkpoint, the local suite passed **153 tests**. Statement coverage was **639/662 (96.53%)** overall and **234/254 (92.13%)** for the local pipeline.
- EP-008B independent review verdict was **APPROVE**, with no blocking findings. The owner accepted the two test gaps below for delivery.
- EP-009B independent review returned **APPROVE WITH MINOR COMMENTS** with zero blocking findings. The owner accepted QA-009-01 through QA-009-05 as open, non-blocking technical debt.
- Independently verified EP-009 results were **217 passing tests**, including all 153 existing tests, and statement coverage of **887/910 (97.47%)** overall, **234/254 (92.13%)** for the local pipeline, and **248/248** across the five new modules. EP-009C reproduced these results and passed Ruff lint, Ruff formatting, and Git whitespace checks.
- Two installed CLI invocations produced byte-identical JSON. The synthetic demo matched its hand-calculated metrics and both devices finished with their full CPU capacity available. The owner also verified manual execution. PR #6 merged at `08ce27b`.
- EP-010A local validation passed Ruff lint and formatting, Git whitespace checks, and **217 tests**. Statement coverage was **887/910 (97.47%)** overall, **248/248 (100%)** across the five EP-009 modules, and **234/254 (92.13%)** for the local pipeline. The installed CLI reproduced the demo and byte-identical JSON export.

### EP-010B independent review

- **APPROVE WITH MINOR COMMENTS**, with zero blocking findings. Independent validation recorded **217 passing tests** and **887/910 statements covered (97.47%)** overall.
- The execution-model diagram focuses on runtime behavior and omits `CREATED` and `PENDING_VALIDATION`. The omission was accepted as a non-blocking presentation choice.
- Static Mermaid inspection passed. Visual inspection of all three diagrams on GitHub remains pending and is required before merge.
- Clean-environment package installation remains tracked under QA-009-05.

## Outstanding technical debt

| ID | Follow-up | Status |
| --- | --- | --- |
| QA-008-04 | Add a focused regression test for a mismatched provisional dispatch entry or grant identity. | Open, non-blocking |
| QA-008-05 | Add a focused regression test for an exception during normal reservation release. | Open, non-blocking |
| QA-009-01 | The public metrics aggregator accepts inconsistent completed snapshots with missing terminal timestamps. Resolve before generalized evaluation framework integration. | Open, non-blocking |
| QA-009-02 | The public scenario parser accepts bytes through `json.loads` despite its declared `str` interface. Add an explicit type guard during the next configuration validation enhancement. | Open, non-blocking |
| QA-009-03 | Large integer scenario timestamps may lose precision during float normalization. The format documents effective normalized values. Resolve the numerical contract before research workload generation. | Open, non-blocking |
| QA-009-04 | Result payloads omit source revision provenance. Establish revision and experiment metadata tracking before reproducible research experiments. | Open, non-blocking |
| QA-009-05 | Clean-environment wheel installation was outside independent verification. Complete packaging verification before release. | Open, non-blocking |

## Deferred functionality and research limitations

- Execution supports explicitly assigned local tasks only. Modeled task failure and rejection outcomes remain deferred.
- Remote transfer, cancellation, stage-failure, zero-duration, and feasibility semantics remain unresolved.
- RL observation, action, reward, and training contracts require further approval.
- Stochastic workload generation, energy accounting, time-weighted CPU utilization, and policy comparisons remain deferred.
- Synthetic CPU rates are model assumptions. Measured hardware performance, trained-agent performance, and research benchmark claims require separate empirical evidence.
