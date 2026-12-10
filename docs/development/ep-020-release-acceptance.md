# EP-020 release acceptance

**Candidate** — `feat/v1-release-finalization`, based on clean `main` and `origin/main` at `45378a9adc49447979417ff7834c950524410d8f` (PR #17). The candidate updates release documentation, screenshots and diagram labels and preserves the EP-019 runtime, dependency locks and frozen research assets.

## Production evidence

Production probes on 2026-12-11 IST used a small set of unauthenticated reads. The scope covers public behavior at the time of the sample.

| Control | Status | Evidence and remaining acceptance |
| --- | --- | --- |
| Source and deployment | Verified GitHub, owner-reported production revision | GitHub confirmed PR #17 merged at `45378a9`. Four PR-head check runs and the separate Vercel commit status succeeded. The merge revision had three successful check runs and two successful commit statuses. The owner reported Vercel production revision `45378a9`. Confirm the currently active revisions and deployment IDs in both providers before sign-off. |
| Vercel routing and dispatcher readiness | Verified live | HTML root and route fallback returned 200. Chromium loaded the production Overview and opened and sought the bundled replay with zero page exceptions. Gateway health, session and dispatcher-aware readiness returned 200. Readiness returned `ready`. |
| Public study and training | Verified live | Benchmark projection and training index returned 200. The benchmark reported 400 runs and matched the pinned final, protocol and selection digests. The training index exposed the six approved report IDs. |
| Headers and cache behavior | Verified live for sampled routes | Vercel served CSP with same-origin connections and denied framing, HSTS with one-year max age, `X-Frame-Options: DENY`, `nosniff` and `Referrer-Policy: no-referrer`. Sampled API successes and denials returned `Cache-Control: private, no-store`. Verify positive operator-session handling with the owner. |
| Direct Railway access | Verified live | Liveness and deployment-ready returned 200. Direct session access returned 403 with `gateway_required`. |
| Visitor ownership | Reported positive, sampled live denial | Owner completed and exported the run below. A cookie-less result read returned 404. Expiry can produce the same response, so this probe alone cannot establish isolation of a present row. The isolated gateway browser test exercises positive and cross-context reads within one run. |
| Operator isolation | Verified anonymous denial | Vercel private history returned 401. Positive production sign-in, protected history, logout and cookie inspection require the owner. |
| Admission quotas and WAF | Local evidence and outstanding provider check | Regression coverage exercises shared active capacity, concurrent global admission and retention. Review the applied Vercel WAF rule in the dashboard and the deployed settings. Use existing counters or logs for limit evidence. |
| Archive provisioning | Verified local archive and live projection | Repository pins and all eleven members verified. Live readiness and public evidence support successful startup. Owner checks the private object and the exact digest in Railway startup records. |
| Handoff and persistence | Local evidence, provider check outstanding | Regression coverage exercises dispatcher overlap and recovery. Review provider logs across a controlled deployment and prove finished-run persistence, queued work preservation with matching source identity, and readiness recovery. |
| Backup, rollback and billing | Outstanding owner evidence | Record an isolated restore, a compatible rollback rehearsal and current spending controls. |
| Error rate and monitoring | Reported historical sample, present rate outstanding | Owner reported 48.6% on a historical six-hour Vercel dashboard window, with the graph declining toward zero. The focused probes returned expected responses and no 5xx. They cannot establish incident resolution or a current aggregate rate. |

### Owner-reported production observations

| Observation | Inputs | Result |
| --- | --- | --- |
| Optimized DQN visitor workflow | Compute-heavy, balanced infrastructure, workload seed 14, inference seed 0, 32 tasks, run `f7615fc4-484c-481e-8090-a95d94cd5474` | 32/32 completed, 0/32 deadline misses, mean virtual delivery latency ≈1.91 s, modeled energy 621.21 J, virtual makespan ≈19.02 s, application wall time 7.772 s, 122 replay boundaries, JSON export succeeded. |
| Earlier DQN execution | Workload seed 17 | 18.165 s wall time. |

The two wall-clock observations used different workload seeds and did not form a controlled benchmark. Virtual time describes simulated events. Wall time measures execution of the application on its host. The [EP-019 record](ep-019-product-experience.md#production-build-laboratory-measurements) reports local Lighthouse laboratory performance scores of 86 to 100 desktop and 95 to 99 mobile. Production field performance remains unmeasured.

## Owner acceptance checklist

1. In Vercel Deployments and Railway deployment history, record active commits, deployment IDs and readiness. Check Railway startup verification against both artifact pins, private database networking, and anonymous denial for the archive object. Check preview gateway isolation.
2. Use one authorized operator session. Verify login, secure cookie attributes, private history headers and logout. During an approved smoke window, exercise the approved reference checkpoint and, if confirming visitor ownership again, use the same unexpired run in its owner browser and a separate profile. Verify one denied wrong-origin write. Use the existing optimized DQN evidence for the prior production run.
3. In Vercel Firewall, record the active production `/api/` rule, its scope and configured limit. In Railway, confirm one API replica, the configured application quotas and resource ceilings. Use existing logs for 429s or the isolated tests for boundary behavior. In Vercel and Railway, confirm the plan, budget or usage thresholds, alert recipients and the scope of any hard stop.
4. In Vercel and Railway logs, record a fresh six-hour window with request totals, status breakdown and gateway/backend correlation. Break out expected authorization and quota responses from unexpected 5xx or timeouts. Compare against the historical window if it is still available and name a responder for alerts.
5. Record successful backup age and an isolated restore with migration revision, finished-run integrity and measured recovery duration. Review a controlled handoff and rehearse rollback in an isolated environment using a compatible code revision, Vercel deployment and pinned archive. Follow the [cloud runbook](cloud-deployment.md), including retained migration `0002`.

**ADR-016 recommendation** — Keep Proposed. Record the remaining provider evidence and obtain explicit owner authorization before changing status. The [release notes and publication checklist](../../release/v1.0.0.md) govern separate release authorization.

## Independent review

GitHub Copilot returned **APPROVE WITH MINOR COMMENTS**, with no blockers to committing or merging the documentation. The final pass uses the EP-015 term “arrival steps” for the 356,352 observations and distinguishes implementation-session wheel verification from independent artifact inspection. Publication requires a fresh wheel from the final tag. The review verdict covers documentation delivery. Provider acceptance remains open under Proposed ADR-016.

## Candidate verification

| Check | Result |
| --- | --- |
| `ruff check .` and `ruff format --check .` | Passed. 110 Python files already formatted. |
| Alembic upgrade and `pytest` | Passed on Python 3.11.15 with disposable PostgreSQL 14 and verified EP-015 artifacts. 386 passed, 0 skipped in 24.52 s. One existing Starlette TestClient/httpx deprecation warning. The first test invocation omitted the disposable database credential required by hosted settings and ended with five fixture errors. The successful rerun used a credential-bearing test URL. |
| Frontend lint, types and unit tests | Passed on Node 22.23.2. 12 passed, 0 failed, 0 skipped. |
| Production frontend build | Passed after the SVG edits. Vite 7.3.8 transformed 1,606 modules. The deferred Plotly chunk remains 1,129.56 kB minified and 377.18 kB gzip and triggers the existing size warning. |
| Loopback cloud Chromium | Two passed in 11.8 s. The harness exercised the optimized DQN, visitor export and cross-context denial, operator authentication, direct and wrong-origin denial, and the gateway. Node reported that FORCE_COLOR took precedence over NO_COLOR. |
| Production Chromium | Public Overview, verified study projection and bundled replay passed with zero page exceptions. Live acceptance used reads only. |
| Documentation and Git | Checked 119 relative links and anchors, three future tag targets, Markdown whitespace, and both working-tree and index whitespace. The index was empty. Chromium rendered four documentation SVGs at 830 px on light and dark backgrounds. The public repository, PR, CI and demo links returned 200. Release notes link to files under the tag that will exist after publication. |
| Pinned study | Verified the archive, manifest and each of the eleven members. The detached manifest matches the tracked file byte-for-byte. Historical research files and locks were preserved. |
| Clean wheel | `scripts/verify-wheel.sh` built the implementation-session candidate, exported the lock, synced 13 hash-pinned dependencies and installed the wheel without resolving dependencies. Python 3.11.15, uv 0.13.12, PyTorch 2.8.0+cpu with no CUDA. `uv pip check` passed. CLI help passed. The legacy export matched `ae7b58d9f518317a25d31815f655ec16802d4ef5e3323058ff23b679ab270f5c`. The remote demo delivered 3/3 with one deadline miss. The wheel contains 53 package and metadata entries and embedded the README from that session. uv reported its existing experimental pylock warning. |

Candidate wheel SHA-256 `0867e6a50d8654e87c29525701f94a4dc2ddf6cd84194d80da99ced1055d18f8`. The wheel was verified during the implementation session. It was kept in temporary session storage and was not retained as an artifact for independent inspection. The retained EP-017 wheel predates EP-019. Build and verify a fresh wheel from a clean checkout of the exact final tagged source revision, then generate the official checksums before publication.

The full EP-019 browser matrix, new Lighthouse measurements, provider writes, load tests and historical training were outside this verification pass. The trusted-local and hosted Compose profiles were not rerun in EP-020. The focused HTTPS harness used the production build, cloud launcher, PostgreSQL, and the real gateway with loopback TLS.
