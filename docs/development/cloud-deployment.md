# EdgePilot cloud deployment

This runbook applies after owner approval of [ADR-016](../decisions/ADR-016-cloud-demo.md) and review of the deployment revision. Keep every resource in a separate EdgePilot project in the existing accounts. Use the reviewed production branch on both providers.

## 1. Confirm plans and create the Vercel project

- Vercel Hobby is suitable for a personal, non-commercial portfolio subject to its quotas. Use Pro if account eligibility, terms, or usage requires it. Railway Hobby is the starting tier for a persistent dispatcher and PostgreSQL. It currently has a $5/month minimum credited toward usage, with metered charges above that amount. Vercel Functions, WAF and Blob activity count toward plan limits. Inspect the existing accounts’ plan and usage before deploying. Railway usage limits can affect other projects in the same workspace, so review their scope before changing a cap. [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Vercel Blob billing](https://vercel.com/docs/vercel-blob/usage-and-pricing) · [Railway billing](https://docs.railway.com/pricing/understanding-your-bill) · [Railway cost controls](https://docs.railway.com/pricing/cost-control)
- In Vercel, use **Add New → Project** and import `yathish-ragav/edgepilot` as a new project. Select **Vite**, root directory `frontend`, and enable **Include source files outside of the Root Directory in the Build Step** for the existing scenario import. Use Node 22, fixed to the compatible major by `package.json`. The repository config sets `npm ci`, `npm run build`, and `dist`. The initial frontend can deploy with the API unavailable. Under **Settings → Domains**, copy the exact canonical production HTTPS origin, with no trailing slash. Use this origin for both providers. [Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite) · [Monorepo settings](https://vercel.com/docs/monorepos/monorepo-faq) · [Node runtimes](https://vercel.com/docs/functions/runtimes/node-js/node-js-versions)

## 2. Provision the approved archive

1. Use the existing `artifacts/ep-017-v1.0.0.AYpxwS/edgepilot-v1.0.0-ep-015-artifacts.tar.gz`. Verify it locally before uploading. The destination in this command must be new.

   ```sh
   python3 scripts/cloud-artifacts.py verify \
     artifacts/ep-017-v1.0.0.AYpxwS/edgepilot-v1.0.0-ep-015-artifacts.tar.gz \
     /tmp/edgepilot-approved-study
   ```

2. In the Vercel EdgePilot project, use **Storage → Create Database → Blob → Continue → Private**. Use a dedicated store for the approved archive. Open its file browser, upload the single tarball, and copy its exact object URL. Keep the object versioned and available for rollback. Copy the dedicated store’s `BLOB_READ_WRITE_TOKEN` to a secret store for Railway. The static credential is required for Railway’s authenticated GET outside Vercel. If the Blob store connection injects a `BLOB_READ_WRITE_TOKEN` project variable, remove it from the frontend runtime after recording it safely. An existing owner-controlled private HTTPS object that supports a direct Bearer GET also works. [Vercel Private Blob](https://vercel.com/docs/vercel-blob/private-storage#accessing-without-the-sdk) · [Blob dashboard uploads](https://vercel.com/docs/vercel-blob)
3. Verify that anonymous download is denied and authenticated download matches the archive digest below. Leave the artifact outside Git. Railway verifies the archive and manifest separately at every startup and requires exactly the eleven approved files. The published GitHub release is independent of initial provisioning.

| Pin | SHA-256 |
| --- | --- |
| Archive | `1c60238f721031556e847e2f7308079699cd1b23a3af7b7ffff2386d663a1b8b` |
| Manifest | `6fc2806b002f618b9eb2d53ee85ccd4ef18d3eecd6b686213cb19944a3ebaf39` |

## 3. Configure Railway privately

1. In Railway select **New Project → Empty Project** for EdgePilot. In the production environment choose **New → Database → Add PostgreSQL**. Name the service `Postgres`, keep its persistent volume, and leave its public networking disabled. Place both services in one region. Start with a 2 GB database volume and limits of 1 vCPU and 512 MiB for PostgreSQL. Configure backups and confirm an isolated restore before admitting production traffic. [Railway PostgreSQL](https://docs.railway.com/databases/postgresql) · [Replica limits](https://docs.railway.com/pricing/cost-control#replica-limits)
2. In the same environment use **New → GitHub Repo**, import EdgePilot as the API service, and use the repository root `/`. Set these service options under **Settings → Deploy**. The Dockerfile path is supplied as a service variable. Current Railway projects can use dashboard configuration without the deprecated Config as Code format. [Railway deployment settings](https://docs.railway.com/deployments) · [Config as Code lifecycle](https://docs.railway.com/config-as-code)

| Setting | Value |
| --- | --- |
| Pre-deploy command | `python scripts/cloud-artifacts.py migrate` |
| Start command | `python scripts/cloud-artifacts.py serve` |
| Healthcheck path / timeout | `/api/v1/deployment-ready` / 120 seconds |
| Replicas / Serverless | 1 / disabled |
| Replica limits | 1 vCPU and 1 GiB memory |
| Restart policy | On Failure, 3 retries |

3. Generate an independent gateway value with `openssl rand -hex 32`. Use `uv run --no-sync python scripts/operator-verifier.py` to issue the operator password and verifier. Put the password in the owner’s password manager. Configure these Railway service variables and seal the verifier, gateway secret and archive bearer. Stage and deploy the changes.

| Railway variable | Value |
| --- | --- |
| `RAILWAY_DOCKERFILE_PATH` | `deploy/api.Dockerfile` |
| `PORT` | `8000` |
| `RAILWAY_DEPLOYMENT_OVERLAP_SECONDS` | `0` |
| `RAILWAY_DEPLOYMENT_DRAINING_SECONDS` | `30` |
| `EDGEPILOT_DATABASE_URL` | `${{Postgres.DATABASE_URL}}` |
| `EDGEPILOT_MODE` | `hosted` |
| `EDGEPILOT_PUBLIC_ORIGIN` | Canonical Vercel HTTPS origin from step 1 |
| `EDGEPILOT_OPERATOR_VERIFIER` | Salted verifier from the local script |
| `EDGEPILOT_GATEWAY_SECRET` | The generated 64-character hex value |
| `EDGEPILOT_ARCHIVE_URL` | Exact private object HTTPS URL from step 2 |
| `EDGEPILOT_ARCHIVE_BEARER` | Dedicated private object token from step 2 |
| `EDGEPILOT_TIMEOUT_S` / `EDGEPILOT_MAX_ACTIVE` | `20` / `4` |

The provider URL is parsed and its driver set to `postgresql+psycopg`. Escape credentials normally in any manually supplied URL. Artifact paths and pins are set by the launcher. The image uses the locked CPU wheel and UID 10001. Uvicorn listens on `0.0.0.0:$PORT` with one worker and an ASGI concurrency ceiling of 32. Railway can launch a candidate before stopping the incumbent even with zero post-cutover overlap. The startup probe confirms schema and verified artifacts, and the app readiness route additionally checks for an elected dispatcher. [Pre-deploy commands](https://docs.railway.com/deployments/pre-deploy-command) · [Healthchecks](https://docs.railway.com/deployments/healthchecks) · [Railway variables](https://docs.railway.com/variables/reference)

## 4. Connect ingress and run the release checks

1. After owner ingress approval and a successful Railway private deployment, open the API service’s **Settings → Networking → Public Networking → Generate Domain**. Use target port 8000 and record the resulting HTTPS origin. Check `GET /api/v1/health` and `GET /api/v1/deployment-ready`. Direct application requests such as `GET /api/v1/session` must return 403. [Railway Public Networking](https://docs.railway.com/networking/public-networking)
2. In the Vercel EdgePilot project under **Settings → Environment Variables**, add the following to **Production** only. Keep Vercel system variables available for `VERCEL_ENV`. Use sensitive storage for the gateway secret. Build variables prefixed with `VITE_` are browser-visible.

   | Vercel server variable | Value |
   | --- | --- |
   | `EDGEPILOT_BACKEND_URL` | Railway API HTTPS origin from the preceding step |
   | `EDGEPILOT_PUBLIC_ORIGIN` | Exact canonical Vercel HTTPS origin |
   | `EDGEPILOT_GATEWAY_SECRET` | Same gateway secret as Railway |

3. Under **Firewall → Configure → New Rule**, add a rate limit for request paths starting with `/api/`, including the gateway entry point. Use IP as the counting key and start at 120 requests per 60 seconds. Review and publish the rule. Redeploy the reviewed production build from **Deployments**. Keep preview gateway credentials absent and confirm preview API requests fail closed. [Vercel WAF rate limits](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting) · [Node Functions](https://vercel.com/docs/functions/runtimes/node-js)
4. On the canonical Vercel domain, verify readiness, a bookmarked SPA deep link, and a run using each approved DQN policy. Inspect infrastructure, tasks, replay, energy, and the 400-run benchmark. Copy a run URL into an independent browser profile and verify result denial. Check operator login, private submission and history, a wrong-origin POST, and private API `Cache-Control: no-store`. Inspect the Secure, HttpOnly, SameSite=Strict cookies in browser tools. Verify requests use the Vercel origin, including polling, and that the Railway URL rejects direct simulation traffic with an otherwise correct Origin. The gateway allows 2 KiB for demo writes and 256 KiB for private writes. Its 9-second upstream timeout covers HTTP requests. Simulation execution takes place asynchronously.
5. Check provider logs and resource charts during the run and again after a redeploy. Confirm restart preserves finished visitor results and that a queued job with matching source identity completes. Confirm the worker handoff and the Vercel WAF rule using low-volume tests against this owned deployment. Exercise PostgreSQL backup and restore separately.

## Operations and rollback

In Railway, use **Workspace Usage → Set Usage Limits → Compute Usage** to review the email alert and hard limit. A compute hard limit can stop all workloads in the workspace, including SysRAG if it shares that workspace. On Vercel Pro, use **Team Settings → Billing → Spend Management** to set an EdgePilot project budget and decide whether it should pause production on reaching the budget. On Hobby, monitor usage against the included quotas. [Railway usage limits](https://docs.railway.com/pricing/cost-control#configuring-usage-limits) · [Vercel Spend Management](https://vercel.com/docs/spend-management#managing-budgets)

Budget one API replica, one PostgreSQL instance, and one 2.50 MiB private object. Start with the ceilings above and review measured usage. The automated demo can admit 24 runs per rolling hour, for eight minutes of admitted child execution budget per rolling hour. An active queue can carry work across that window. Budget for up to roughly 600 retained visitor rows plus a bounded active queue, and 500 private rows. The limit on each demo execution output is 512 KiB before PostgreSQL compression and overhead. Monitor PostgreSQL storage and back up private history before pruning it at the cap.

Redeploy the same artifact pin with each reviewed revision. Rotate the gateway secret on both providers together and expect a brief API interruption. Keep the prior private archive available until rollback verification finishes. Roll back Vercel to a prior production deployment and Railway to a prior cloud-capable revision compatible with the applied schema. Leave `0002` applied for routine rollback. The migration refuses to drop ownership while visitor rows exist. For incident containment, disable the Vercel gateway and remove the Railway public domain while preserving PostgreSQL and backups. Publish the live URL and release only after the owner approves the provider checks.

## Local reproduction

Set `EDGEPILOT_TEST_DATABASE_URL` to a dedicated disposable UTF-8 PostgreSQL database. Use `EDGEPILOT_DATABASE_URL="$EDGEPILOT_TEST_DATABASE_URL" uv run --no-sync alembic upgrade head`. For Python integration tests, set `EDGEPILOT_TEST_ARTIFACT_DIR` to the directory created in step 2 and run `uv run --no-sync pytest`. The browser harness uses the actual launcher, gateway and Vite build with temporary TLS on loopback, and requires Node 22, OpenSSL and Playwright Chromium.

```sh
(cd frontend && npm ci)
scripts/verify-cloud-browser.sh artifacts/ep-017-v1.0.0.AYpxwS/edgepilot-v1.0.0-ep-015-artifacts.tar.gz
```

The loopback harness emulates the Vercel rewrite. Actual provider routing, CDN behavior, WAF, Railway private DNS and deployment timing require the owner’s provider checks.

## Acceptance and recovery record

Use [EP-020 production acceptance](ep-020-release-acceptance.md) to record public probes, owner dashboard evidence and outstanding checks. For the isolated restore drill, recover a restricted backup into a disposable private PostgreSQL instance. Confirm Alembic revision, representative finished rows and result integrity, then verify readiness with the compatible app and pinned archive. Record backup age and elapsed restore time as observed recovery evidence. Keep production out of the restore target.

For rollback review, identify a prior cloud-capable Railway revision compatible with migration `0002`, its matching Vercel deployment and the retained archive. Rehearse on an isolated deployment. Record smoke outcomes, dispatcher ownership and data persistence. Any production rollback requires separate owner authorization.
