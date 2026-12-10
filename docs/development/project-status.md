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
| EP-010 | Delivered | Architecture-driven README, reproducible CLI instructions, and verified demo results. EP-010B returned APPROVE WITH MINOR COMMENTS with zero blocking findings. PR #7 merged at `b4f42b7`. |
| EP-011 | Delivered | Static routes and directional durations under ADR-006. PR #8 merged at `2217552`. |
| EP-012 | Delivered | Shared local, edge and cloud execution, immutable stage snapshots, diagnostic feasibility estimates, and fault-injection regression tests. PR #9 merged at `1fbdf0f`. |
| EP-013 | Delivered | Research scenario and result JSON v2, strict metrics, seeded workloads, baseline policies, action validation, and paired experiments with provenance. PR #10 merged at `98762fb`. |
| EP-014 | Delivered | Arrival-stepped Gymnasium environment, masked CPU DQN, and a paired held-out experiment. PR #11 merged at `a442b61`. |
| EP-015 | Delivered | Analytical energy accounting and a 400-run, validation-selected DQN comparison across workload and learner seeds. PR #12 merged at `c433e59`. |
| EP-016 | Delivered in PR #13 at `5e2ed1c` | Versioned API, durable execution history, reconstructed replay, research archive, architecture workspace, and local React research console. |
| EP-017 | Delivered in PR #14 at `f0f3f10` | Loopback hosted access control and verified release preparation. Internet ingress and v1.0.0 publication require separate approval. |
| Cloud deployment | PR #15 and PR #16 merged. | The owner reported successful production baseline and optimized DQN simulations after the Railway build fix. Full provider acceptance for ADR-016 is pending. |
| EP-019 | Merged in PR #17 at `45378a9`. Full provider acceptance remains open. | Public walkthrough, replay, visitor-owned export and research evidence verified locally. Local laboratory Overview Lighthouse performance scored 100 desktop and 99 mobile, with accessibility 100 in both profiles. [Implementation and verification](ep-019-product-experience.md) |
| EP-020 | Independent review complete | Copilot returned **APPROVE WITH MINOR COMMENTS**, with zero documentation delivery blockers. The final pass corrected EP-015 arrival-step terminology and clarified candidate wheel provenance. Publication requires a freshly built and verified wheel from the exact final tag and owner authorization. [Acceptance record](ep-020-release-acceptance.md) |
| Later milestones | Proposed | [Hardware integration, real-time intelligence and distributed orchestration](../../ROADMAP.md). |

EP-017 was delivered in PR #14 at `f0f3f10e118fbdd83b6bd7632ebaa755604c9e03`. Cloud deployment support was merged in PR #15 at `059c162`.

## Architecture register

| Component | Implemented responsibility |
| --- | --- |
| Domain models | Define immutable task, destination, tier, reservation, and lifecycle representations with domain validation. |
| CPU Resource Manager | Owns per-destination capacity accounting, fixed-tier grants, and deterministic reservation IDs and release outcomes. |
| Discrete-event engine | Owns virtual time, the event calendar, phase barriers, and insertion-order tie-breaking. |
| FIFO scheduler | Owns waiting queues, head-only dispatch, expiration, and provisional finalization or rollback. `release_completed(reservation_id: str) -> ReleaseOutcome` forwards validated completion release requests to the CPU Resource Manager and requires any provisional dispatch to be resolved first. |
| Execution pipeline | Runs explicitly assigned local, edge and cloud workloads through a shared lifecycle and exposes immutable stage snapshots. It preserves provisional dispatch rollback and releases CPU before remote download. The local adapter exposes the original Python APIs and snapshot fields. |
| Remote feasibility | Projects delivery from current reservations, FIFO entries and known active uploads at admission and dispatch. Estimates distinguish predicted lateness from unavailable timing and have no effect on scheduling. |
| Standalone network model | Validates configured local-to-edge/cloud links, exposes ordered immutable route snapshots, and independently calculates upload and download durations. |
| Research simulator application | Runs v2 explicit and policy-selected tasks over the same pipeline, validates terminal metrics, and exports paired runs with effective scenarios and source provenance. See the [research simulator formats and commands](../interfaces/research-simulator.md). |
| Baselines and safety | Selects actions at arrival using read-only state. Shared validation checks action structure, route and intrinsic timing. FIFO and the CPU manager handle contention. |
| RL environment and DQN | Pauses at arrivals, encodes visible state and hard-valid actions, and accounts for terminal rewards through the shared simulator. The CPU learner and comparison CLI export seeded experiment evidence and model provenance. |
| Local simulator application | Loads validated, ordered scenario inputs, creates one fresh pipeline per run, aggregates timing and outcome metrics from immutable snapshots, and exposes a CLI with optional deterministic JSON export. See the [local simulator formats](../interfaces/local-simulator.md). |
| Research console | Submits bounded v2 experiments to the existing research execution APIs, persists lifecycle and results in PostgreSQL, and displays task, policy, energy, and offline training evidence. [Console interface and startup](../interfaces/console.md) |

| Decision | Status |
| --- | --- |
| [ADR-001](../decisions/ADR-001-simulation-model.md) | Accepted |
| [ADR-002](../decisions/ADR-002-cpu-resource-model.md) | Accepted |
| [ADR-003](../decisions/ADR-003-task-scheduling-policy.md) | Accepted |
| [ADR-004](../decisions/ADR-004-rl-observation-action-space.md) | Accepted within the reviewed EP-014 scope. |
| [ADR-005](../decisions/ADR-005-task-execution-pipeline.md) | Proposed overall. Deterministic local and remote subsets approved. |
| [ADR-006](../decisions/ADR-006-network-communication-model.md) | Accepted for the standalone network model. |
| [ADR-007](../decisions/ADR-007-research-scenarios.md) | Proposed for owner review. |
| [ADR-008](../decisions/ADR-008-research-metrics.md) | Proposed for owner review. |
| [ADR-009](../decisions/ADR-009-baseline-policy-safety.md) | Proposed for owner review. |
| [ADR-010](../decisions/ADR-010-rl-environment-reward.md) | Accepted within the reviewed EP-014 scope. |
| [ADR-011](../decisions/ADR-011-dqn-training-evaluation.md) | Accepted within the reviewed EP-014 scope. |
| [ADR-012](../decisions/ADR-012-analytical-energy-accounting.md) | Accepted within the reviewed EP-015 scope of synthetic active-stage energy accounting. |
| [ADR-013](../decisions/ADR-013-console-modular-monolith.md) | Accepted within the verified EP-016 trusted-local, single-API, single-operator scope. |
| [ADR-014](../decisions/ADR-014-console-postgresql.md) | Accepted within the verified EP-016 trusted-local, single-API, single-operator scope. |
| [ADR-015](../decisions/ADR-015-hosted-security.md) | Accepted within the verified EP-017 single-operator, hosted-security, and loopback-staging scope. |
| [ADR-016](../decisions/ADR-016-cloud-demo.md) | Proposed. Public behavior sampled live and provider sign-off outstanding. [EP-020 acceptance](ep-020-release-acceptance.md). |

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
- Static Mermaid inspection passed. Visual inspection of all three diagrams on GitHub was requested before merge. This record contains no visual verification evidence.
- EP-017 verified clean-environment package installation and closed QA-009-05.

### EP-011 review and validation

- EP-011A produced the network architecture proposal.
- EP-011B returned **APPROVE WITH MINOR COMMENTS** for the standalone model with no blocking findings and **NOT READY FOR IMPLEMENTATION** for generalized remote execution. The reviewer independently recalculated analytical references A–M.
- EP-011C/D records owner approval and implements the standalone model. Local tests cover the network portions of A, B, C, E, F, K, and L. Case F verifies repeatable interleaved duration lookups. Concurrent transfer lifecycle behavior remains outside this validation.
- Local validation passed Ruff lint and formatting and all **270 tests**, including 53 new network tests. Statement coverage was **991/1014 (97.73%)** overall and **104/104 (100%)** across networking. Two installed CLI runs reproduced the baseline output and byte-identical JSON.

- The EP-011 implementation review returned **APPROVE WITH MINOR COMMENTS**, with zero blocking findings. In EP-011F the owner approved delivery and accepted both findings as documented limitations. QA-009-03 records the binary64 input boundary and future parser responsibility. The Case F description records the scope of its repeatability check. PR #8 merged at `2217552`.

### EP-012 implementation, validation and review

- The Python API accepts explicit assignments through `edgepilot.simulation.execution.ExecutionPipeline`. Task snapshots record transfer tokens, stage timestamps and admission and dispatch estimates. The existing `LocalExecutionPipeline` adapter continues to serve scenario JSON v1, metrics, the CLI and result JSON v1.
- On Python 3.11, Ruff lint and formatting, Git whitespace checks, and **294 tests** passed. This includes the 270 baseline tests and 24 new integration cases. Statement coverage was **1227/1257 (97.61%)** overall, **361/385 (93.77%)** for the execution core, **61/64 (95.31%)** for feasibility, and **44/44 (100%)** for the local adapter.
- The mixed synthetic fixture starts three 100-cycle tasks at 0 s with Medium allocations. Nominal local, edge and cloud capacities are 100, 200 and 400 cycles/s. Each task has 80 input bits and 40 output bits. Edge upload and download take 2 s and 1 s. Cloud upload and download each take 3 s. Expected deliveries of 2, 4 and 6.5 s matched observed results. The fixture uses no randomness and verifies event replay and final resource restoration.
- The local demo result JSON matched the baseline byte for byte. Its SHA-256 was `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`.
- Fault injection covers uncertain release and rollback, failed and partial event publication, and partial enqueue. The independent review returned **APPROVE**, with zero blocking or non-blocking findings. The review confirmed 294 passing tests, 1227/1257 statement coverage (97.61%), exact preservation of the local CLI JSON hash above, and closure of QA-008-04 and QA-008-05. The owner approved delivery.

### EP-013 validation and review

- All **330 tests** passed on Python 3.11.15, including the original 294. Statement coverage was **1729/1805 (95.79%)**. Ruff lint and formatting and Git whitespace checks passed.
- The installed v1 CLI reproduced the expected SHA-256 `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`. The installed v2 CLI reproduced 2, 4, and 6.5 s deliveries and restored the three nominal CPU pools.
- The [paired baseline experiments](ep-013-baseline-results.md) ran four workload profiles, two infrastructure conditions, and three seeds. All eight comparison exports reproduced byte for byte and preserved the source revision and dirty status.
- Independent review returned **APPROVE WITH MINOR COMMENTS**, with zero blockers. It reproduced **192 simulations** and verified **330 passing tests** and **95.79% statement coverage**. The owner approved delivery. PR #10 merged at `98762fb`.

### EP-014 validation and review

- The [CPU training and held-out evaluation record](ep-014-dqn-results.md) reports 128 episodes, 4,096 training decisions, and the paired comparison with four baselines. DQN trailed earliest-delivery on aggregate completion and deadline misses.
- All **345 tests** passed on Python 3.11.15, including all 330 checkpoint tests. Statement coverage was **2,213/2,313 (95.68%)**. Locked uv sync, Ruff lint and formatting, and Git whitespace checks passed.
- The installed v1 local CLI preserved the reference SHA-256 `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`.
- Independent review returned **APPROVE WITH MINOR COMMENTS**, with **zero blocking findings**, and independently reproduced the training and held-out evaluation results. The minor documentation finding was resolved by stating the baseline CPU tiers and explaining that the comparison evaluates joint destination and resource-allocation policies. The owner approved delivery and accepted ADR-004, ADR-010, and ADR-011 within the reviewed EP-014 implementation scope. PR #11 merged at `a442b61`. This record has no separate EP-014 GitHub CI verification.

### EP-015 validation

- The [research record](ep-015-research-results.md) reports 21 fits and 400 paired simulations across five fresh workload seed blocks and three learner seeds. The selected DQN completed **89.51%** of submissions with **23.75%** deadline misses. The EP-014 reference configuration averaged **86.93%** completion and **26.61%** misses. Earliest-delivery led with **98.83%** completion and **14.61%** misses.
- The study exports analytical mobile and remote energy, resource metrics, and full run and checkpoint provenance. The owner accepted ADR-012 within the reviewed synthetic active-stage energy accounting scope and authorized delivery.
- Local validation passed **361 tests** with **2,443/2,571 (95.02%)** statement coverage, Ruff lint and formatting, and Git whitespace checks. The installed v1 export retained its reference hash. EP-015 GitHub CI verification remains pending.

- Independent Copilot review returned **APPROVE**, with zero blocking and zero non-blocking findings. It confirmed all **361 tests**, including the original 345, and **2,443/2,571 (95.02%)** statement coverage. It verified all 21 checkpoint hashes, the protocol and selection digests, the training, validation, and final split, and the v1 reference hash. All 400 final runs replayed with identical non-timing fields. The reviewer independently recalculated the reported metrics and variability, including energy across 12,800 task snapshots.

### EP-016 local validation

- Python 3.11.15 passed **369 tests**, including all 361 checkpoint tests, with **3,038/3,221 (94.32%)** statement coverage. The v1 CLI export retained SHA-256 `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`.
- PostgreSQL 14 passed Alembic upgrade and schema drift checks. Console tests covered durable results across restart, interrupted and queued run recovery, capacity, timeout, unavailable models, failed execution, both trusted EP-015 DQN identities and actual artifact reads.
- The locked frontend passed lint, TypeScript, Node tests, npm audit, and production build. Chrome browser tests exercised explicit local, edge and cloud execution and reopening stored results. The EP-015 comparison, training and energy charts rendered from the real ignored outputs.
- Docker Compose built and started the console with PostgreSQL 16.15. Alembic reported no schema drift. Both Chrome smoke tests passed through the nginx proxy, and a stored result was byte-identical after restarting the API container. The build used the current application and deployment files with the checkpoint README as build metadata to reuse the dependency layers. A separate 390-pixel Chrome check passed for the dashboard and scenario form.
- Ruff, lockfile and Git whitespace checks passed. GitHub CI, independent review and owner approval remain pending.

### EP-016B product experience refinement

EP-016B redesigns the console within EP-016. It introduces a shared graphite and Inter design system, dataset-aware overview, Simulation Lab, interactive infrastructure, task inspection, policy metrics and variability, learner analytics, modeled energy analysis, and filtered history with result export. The training report projection exposes recorded before/after validation samples. The simulator, learning engine, energy accounting, checkpoint identities and persistence contracts remain under their existing contracts. ADR-013 and ADR-014 were Proposed at this checkpoint.

- All **369 Python tests** passed against the isolated PostgreSQL test database, with **3,045/3,228 statements covered (94.33%)**. The legacy CLI SHA-256 remained `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`.
- Ruff, locked dependencies, frontend lint, TypeScript, four frontend tests, npm audit, production build and Git whitespace checks passed.
- Compose built directly from the candidate checkout with PostgreSQL 16.15 and Alembic reported no schema drift. All five Chrome tests passed, including persisted submission, JSON export, genuine EP-015 findings, and nine rendered views at 1440, 1920 and 390 pixels. A completed result remained byte-identical across the API restart. Screenshots were saved in the ignored `artifacts/ep-016b/final/` directory. GitHub CI and independent and owner reviews are pending.

### EP-016C product craftsmanship

EP-016C refines the existing console for independent review. The overview opens on genuine EP-015 evidence when available, compares optimized and reference DQN rates in percentage points, and retains persisted-run inspection. The lab distinguishes draft and validated inputs from stored results. Infrastructure and task views use recorded destinations, CPU metrics, assignment events and virtual timestamps. Policy whiskers represent sample standard deviations. Training shows raw values and a 20-episode trailing mean, and energy compares recorded study aggregates for completion and modeled joules. The history preview reads existing run detail and result endpoints.

The pass uses the existing frontend dependencies and API contracts. Research source, frozen artifacts, trusted checkpoints, and the database schema were preserved. ADR-013 and ADR-014 were Proposed at this checkpoint.

- Python regression passed all **369 tests** with **3,045/3,228 statements covered (94.33%)**. The legacy CLI export retained its reference SHA-256. Ruff, locked dependency validation, frontend lint, typecheck, seven unit tests, production build, npm audit and Git whitespace checks passed.
- The final Compose build passed five Chrome interaction and capture tests with genuine EP-015 artifacts. A separate Compose instance using the same images and an empty artifact mount passed the missing-artifact check. All nine pages were inspected at 1440, 1920 and 390 pixels with keyboard checks and no document overflow. The 27 screenshots are under the ignored `artifacts/ep-016c/` directory.

## Outstanding technical debt

| ID | Follow-up | Status |
| --- | --- | --- |
| QA-008-04 | Add a focused regression test for a mismatched provisional dispatch entry or grant identity. | Closed in EP-012 with mismatched task and reservation identities. |
| QA-008-05 | Add a focused regression test for an exception during normal reservation release. | Closed in EP-012 with an exception after release mutation. |
| QA-009-01 | The public metrics aggregator accepts inconsistent completed snapshots with missing terminal timestamps. Resolve before generalized evaluation framework integration. | Open for the legacy API. Strict v2 aggregation rejects this case and has regression coverage. |
| QA-009-02 | The public scenario parser accepts bytes through `json.loads` despite its declared `str` interface. Add an explicit type guard during the next configuration validation enhancement. | Closed locally in EP-013. The parser rejects non-string inputs and has a bytes regression test. |
| QA-009-03 | Large integer scenario timestamps may lose precision during float normalization. The format documents effective normalized values. The standalone network API accepts Python integers and floats and normalizes them to binary64. Precision lost before a value reaches this API cannot be recovered, including a positive source value already rounded to zero. A future scenario parser must validate source numbers before lossy normalization according to an approved numerical contract. Resolve scenario timestamp normalization before research workload generation. | Closed locally for research inputs. V2 validates source precision for all timestamps. V1 rejects inexact integer-valued timestamps and retains fractional normalization. |
| QA-009-04 | Result payloads omit source revision provenance. Establish revision and experiment metadata tracking before reproducible research experiments. | Closed locally for paired experiments. Each run records effective inputs, seed, policy, revision, dirty status, and source digest. V1 export retains its original schema. |
| QA-009-05 | Built EdgePilot 1.0.0 as a wheel, installed it in a fresh Python 3.11 environment with hash-locked CPU dependencies, confirmed metadata and entry point, and reproduced the legacy JSON SHA-256. | Closed in EP-017 candidate |

## Deferred functionality and research limitations

- Remote execution is available through Python and the v2 CLI. Schema v1 continues to support the legacy local format.
- The static network assumes independent directional transfer durations. Modeled stage failures, shared bandwidth contention, and retransmission remain deferred.
- Feasibility estimates use known work at the time of prediction. Future arrivals can change actual dispatch and delivery times.
- The accepted RL observation is partially observable. Richer queue features, an action-conditioned wait feature, and validation outside the training scenario families remain open.
- Analytical energy uses synthetic active-stage power assumptions under ADR-012. Hardware calibration and shared-link or idle-energy attribution remain open.
- Synthetic CPU rates are model assumptions. The reported DQN results describe the seeded synthetic benchmark. Hardware performance and broader generalization require separate evidence.

### EP-016 consolidated presentation candidate

The consolidated black workspace includes the research overview and policy scorecard, Simulation Lab, Infrastructure Explorer, Task Explorer, recorded replay, Experiment History, Policy Benchmarks, Training Analytics, Energy Analysis, Architecture with the 14 ADRs recorded at the EP-016 checkpoint, and Research & About. The historical archive reports published EP-013, EP-014 and EP-015 studies separately from persisted simulations. Synthetic workloads and infrastructure limit generalization, energy is analytical active-stage accounting, and replay reconstructs task-stage boundaries from stored snapshots.

GitHub Copilot returned **APPROVE WITH MINOR COMMENTS** and found no blocking implementation defects. It confirmed frontend integration, selected-run continuity, replay reconstruction, DQN dimensions and action ordering, architectural contracts, historical values, and genuine EP-015 results. Its three core browser checks, one missing-artifact check, and legacy CLI hash check passed. The independent review did not include the final Compose rebuild or the complete responsive suite.

Copilot found that the API lacks authentication and authorization. Reachable clients can submit runs and read stored experiments. EP-016 is a trusted-local, single-operator workspace. Runtime inspection confirmed that the web proxy alone publishes a port, bound to `127.0.0.1`, and that the API and PostgreSQL have no host port bindings. Default CORS granted no access to the test origin. Public deployment remains blocked under EP-017 pending access control, isolation, artifact integrity, retention, and resource-abuse protections.

ADR-009 now records ADR-004 as Accepted within the EP-014 scope. The owner accepted ADR-013 and ADR-014 within the verified trusted-local, single-API, single-operator scope. The subprocess provides a time-bounded process boundary without a security isolation guarantee. The persistence contract covers committed results, queued recovery, and interrupted claims with one API service per database. Multi-API deployment, public security, backups, and retention are outside the verified scope.

#### Final local verification

- `uv lock --check` resolved 44 locked packages and `uv sync --locked --all-groups --check` required no changes. Ruff lint passed and the format check accepted all 96 files.
- Python 3.11.15 passed **369 tests**, including all four integration tests against an isolated PostgreSQL 14.24 database with genuine EP-015 reports and both trusted checkpoints. Statement coverage was **3,045/3,228 (94.33%)**. The Starlette TestClient emitted one deprecation warning. The v1 CLI export retained SHA-256 `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`.
- With Node 22.23.2, `npm ci`, lint, TypeScript, **10 frontend unit tests**, the production build, and `npm audit` passed. npm reported zero vulnerabilities and flagged the locked ESLint version as deprecated. Vite warned about the size of the Plotly chunk.
- The exact application source built and started in the isolated `edgepilot-ep016-final` Compose project at <http://127.0.0.1:18086>. PostgreSQL 16.15 and the API were healthy. On both PostgreSQL versions, Alembic reached `0001_console_runs` and reported no new upgrade operations. A completed JSON result was byte-identical after restarting the Compose API.
- All **7 Playwright tests** passed across the two isolated Compose projects. The primary stack passed three interaction tests and three responsive inspections covering all 11 views at 1440, 1920 and 390 pixels. The empty-artifact stack passed the missing-data test. Additional browser checks passed for replay playback, pause, stepping, keyboard seeking, filters, and run-specific task navigation, plus the 14 ADR entries present at that checkpoint and all six published rates. The browser showed optimized DQN at **89.51% / 23.75%**, reference DQN at **86.93% / 26.61%**, and earliest delivery at **98.83% / 14.61%** for completion and deadline misses, respectively.
- Git whitespace checks passed for tracked, staged, and 54 untracked files. The 33 screenshots and coverage XML are saved under ignored `artifacts/ep-016-final/`. PR #13 subsequently merged at `5e2ed1c`.

### EP-017 release candidate

EP-017 adds a hosted mode with one revocable operator session, an anonymous approved-evidence surface, server-side route protection, TLS termination, bounded ingress and execution, and an operator-managed database volume. Trusted-local Compose remains loopback-only. The owner accepted ADR-015 within the verified single-operator, hosted-security, and loopback-staging scope. Source and model training outputs from EP-015 were preserved.

- The full Python suite passed 374 tests with 93.14% statement coverage against an isolated PostgreSQL database, including the original EP-015 exports and both seed-17 checkpoints. Alembic reported no schema drift.
- The clean wheel installation imported EdgePilot 1.0.0 outside the checkout, validated dependency compatibility and reproduced legacy CLI SHA-256 `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`.
- Frontend lint, typecheck, ten unit tests and production build passed. npm audit reported zero vulnerabilities. Chromium verified and captured all eleven views at 390, 1440 and 1920 px. The README shows screenshots from the actual release-candidate console.
- Both final Compose profiles completed migration and reported healthy with fresh verification storage. Only nginx published loopback ports. Chromium passed six trusted-local checks, one unavailable-artifact check, and one hosted HTTPS access-control check. HTTPS acceptance also verified proxy throttling, request size, CSRF, logout, approved DQN inference, and rejection of altered report bytes.
- A PostgreSQL dump restored into an isolated database with a hosted DQN result matching the stored result. The tested Compose URLs were `http://127.0.0.1:18177/` and `https://localhost:18447/` with a staging certificate.
- The owner approved the eleven-file evidence inventory for local preparation. External publication requires separate authorization. Before public deployment, select and size a host, configure DNS and TLS, and rehearse a restore with the final persistence and backup policy. No public deployment or release publication occurred.

### EP-017 independent review and final corrections

GitHub Copilot returned **APPROVE WITH MINOR COMMENTS** with zero blocking implementation defects. The locked sync replaced the stale installed EdgePilot 0.1.0 metadata with 1.0.0. `uv lock --check`, `uv sync --locked --all-groups`, and `uv sync --locked --all-groups --check` passed. The installed CLI remained functional and reproduced the legacy JSON hash.

Staging CI and the runbook now grant key access to nginx UID 101 using an ACL. A fresh loopback hosted stack verified nginx ran as UID/GID 101, could read the key, and completed a trusted-certificate readiness check. The key had a `0640` ACL mask with no owning-group or other access. Only the changed web image was rebuilt. One focused Playwright test passed with disposable credentials, covering approved evidence, anonymous denial, sign-in, simulation submission, private result retrieval, sign-out, and rejection of the captured session cookie after revocation. The isolated stack was stopped and its test database retained. Frontend lint and typecheck, all ten frontend unit tests, the web production build, Ruff, and Git whitespace checks passed.

The 11 inventoried files matched SHA-256 and total 29,262,260 bytes before packaging. Both seed-17 checkpoint identities matched the selection and loaded with the weight-only reader. Inspection of report fields and checkpoint metadata found synthetic experiment records and research provenance, with no private experiment history, credentials, or personal data identified. Raw research records remain necessary for the frozen inventory and offline reproduction. The public console serves projections and the curated demonstration.

The architecture register displays the owner-accepted ADR-015 scope. Public deployment approval is separate and depends on the host and operational gates in the [deployment runbook](deployment.md). The established evidence remains 374 Python tests and 3,152/3,384 statements covered (93.14%), eight browser checks, both Compose modes, clean wheel installation, and a PostgreSQL dump and isolated restore.

### EP-017 owner acceptance and source delivery

The owner accepted EP-017 and ADR-015 within the verified single-operator, hosted-security, and loopback-staging scope. The owner approved preparation of the eleven-file EP-015 inventory and delivery of the source on `feat/v1-release`. This approval preceded the PR #14 merge. External asset publication and opening internet ingress require separate approval.

Final focused checks reconciled all fifteen ADR statuses, passed frontend lint and typecheck, ten frontend unit tests, 77 focused Python unit tests, Ruff, and Git whitespace checks. The curated public demonstration matched the deterministic CLI export. The locally prepared research archive contained exactly the eleven approved files, all matching the unchanged manifest. The final wheel's metadata, CLI entry point, and internal file hashes were verified. Installation into a clean environment reproduced the legacy CLI SHA-256.


### PR #15 cloud deployment verification

PR #15 added visitor-owned preset simulations to the existing hosted console. The deployment design uses a Vercel same-origin Node gateway, one Railway FastAPI process and elected dispatcher, private PostgreSQL and a separately pinned EP-015 startup archive. See the [proposed decision](../decisions/ADR-016-cloud-demo.md) and [provider runbook](cloud-deployment.md).

- All **386 Python tests** passed against an isolated PostgreSQL 14.24 database with the approved archive provisioned. The suite exercised both CPU DQN checkpoints, cross-visitor and private-run isolation, shared queue saturation, concurrent admission at the global quota, retention, dispatcher handoff, interrupted recovery and artifact rejection. Concurrent Alembic upgrades from revision `0001_console_runs` preserved its private row. The downgrade guard rejected removal of the ownership column with visitor rows present, and `alembic check` found no schema drift.
- The repository-root API Docker image built with the locked dependencies. A disposable container reported UID 10001, PyTorch `2.8.0+cpu` and CUDA unavailable. The image was approximately 286 MB as reported by Docker. The CPU PyTorch import reached approximately 211 MiB peak resident memory inside a one-vCPU, one-GiB container.
- A clean locked npm install, lint, TypeScript build and **10 frontend unit tests** passed on Node 22.23.2. **Two Chromium tests** passed with production static assets, the Node gateway, Railway launcher, authenticated artifact download and PostgreSQL behind loopback TLS. They exercised anonymous optimized inference and result views, operator cookie forwarding, independent browser denial and direct API rejection. The test harness emulated the Vercel rewrite.
- Both existing Compose profiles ran in isolated projects with PostgreSQL 16, the migrated API and nginx reporting ready. Two trusted-local Chromium workflows and one existing hosted HTTPS workflow passed, including private experiments and approved EP-015 views. Verification containers were stopped after the checks.
- The legacy CLI reproduced SHA-256 `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`. Ruff lint and formatting passed. The test tooling reported the existing Starlette TestClient deprecation, locked ESLint deprecation and Plotly bundle-size warning.
- Independent GitHub Copilot review returned **APPROVE WITH MINOR COMMENTS**, with zero blocking findings. The owner verified all three checksums in `artifacts/ep-017-v1.0.0.AYpxwS/` for the wheel, EP-015 archive, and manifest. The local artifact availability concern is resolved.
- The owner authorized committing and pushing the source. ADR-016 remains Proposed pending actual Vercel and Railway verification and final owner acceptance.
- GitHub Actions runs the Railway migration entry point against PostgreSQL, the artifact-independent console regressions, and a gateway check that preview API access fails closed. Checks requiring the private approved archive remain in the local deployment verification procedure.
- The local verification left Vercel routing, preview isolation, cookie and cache behavior at the provider edge, WAF, Railway private DNS, billing controls, live deployment handoff and production backup/restore for provider acceptance.

### Railway production build validation

- After PR #15 merged, the [Vercel frontend](https://edgepilot-livid.vercel.app) was deployed, the private Blob archive was provisioned, Railway PostgreSQL was online, and all 13 backend variables were configured, as reported by the owner.
- Railway rejected `deploy/api.Dockerfile` during validation with `dockerfile invalid: flag '--mount=type=cache,id=edgepilot-uv,target=/root/.cache/uv' is missing the cacheKey prefix from its id` at lines 7 and 13. Both steps now use `uv sync --no-cache` with their existing locked install flags. This avoids retaining uv package caches and keeps the image portable across Railway and Docker Compose. [Railway Dockerfile cache mount requirements](https://docs.railway.com/builds/dockerfiles#cache-mounts)
- The corrected API image built locally. An offline container imported EdgePilot 1.0.0 and PyTorch 2.8.0+cpu under Python 3.11.16 as `console` (UID 10001), with CUDA unavailable. Both launcher subcommands exposed help. The launcher verified the pinned EP-015 archive, rejected an invalid archive, and passed port 8123 and the default 8000 to an intercepted Uvicorn invocation. Both Compose configurations and Git whitespace checks passed. Live Railway verification remains pending.
