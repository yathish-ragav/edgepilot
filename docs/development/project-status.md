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
| EP-008 | Implemented and independently approved | Deterministic local execution pipeline and scheduler completion release. Delivery pending PR merge. |
| EP-009 | Proposed | Runnable local simulator, scenario configuration, CLI, and initial aggregated metrics. |
| EP-010 | Proposed | Professional architectural README and repository presentation. |
| Later milestones | Proposed | Remote execution, networking, safety and policy integration, RL environment, DQN, baseline comparisons, research evaluation, application interfaces, and deployment. |

The foundation, governance, architecture, and CI work merged in `da36779`. The last merged checkpoint is EP-007 at `391a8dd`, estimated at **28/100**. The projected checkpoint after the EP-008 merge is **34/100**. Both scores are owner/coordinator planning estimates. Production readiness has yet to be measured.

## Architecture register

| Component | Implemented responsibility |
| --- | --- |
| Domain models | Define immutable task, destination, tier, reservation, and lifecycle representations with domain validation. |
| CPU Resource Manager | Owns per-destination capacity accounting, fixed-tier grants, and deterministic reservation IDs and release outcomes. |
| Discrete-event engine | Owns virtual time, the event calendar, phase barriers, and insertion-order tie-breaking. |
| FIFO scheduler | Owns waiting queues, head-only dispatch, expiration, and provisional finalization or rollback. `release_completed(reservation_id: str) -> ReleaseOutcome` forwards validated completion release requests to the CPU Resource Manager and requires any provisional dispatch to be resolved first. |
| Local execution pipeline | Validates explicitly assigned local batches, coordinates lifecycle and deadline outcomes, and provides immutable snapshots. It inserts completion before finalizing the exact provisional dispatch result and restores lifecycle state and FIFO position on recoverable setup failure. Normal completion requires confirmed release through the scheduler. |

| Decision | Status |
| --- | --- |
| [ADR-001](../decisions/ADR-001-simulation-model.md) | Accepted |
| [ADR-002](../decisions/ADR-002-cpu-resource-model.md) | Accepted |
| [ADR-003](../decisions/ADR-003-task-scheduling-policy.md) | Accepted |
| [ADR-004](../decisions/ADR-004-rl-observation-action-space.md) | Proposed |
| [ADR-005](../decisions/ADR-005-task-execution-pipeline.md) | Proposed overall. Local subset approved. |

## Validation and review

- Local suite passed all **153 tests**. Statement coverage was **639/662 (96.53%)** overall and **234/254 (92.13%)** for the local pipeline.
- Local Ruff lint, formatting, and whitespace checks passed. Remote CI is pending.
- EP-008B independent review verdict was **APPROVE**, with no blocking findings. The owner accepted the two test gaps below for delivery.

## Outstanding technical debt

| ID | Follow-up | Status |
| --- | --- | --- |
| QA-008-04 | Add a focused regression test for a mismatched provisional dispatch entry or grant identity. | Open, non-blocking |
| QA-008-05 | Add a focused regression test for an exception during normal reservation release. | Open, non-blocking |

## Deferred functionality and research limitations

- Execution supports explicitly assigned local tasks only. Modeled task failure and rejection outcomes remain deferred.
- Remote transfer, cancellation, stage-failure, zero-duration, and feasibility semantics remain unresolved.
- RL observation, action, reward, and training contracts require further approval.
- Workload generation, energy accounting, aggregated evaluation, and policy comparisons remain unimplemented.
- Synthetic CPU rates are model assumptions. Measured hardware performance, trained-agent performance, and research benchmark claims require separate empirical evidence.
