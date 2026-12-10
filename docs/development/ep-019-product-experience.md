# EP-019 product experience and runtime quality

Base revision `5b3c5a3` on `feat/product-experience`. Review requires owner visual acceptance. ADR-016 is Proposed. v1.0.0 is the planned first stable simulation release.

## Design decisions

The previous overview led with aggregate metrics and could leave an empty topology panel on a first visit. It now leads with the decision the simulator studies and links to a preset experiment, the bundled recording and the held-out comparison. A selected run has its own outcome, capacity and allocation section. The EP-015 panel retains the optimized/reference DQN deltas and the stronger earliest-delivery comparator.

The shell uses Inter, warm ivory on olive-neutral surfaces, brass actions and focus, and sage for successful outcomes and active compute. The custom mark, tier colors, and stage colors tie the shell to replay and task inspection. Desktop uses a grouped navigation rail. Tablet and mobile use a labeled page selector. Explicit pressed states, keyboard targets and textual labels accompany color and motion.

Simulation Lab explains the chosen profiles, repeatable workload seeds, policy identities and access restrictions. It reports queued and running states from the API and provides direct navigation to completed results. Visitors can download completed results through the existing API route for their own browser cookie. A visitor result link retains its ownership context across related views. Private history and custom JSON retain operator authorization.

Replay uses the public explicit recording or the selected persisted run. At each recorded boundary, the topology marks transfers on their configured device-to-edge or device-to-cloud routes. CPU use counts fixed grants during half-open compute intervals. The inspector and ledger retain zero-duration markers, unknown intervals and terminal outcomes. Speed controls change the delay between recorded boundaries. Route animation illustrates direction and respects reduced-motion settings. Task Explorer uses those same stage spans on a shared run axis, with a selected-task view and deadline marker.

The research plots retain Plotly and genuine EP-015 evidence. Plot panels respond to container width. The benchmark retains population descriptions, units and sample standard deviation. Training presents recorded optimizer and validation evidence. Energy reports synthetic active-stage estimates under ADR-012. The architecture workspace retains the sixteen recorded statuses and provides four downloadable diagrams for the system, lifecycle, DQN and deployed service relationships.

## Runtime experiment

The owner reported 3.8 s for earliest delivery and 18.165 s for optimized DQN in production, each with 32 completions and zero deadline misses. The optimized DQN observation leaves 1.835 s under the current 20 s execution limit.

Local profiling used clean child processes running the console worker under Python 3.11, a compute-heavy balanced scenario with workload seed 17 and 32 tasks, inference seed 0, and the frozen `lower-learning-rate-17.pt` checkpoint. OpenMP, MKL and OpenBLAS each used one thread. The subprocess measurements include Python startup, imports, provenance verification, execution and JSON serialization. Separate instrumentation timed worker imports, inference imports, first and second checkpoint loads, and one greedy episode with scenario generation. These are single local observations from each revision with ordinary machine contention. The profiling script and raw timing output are under `artifacts/ep-019/`.

| Local measurement | Baseline | EP-019 |
| --- | ---: | ---: |
| Worker module imports | 0.330 s | 0.321 s |
| Earliest-delivery subprocess | 0.464 s | 0.433 s |
| Optimized DQN subprocess | 2.563 s | 1.610 s |
| Inference imports | 0.750 s | 1.385 s |
| First checkpoint load | 0.545 s | 0.006 s |
| Second checkpoint load | 0.002 s | 0.002 s |
| Greedy episode and workload generation | 0.018 s | 0.021 s |

The cold checkpoint load constructed Adam even though greedy inference uses only the network. EP-019 initializes Adam on first use and retains the same optimizer and parameters on subsequent calls. The Python suite covers updates, target synchronization and checkpoint round trips. The sorted, complete simulation payload hashes matched before and after for earliest delivery (`a47548564d59004d738ba22170242629ed75a15d32b56e59983f90c9c7684bb4`) and optimized DQN (`93c70d947690a8fe79d9ff74dda0e8fb23e70c2b83c429538bed02f3ba78f9c2`). The worker boundary, 20 s cloud timeout, checkpoint reader, weights and simulator contracts retain their existing behavior.

Production needs a fresh timing sample after deployment is authorized. Local process times do not establish Railway cold-start latency, provider scheduling variance or production headroom.

## Verification and assets

- Python 3.11 with PostgreSQL 14.24 and the pinned EP-015 archive passed 386 tests. Ruff lint and format checks and Git whitespace checks passed. The suite reported the existing Starlette HTTP client deprecation warning.
- Node 22 lint, TypeScript, 11 unit tests and the production build passed. The existing Plotly lazy-loaded chunk exceeds Vite's size warning threshold.
- The loopback HTTPS cloud harness passed both Chromium workflows. Two local optimized DQN submissions completed 32/32 tasks with zero deadline misses and persisted worker times of 1.536 s and 1.472 s. Downloaded JSON matched the visitor's run, another browser received 404 for the demo result, the anonymous private result route returned 401, and the operator session reached private history through the gateway.
- The screenshot suite passed at 1440, 768 and 390 px with real PostgreSQL-backed experiments and genuine EP-015 reports. A separate empty-artifact browser run passed. Visual inspection covered all eleven views at each width. Keyboard checks exercised skip-to-content, topology selection, replay scrubbing and narrow navigation. Six representative foreground and background pairs measured 7.12:1 to 15.52:1 contrast. A screen-reader audit and cross-browser visual review remain open. Baseline captures are under `artifacts/ep-019/before/`. Updated captures are under `artifacts/ep-019/after/{1440,768,390}/`. Each size includes the eleven populated views and the bundled replay. The public landing view and completed visitor DQN result are under `artifacts/ep-019/after/cloud/`.
- SVGs are in `frontend/public/diagrams/` and the logo and favicon use `frontend/public/edgepilot.svg`. The screenshot folder is ignored by Git. The existing README screenshots, release artifacts and frozen research exports are preserved.

Known limits include virtual replay with no physical telemetry, synthetic energy estimates, horizontally scrollable dense tables, and the need for owner visual acceptance. Proposed extensions include Raspberry Pi deployments, physical edge nodes, real-time telemetry and intelligent orchestration.

## Final release-quality pass

The charcoal-neutral canvas and panels retain ivory text, brass controls and sage execution indicators. The Overview starts with the experiment and bundled replay, followed by the held-out comparison. A stable study layout and shorter copy reduce movement and repeated navigation. Small topologies use 207 px of canvas height in place of the 360 px baseline minimum. Simulation Lab distinguishes scenario validation from submission, reports malformed JSON with actionable feedback, and puts inspection and replay links next to completion. The architecture diagrams, recorded replay model and frozen research evidence retain their existing scope.

### Production-build laboratory measurements

Lighthouse 12.8.2 ran with Headless Chrome 159, cold navigation and standard Lighthouse desktop and mobile simulated throttling. Both builds used Vite preview and the same loopback FastAPI and PostgreSQL instance with genuine EP-015 evidence. The baseline is the owner-reviewed EP-019 working tree before this refinement. Each table entry describes one measurement. Results are laboratory observations. Railway, Vercel and production field performance remain unverified.

| Overview metric | Desktop before | Desktop after | Mobile before | Mobile after |
| --- | ---: | ---: | ---: | ---: |
| Performance score | 86 | 100 | 95 | 99 |
| Accessibility score | 100 | 100 | 100 | 100 |
| LCP | 0.610 s | 0.569 s | 2.719 s | 1.812 s |
| CLS | 0.274 | 0.006 | 0.057 | 0.042 |
| TBT | 0 ms | 0 ms | 2.0 ms | 2.5 ms |
| Initial JavaScript transfer | 102,177 B | 86,303 B | 102,177 B | 86,303 B |

The initial bundle went from 333.87 to 275.83 kB minified and from 101.73 to 85.87 kB gzip. Selective route splitting defers the task and history views, research charts, topology, replay and architecture. Plotly was already absent from the Overview and remains deferred until a chart mounts. Its 1,129.56 kB minified and 377.18 kB gzip chart payload still triggers the Vite size warning. The initial CSS bundle changed from 48.05 to 48.50 kB minified and from 10.31 to 10.38 kB gzip.

The baseline Overview made eight API reads over 11 idle seconds. The refined Overview made three reads for session, readiness and the study. Hidden Simulation Lab no longer loads its policy list. Visible runs poll only while queued or running, with retries for transient failures. Equivalent active statuses preserve existing React state. Periodic readiness retries and hosted operator revocation checks pause with tab visibility and resume on return. Timers, visibility listeners, and active fetches are removed or aborted on teardown. Private cache headers, ownership checks and gateway contracts retain their existing behavior.

Charts update a mounted Plotly instance on control changes. One resize observer per mounted chart handles container size, and teardown disconnects it and purges the plot. The browser test verifies preserved plot DOM across metric changes. Replay caches phase derivation for the current time and clears its timer on cleanup. In a one-off local observation without retained raw timing output, twelve bundled-recording keyboard seeks measured 33.4 to 33.5 ms median and 49.7 to 50.4 ms p95 before and after, including two animation frames and automation overhead. This did not demonstrate a meaningful seek-time change.

### Final regression and release recommendation

- All 386 Python tests passed with isolated PostgreSQL and the pinned EP-015 archive. Existing training update, target synchronization, checkpoint round-trip, masking and both real-checkpoint inference regressions passed. The final earliest-delivery and optimized DQN simulation payload hashes matched both prior runs. Ruff lint and formatting, TypeScript, ESLint, the 11 frontend tests, the production build and Git whitespace checks passed.
- Twelve distinct Chromium checks passed across the populated console, an empty-artifact instance and the loopback HTTPS gateway harness. Checks covered reduced motion, focus visibility, keyboard playback and navigation, deferred chart and policy requests, visibility-aware hosted session polling, visitor-owned export, a separate browser receiving 404, private result denial, and operator access. The HTTPS visitor executed all 32 optimized DQN tasks with no deadline misses. A responsive run overlapped a rebuild of its served output and failed to load a route chunk. All three responsive captures passed against an immutable copy of the final build.
- Visual inspection covered the eleven populated views and bundled replay at 1440, 768 and 390 px, plus the public Overview and completed visitor run. Final captures and contact sheets are under `artifacts/ep-019/final/screenshots/`. The prior baseline and owner-reviewed captures remain available. Raw Lighthouse JSON, build sizes and deterministic payload hashes are under `artifacts/ep-019/final/`.

Recommend owner acceptance of the frontend refinement. Screen-reader testing, cross-browser visual review and production timing remain open. Full provider acceptance is still required for ADR-016, which remains Proposed. Release publication, deployment changes and Git delivery remain with the owner.

### Independent review and branch delivery

GitHub Copilot returned **APPROVE WITH MINOR COMMENTS**, with zero release-blocking findings. The owner approved focused corrections and branch delivery. A visibility return during an active request now queues one fresh check after settlement. The polling loop still suspends in hidden tabs, prevents overlap, and respects teardown. SPA view changes focus the persistent page heading, including while lazy content loads. Initial page loads retain the skip-link tab order. Background refreshes and replay updates preserve focus. The current console documentation lists 16 ADRs, and historical EP-016 counts refer to that checkpoint.

The delivery pass passed 12 frontend unit tests, seven Chromium console checks against a fresh isolated PostgreSQL instance, frontend lint, TypeScript, the production build, Ruff lint and format checks, and Git whitespace checks. The empty-artifact browser case was covered during the previous pass. All 11 local EP-015 files and the release archive matched their pinned digests. Dependency manifests and lockfiles remained unchanged.

The accepted limitations include selective route splitting and a one-off local replay timing observation without retained raw timing output. Screen-reader testing and cross-browser visual review remain open. Production timing and provider acceptance remain release gates. ADR-016 remains Proposed and v1.0.0 remains unpublished.

PR #17 merged at `45378a9`. Subsequent public checks and owner-reported production observations are recorded in [EP-020 release acceptance](ep-020-release-acceptance.md).
