# ADR-015 · Hosted console access and release evidence

**Status** — Accepted by the project owner within the verified EP-017 single-operator, hosted-security, and loopback-staging scope. ADR-013 and ADR-014 retain their trusted-local scope. Internet-facing operation requires separate approval of the actual host, ingress, public evidence, and operational controls.

## Context

The hosted console needs an anonymous research surface and a private simulation workspace. Simulation requests consume CPU and persist experiment data. Research exports and checkpoint bytes are operator-supplied deployment inputs.

## Decision

Use the existing FastAPI modular monolith behind a same-origin TLS reverse proxy. Preserve the loopback trusted-local profile. In hosted mode, expose health, readiness, session status, and approved EP-015 benchmark and training projections. Serve the curated synthetic demonstration as a static asset. Require one operator session for other API routes. Grant the single operator access to all history in that deployment.

Provision a randomly generated operator password and store its salted scrypt verifier. Use a cryptographically random opaque token, retain its digest in the API process, and issue an eight-hour Secure, HttpOnly, SameSite=Strict host-only cookie. Login replaces the active session. Logout and API restart revoke it. Require an exact canonical HTTPS Origin on writes, including login. Missing hosted authentication or database configuration prevents startup. A global app login gate supplements per-IP proxy limits.

Use nginx request and connection limits, bounded inputs, the existing PostgreSQL admission transaction and elected serial dispatcher, a per-process CPU and wall-clock budget, and container resource ceilings. The subprocess shares the API service security context. Keep PostgreSQL and the API unpublished. Use a separate operator-managed hosted database volume.

Pin the SHA-256 of an inventory reviewed in the versioned repository. Verify report bytes before parsing. Configure hosted inference from the EP-015 selection and approved seed-17 checkpoint identities, and use the existing CPU weight-only loader on verified bytes. Mount evidence read-only and expose explicit unavailable states when data cannot be loaded.

## Alternatives and consequences

Managed identity could add MFA and granular account lifecycle, with a provider dependency and a larger deployment surface. Per-user rows and distributed sessions would require stronger isolation rules and additional persistence. One process-local session fits the supported single-operator topology and requires reauthentication after restart. Shared operator privileges, denial of service, dependency compromise, and host compromise remain deployment risks. Per-IP controls assume direct nginx ingress and can affect users behind shared NAT.

## Validation

Test anonymous and authenticated access, CSRF, throttling, session revocation, altered or missing artifacts, migration and persistence, all local browser workflows, and hosted sign-in through HTTPS. The loopback candidate has exercised these controls, including verified model inference and a PostgreSQL restore into an isolated database. Before approving internet-facing operation, verify the chosen host, DNS and TLS renewal, firewall and ingress, credential rotation, monitoring, retention, encrypted off-host backups, recovery, and rollback. See the [deployment runbook](../development/deployment.md).
