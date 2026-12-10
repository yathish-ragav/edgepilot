# Deployment and release operations

## Trusted-local console

Use Ubuntu x86-64 with Docker Engine and Compose v2.24.4 or later, Python 3.11, uv, and Node 22.12+ for source development. From a clean checkout copy `.env.example` to `.env`, set a generated database password, and restrict the file to the operator. Existing volumes retain their initialized credentials. Use the matching password for an existing volume and a new Compose project for independent verification.

```bash
docker compose up --build --wait
curl --fail http://127.0.0.1:8080/api/v1/readiness
```

Open `http://127.0.0.1:8080/`. Health reports process availability and readiness requires the expected migration and dispatcher lock. The UI remains available when research data is missing. The curated three-task result is served at `/evidence/remote-demo.json`. It can be reproduced with the bundled remote scenario and the CLI. Native development uses Vite on `http://127.0.0.1:5173/` and Uvicorn on `http://127.0.0.1:8000/`, with an isolated migrated PostgreSQL instance.

## Hosted HTTPS candidate

1. Choose a fresh Compose project and a dedicated PostgreSQL volume. Create it explicitly using `docker volume create NAME` and configure `EDGEPILOT_HOSTED_DB_VOLUME=NAME`.
2. Generate credentials using `uv run --locked --group console python scripts/operator-verifier.py`. Save the generated password in a password manager and put the verifier in a restricted hosted environment file. Generate a separate PostgreSQL password. Protect Docker and environment access.
3. Prepare a dedicated certificate directory containing `fullchain.pem` and `privkey.pem`. Use a development certificate trusted by your browser for staging, and a publicly trusted certificate and managed renewal for future hosting. Keep keys outside the repository and build context, under a host parent directory accessible only to its owner or administrator. For the standard Linux Docker UID mapping, run the following as the certificate owner with the `acl` tools installed. With user-namespace remapping, grant the ACL to the host UID that maps to container UID 101.
4. Set `EDGEPILOT_TLS_DIR` to the absolute directory and set `EDGEPILOT_PUBLIC_ORIGIN` to the canonical HTTPS origin, such as `https://localhost:8443` for staging. Set optional artifact variables after provisioning the approved data.
5. Start the isolated candidate and check HTTPS using the staging CA or certificate.

Apply the same ACL after any renewal that replaces the private-key inode. The resulting key mode appears as `0640` because the group mode bits represent the ACL mask. With only this named ACL, the owning group and other users have no access. Require `group::---` and `other::---` in the ACL output, and remove any unrelated named entries. Verify the ACL, then check readiness with the trusted certificate.

```bash
chmod 700 "$EDGEPILOT_TLS_DIR"
chmod 600 "$EDGEPILOT_TLS_DIR/privkey.pem"
setfacl -m u:101:rx "$EDGEPILOT_TLS_DIR"
setfacl -m u:101:r-- "$EDGEPILOT_TLS_DIR/privkey.pem"
getfacl -n "$EDGEPILOT_TLS_DIR/privkey.pem"
```

```bash
docker compose -p edgepilot-hosted --env-file .env.hosted \
  -f compose.yaml -f compose.hosted.yaml up --build --wait
curl --cacert /secure/staging-ca.pem --fail https://localhost:8443/api/v1/readiness
```

The override publishes HTTPS on loopback. PostgreSQL is reachable only on the storage network and serves one API and an Alembic migration job. The API and proxy containers are non-root and have read-only root filesystems, with tmpfs for transient files. Resource ceilings include 2 CPU and 2 GiB memory for the API, one dispatcher, eight default active runs, 30-second default run timeout, and 256 KiB ingress. The proxy uses a 20 requests/sec per-IP API bucket, 6 login attempts/min and 12 submissions/min with small bursts, and 12 concurrent requests/connections per IP. Report and benchmark projections remain optional. Private responses disable caching.

### Hosting capacity and public deployment gates

The hosted containers have CPU ceilings of 2 vCPUs for the API, 1 for PostgreSQL and 0.5 for nginx. Their memory limits total 3.125 GiB, excluding the transient migration job and host overhead. The earlier hosted verification stack, which ran approved DQN inference, recorded a 338 MiB API cgroup memory peak. Installed runtime image sizes summed to about 411 MiB as reported by Docker, and the small verification PostgreSQL data directory, including the restore drill database, used about 70 MiB. The focused browser rerun recorded independent cgroup peaks of 145 MiB for the API, 82 MiB for PostgreSQL and 7 MiB for nginx. Its fresh database used about 46 MiB. These measurements cover small staging workloads. They do not establish throughput, concurrent traffic capacity, or long-term storage growth.

| Single-host profile | CPU | RAM | Free storage after OS installation |
| --- | ---: | ---: | ---: |
| Minimum planning floor for low-traffic operation with prebuilt images | 2 vCPUs | 4 GiB | 20 GiB |
| Recommended starting point for hosted staging and initial operation | 4 vCPUs | 8 GiB | 40 GiB SSD |

The minimum shares CPU below the sum of container ceilings. Recheck memory during migration, size build hosts separately, and adjust for measured database, log and snapshot growth under the chosen retention policy. Reserve budget for compute, storage, backup retention, DNS registration and billing alerts.

| Area | Implemented or verified | Pending on the chosen host |
| --- | --- | --- |
| Capacity | Compose sets limits and runs one simulation at a time. Small staging workloads and DQN inference passed. | Operator provisions the host and measures representative load, disk growth and headroom. |
| DNS and TLS | nginx serves HTTPS on loopback with a restrictive key ACL. | Operator selects a domain and CA, configures DNS and automated renewal, reapplies key ACLs and verifies proxy reload. Renewal integration is host-specific. |
| Firewall and ingress | Only the proxy publishes a loopback port. API and PostgreSQL have no host bindings. | An approved public ingress configuration is still required. Allow HTTPS, restrict management, keep private services unpublished, and validate per-client rate limiting if another proxy terminates traffic. |
| Operator credential | The application checks a salted verifier, enforces same-origin writes, and revokes sessions. | Operator provisions and stores unique credentials, restricts environment access and rehearses a verifier rotation. |
| Monitoring | Compose checks readiness and has hosted restart policies. nginx and the API emit logs. | Wire external uptime checks and alerts for readiness, errors, CPU, OOMs, storage, certificate expiry and backup age. Event routing and log retention are host-specific. |
| Retention | The database records terminal state and timestamps. The runbook describes a manual purge. | Data owner sets retention. Operator must execute and audit purges or implement and verify a scheduled maintenance job. |
| Encrypted off-host backups | PostgreSQL dump and restore worked in isolated staging. | Operator configures the schedule, encryption, restricted off-host destination and expiry. Verify recoverability and alerting before going live. |
| Restore and ownership | An isolated restore reproduced a persisted hosted DQN result. | Name a recovery owner, set recovery objectives, and rehearse restoration on the actual host using an off-host backup and a fresh volume. |
| Rollback | Persistent storage is independent of the application images. The candidate can be restarted in isolation. | Pin prior image digests and configuration, and rehearse the rollback procedure with the production migration and ingress setup. |

### Rollback

Before an upgrade, record the running image digests, database revision, configuration and artifact pin. Drain active runs where practical and take a verified pre-upgrade backup. If the new deployment fails, pause submissions at ingress. If the schema is compatible, restore the pinned previous images and configuration against the existing volume. If it is incompatible, restore the verified backup into a fresh volume and point the previous images to that volume. Preserve the failed deployment's volume until post-upgrade writes have been accounted for. Restart the proxy after replacing the API container so nginx resolves the current container address. Check readiness, HTTPS sign-in and a known result before restoring traffic. The recovery owner records any gap between the backup and the failure.

## PostgreSQL backup, restore and retention

Use the same project, files and environment options for each `docker compose` command. Take an encrypted off-host dump on a schedule and before migrations. Run through a restricted shell and target a protected directory.

```bash
umask 077
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > edgepilot.dump
```

For hosted mode substitute the full Compose invocation above. Inspect the archive with `pg_restore --list`, record its SHA-256 independently, and periodically rehearse recovery into a new dedicated volume. Start only its database, then restore into its empty configured database with `pg_restore --exit-on-error --no-owner`. Apply Alembic migrations with that project's migration service, run `alembic check`, start the API, and inspect history and a known result before switching traffic. Keep the original volume and backups through rollback. With the Compose command targeting the new database project, restore using:

```bash
docker compose exec -T db sh -c 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < edgepilot.dump
```

Avoid volume removal commands and restore-over-existing operations during validation.

Set retention with the data owner. A starting administrative policy is daily backups for 14 days, four weekly backups and experiment history for 90 days. After a verified backup, count and delete only terminal rows older than the approved cutoff in audited transactions. Preserve active rows and evidence needed for research. PostgreSQL maintenance and filesystem growth are operator responsibilities. Never share unreviewed run history or backups as release assets.

## Approved EP-015 release assets

Use the [checked-in inventory](../../release/ep-015-manifest.json) from an owner-reviewed revision. Its SHA-256 is `6fc2806b002f618b9eb2d53ee85ccd4ef18d3eecd6b686213cb19944a3ebaf39`. Obtain this pin via the reviewed source or independently authenticated release metadata. A digest bundled with an untrusted archive does not establish provenance.

```bash
mkdir -p /srv/edgepilot/research-v1
python3 scripts/provision-study.py results/ep-015 /srv/edgepilot/research-v1/ep-015
```

Provision into a new directory. Use `EDGEPILOT_HOST_ARTIFACT_DIR=/srv/edgepilot/research-v1` and set the manifest pin printed by provisioning after independent comparison. The mount is read-only inside the API. Lock down its host permissions. On startup the API verifies the frozen protocol, selection and final report lineage. A training report is verified against the manifest and selection before projection. Reference and optimized seed-17 checkpoints must match both the inventory and the frozen model IDs. The worker copies verified checkpoint bytes before PyTorch's CPU weight-only loading. Unavailable evidence and weights are surfaced explicitly. Public access serves report projections rather than the source files.

The inventory contains 11 files totaling 29,262,260 bytes uncompressed. Adding the 1,149-byte manifest gives 29,263,409 bytes before archive overhead or compression. The reference and selected deployment weights are `reference-128-17.pt` and `lower-learning-rate-17.pt`, both learner seed 17. Their full digests are in the manifest. The package retains raw synthetic scenarios, runs, training trajectories and selection diagnostics for lineage and offline reproduction. Those details exceed what the public console needs and remain in the deployment bundle.

The owner approved local preparation of the eleven-file inventory. After separate publication approval, distribute `edgepilot-v1.0.0-ep-015-artifacts.tar.gz` and its detached `edgepilot-v1.0.0-ep-015-manifest.json` through GitHub Releases or a trusted restricted artifact store, with the manifest published in reviewed source and preferably a signed, independently verifiable release reference. Stage downloaded files outside the checkout using safe archive tooling, then provision against the reviewed manifest. Verify access rights and public evidence approval before distribution. Keep weights and generated data out of Git. See [EP-015 methodology](ep-015-research-results.md).

## Release gate

Run `bash scripts/verify-wheel.sh`, GitHub CI, both Compose profiles, browser tests, a hosted restore drill, and confirm that deployment fits the accepted scope of ADR-015. Seek separate approval of the internet-facing deployment after its operational checks. Record exact source revision, image digests, manifest pin, TLS configuration, and backup verification. Track source merge, release publication, and public deployment as separate gates.

For the public provider topology, consult the [cloud deployment runbook](cloud-deployment.md) and [EP-020 acceptance record](ep-020-release-acceptance.md). The release and cloud acceptance gates are tracked independently.
