# EdgePilot repository instructions

## Mission and scope

EdgePilot is a research and engineering project titled “An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks.” Build an academically defensible, production-oriented portfolio project that compares learned offloading and CPU allocation policies against deterministic baselines under reproducible conditions.

The current foundation contains Python domain models and domain unit tests. The first implementation milestone is the deterministic edge-cloud simulator foundation. Treat the simulator runtime, learning, evaluation, and service interfaces as planned until code and verification demonstrate them. Use the project’s Ubuntu, VS Code, Python 3.11, uv, Git, and GitHub toolchain.

## Ownership and sources of truth

- The human project owner retains technical ownership and final approval.
- ChatGPT coordinates architecture and engineering. Codex is the primary repository-aware implementation agent. GitHub Copilot provides complementary IDE assistance and independent review. Claude may provide independent architectural review.
- GitHub is the source of truth for version-controlled implementation. Accepted [ADRs](docs/decisions/) define architectural contracts. Proposed ADRs and the [architecture documents](docs/architecture/) provide design context for review.
- Read the status and scope of each applicable ADR before relying on it. Consult the project owner when decisions conflict, an accepted contract needs revision, or work depends on an unresolved proposal. Carry on with independent work where possible. Agents must never resolve ADR conflicts independently or promote a proposal to Accepted without explicit owner approval.

## Repository map and boundaries

| Location | Responsibility |
| --- | --- |
| `src/edgepilot/domain/` | Task and resource data, lifecycle representation, and domain invariants. Keep it independent of simulator and ML frameworks. |
| `src/edgepilot/simulation/` | Virtual time, event processing, and simulator orchestration. |
| `src/edgepilot/infrastructure/`, `networking/` | Compute destinations and communication models, respectively. |
| `src/edgepilot/scheduling/`, `resource_management/` | Queue and dispatch decisions, and authoritative CPU reservation accounting, respectively. |
| `src/edgepilot/rl/`, `baselines/`, `safety/` | Learned and baseline policies propose actions. Safety validates proposals and reports constraints or applies approved fallback behavior. |
| `src/edgepilot/evaluation/`, `interfaces/` | Experiment measurement and external interfaces, respectively. |
| `tests/`, `configs/`, `docs/` | Verification, scenario configuration, and architecture, decisions, and development records. |

Follow the approved design for the work in scope. Route learned and baseline decisions through the same safety and execution interfaces. Keep CPU mutation in resource management and queue mutation in scheduling. Keep policy selection independent of the event engine.

## Engineering requirements

- Before editing, inspect the branch, working tree, recent commits, applicable instructions and ADRs, relevant code and tests, and available checks. Preserve user changes and existing working behavior, including behavior relied on by callers.
- Define the scope and explicit, observable acceptance criteria before implementation. Make the smallest coherent change. Reuse existing code where appropriate and keep unrelated cleanup outside the change.
- Use Python 3.11 type annotations for new or changed interfaces. Validate inputs at the boundary responsible for each invariant. Use explicit units, reject invalid or non-finite numeric values where applicable, and use clear errors.
- Follow ADR-001 for deterministic virtual time in seconds, event priorities, same-timestamp phases, and sequence-number tie-breaking. Use explicit seeds for stochastic workloads and record the seed and scenario configuration. Identical inputs and seeds must yield reproducible event sequences.
- Apply ADR-001 CPU invariants. Concurrent reservations must stay within nominal destination capacity. A running allocation stays fixed throughout compute and is released exactly once. Verify available capacity stays non-negative. Review detailed CPU, scheduling, and pipeline proposals before implementing behavior that depends on them.
- Use unit tests for domain and component invariants, integration tests for cross-component behavior and timing or resource contention, and system tests for supported end-to-end scenarios and reproducibility. Add or update the tests needed for changed behavior. Run relevant checks and report the actual outcomes and any verification gaps.
- Preserve research integrity. Record configurations, seeds, revision, methodology, and evidence for reported experiments. Disclose limitations and failed runs relevant to the conclusions. Never fabricate results or claim performance gains without supporting measurements.
- Keep secrets out of tracked files, logs, artifacts, and prompts. Use approved secret stores or environment variables and grant the minimum access needed. Report suspected exposure to the owner without repeating the secret.
- Use a focused branch and pull request for review. Keep changes traceable to the assignment and acceptance criteria. Preserve other contributors’ work and obtain human approval before committing or pushing. A merge requires explicit authorization.

## Documentation and handoff

Keep affected documentation and progress evidence aligned with verified behavior and decision status. Request authorization for updates outside the assignment scope. At handoff, identify changed files, summarize verification, and disclose assumptions, blockers, unresolved decisions, and incomplete work. Follow the [development workflow](docs/development/workflow.md) for review and delivery.
