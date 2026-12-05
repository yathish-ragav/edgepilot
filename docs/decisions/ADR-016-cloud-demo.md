# ADR-016 · Cloud deployment and anonymous preset simulations

**Status** — Proposed. Owner approval is required for internet-facing operation. ADR-015 remains the accepted contract for the loopback hosted profile.

## Context

The public portfolio needs real simulations and the frozen EP-015 evidence without sharing operator credentials. Vercel cannot reach Railway private networking. Railway can start a candidate before the old deployment stops. The initial deployment must be able to provision EP-015 before the GitHub release exists.

## Proposed decision

```mermaid
flowchart LR
    Browser -->|Same-origin HTTPS| Vercel["Vercel: Vite and Node gateway"]
    Vercel -->|Authenticated HTTPS| API["Railway: FastAPI"]
    API -->|Private network| DB[("PostgreSQL")]
    API --> Dispatcher["Elected dispatcher"]
    Dispatcher -->|Claims and results| DB
    Dispatcher --> Worker["Bounded CPU simulation process"]
    Archive["Private EP-015 archive"] -->|Pinned startup download| API
```

Vercel serves the existing Vite build. A single Node gateway handles same-origin API calls, including operator login and visitor cookies. It forwards an allowlisted method and path, the browser Origin, content type, and cookies to the configured Railway HTTPS origin. It supplies a server-only gateway secret and applies byte limits and a nine-second upstream deadline. It forbids upstream redirects and disables API response caching. Preview deployments have no production gateway credentials or API access. Exact Origin remains mandatory for writes. Browser CORS stays disabled and forwarded IP headers play no part in authorization or throttling.

Railway runs the existing FastAPI app as a single, non-root Uvicorn worker with one separately elected dispatcher. PostgreSQL is reachable on the project private network. Direct Railway requests can reach liveness and the startup probe. Application routes require the gateway secret before body parsing, database access, or policy work. Vercel WAF adds provider-side per-IP request limits. A distributed caller can still use the Vercel API, consume ingress bandwidth, or exhaust the shared demo quota. CPU and memory ceilings, provider monitoring, and an ingress shutoff remain operational controls.

A successful demo submission issues a host-only, 256-bit random `Secure`, `HttpOnly`, `SameSite=Strict` cookie if the browser does not already have one. PostgreSQL stores the token digest on the run row. Reads require a matching digest, and the run UUID locates the row. Private rows have no visitor digest, and private submission, result and history endpoints require an operator session. The demo validates only seeded workload profiles, infrastructure presets, and six approved policies. Both DQN policies use the verified seed-17 CPU checkpoints and the existing inference path. The demo exposes no training execution or uploads.

Limit presets to 32 tasks, two KiB per request, 20 seconds of execution, and 512 KiB of persisted execution output. Admit at most one active run per visitor, four total active runs across the deployment, three admitted demo runs per visitor in a rolling hour, and 24 admitted demo runs globally in a rolling hour. Admission shares the existing PostgreSQL transaction advisory lock. Browser identities can be reset, so only the global quota is an aggregate spending bound on admitted demo compute. Expired public runs are inaccessible at 24 hours from submission. The elected dispatcher removes them during periodic maintenance, including obsolete queued work. Private cloud history has a 500-run cap and operator-managed archival. Local profiles keep their existing admission and retention behavior.

Railway uses an additive, transaction-locked Alembic pre-deploy migration. Its startup probe confirms artifact and schema checks and supports switch-over while the incumbent holds the dispatcher lock. The normal readiness route also checks for local dispatcher ownership. During handoff, new submissions can briefly return 503. Only the lock holder claims work or marks interrupted runs. A persisted recent running claim delays recovery for up to 25 seconds from start, covering the bounded child if the incumbent loses its PostgreSQL session. Shutdown terminates and reaps the current child. Queued runs are retained and still require the recorded simulator source and checkpoint identities.

Provision a versioned archive from an owner-controlled private HTTPS object at container startup. Verify a repository-pinned archive digest, an independent manifest digest, the eleven exact member names and the digest of every file. Materialize the validated files as owner-readable files in a fresh runtime directory. Cloud startup fails if the approved benchmark or either checkpoint is unavailable. Seed the storage object with the already prepared archive before GitHub release publication.

## Alternatives and consequences

A plain external rewrite keeps the browser same-origin, but a credential-bearing gateway gives Railway a way to reject direct simulation traffic. Build-time provisioning would couple image availability to artifact credentials and place the archive in image layers. An API volume would require a separate upload workflow, manual synchronization with code, and volume-aware deployment downtime. A published GitHub release asset is suitable for distribution after approval. A private runtime object supplies the same approved bytes at initial deployment and for redeploys. Its availability is a startup dependency.

API replicas and multi-region dispatch remain outside this proposal. Application rollback must target a cloud-capable revision compatible with the current schema. Public cookie possession grants access until the run expires. Concurrent first-time submissions from different tabs can establish different visitor cookies. A lost initial submission response can leave an accepted run without a recoverable browser cookie, and the admission and retention limits still apply.

## Validation

Verify preset admission, cross-visitor and private isolation, global quota under concurrent admission, expiry, overlap and interrupted recovery, archive validation, both approved checkpoint inferences, and legacy CLI reproducibility. Exercise the production Vite bundle and real gateway behind loopback HTTPS. Use the [cloud deployment runbook](../development/cloud-deployment.md) to confirm provider routing, headers, WAF, DNS, billing controls, database recovery, and rollback before public operation.
