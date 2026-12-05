#!/usr/bin/env bash
# Run the production build and gateway with a temporary loopback TLS certificate.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo"
export CONSOLE_TEST_ARCHIVE
CONSOLE_TEST_ARCHIVE=$(realpath "${1:?Pass the approved EP-015 archive path}")
: "${EDGEPILOT_TEST_DATABASE_URL:?Use a dedicated migrated PostgreSQL test database}"
run_dir=$(mktemp -d /tmp/edgepilot-cloud-browser.XXXXXX)
printf 'Browser verification logs: %s\n' "$run_dir"
gateway_pid=
api_pid=
cleanup() {
  if [[ -n "$api_pid" ]]; then kill "$api_pid" 2>/dev/null || true; wait "$api_pid" || true; fi
  if [[ -n "$gateway_pid" ]]; then kill "$gateway_pid" 2>/dev/null || true; wait "$gateway_pid" || true; fi
  if [[ -f "$run_dir/operator-password" ]]; then unlink "$run_dir/operator-password"; fi
}
trap cleanup EXIT

openssl req -x509 -nodes -newkey rsa:2048 -days 1 -subj /CN=127.0.0.1 \
  -addext 'subjectAltName=IP:127.0.0.1' -keyout "$run_dir/key.pem" \
  -out "$run_dir/cert.pem" 2>"$run_dir/openssl.log"
export CONSOLE_TEST_CERT="$run_dir/cert.pem" CONSOLE_TEST_KEY="$run_dir/key.pem"
export UVICORN_SSL_CERTFILE="$CONSOLE_TEST_CERT" UVICORN_SSL_KEYFILE="$CONSOLE_TEST_KEY"
export NODE_EXTRA_CA_CERTS="$CONSOLE_TEST_CERT" SSL_CERT_FILE="$CONSOLE_TEST_CERT"
export PORT=${CONSOLE_TEST_API_PORT:-46443}
export EDGEPILOT_PUBLIC_ORIGIN="https://127.0.0.1:${CONSOLE_TEST_WEB_PORT:-46444}"
export EDGEPILOT_BACKEND_URL="https://127.0.0.1:$PORT"
export EDGEPILOT_ARCHIVE_URL="$EDGEPILOT_PUBLIC_ORIGIN/__archive"
export EDGEPILOT_ARCHIVE_BEARER
EDGEPILOT_ARCHIVE_BEARER=$(openssl rand -hex 32)
export EDGEPILOT_DATABASE_URL="$EDGEPILOT_TEST_DATABASE_URL"
export EDGEPILOT_MODE=hosted EDGEPILOT_TIMEOUT_S=20 EDGEPILOT_MAX_ACTIVE=4
export EDGEPILOT_GATEWAY_SECRET
EDGEPILOT_GATEWAY_SECRET=$(openssl rand -hex 32)
export CONSOLE_TEST_PASSWORD_FILE="$run_dir/operator-password"
(umask 077 && openssl rand -hex 32 >"$CONSOLE_TEST_PASSWORD_FILE")
export EDGEPILOT_OPERATOR_VERIFIER
EDGEPILOT_OPERATOR_VERIFIER=$(.venv/bin/python - "$CONSOLE_TEST_PASSWORD_FILE" <<'PYCODE'
from pathlib import Path
from secrets import token_hex
from sys import argv
from edgepilot.console.security import password_digest

salt = token_hex(16)
print(f"{salt}:{password_digest(Path(argv[1]).read_text().strip(), salt)}")
PYCODE
)
export VERCEL_ENV=production CONSOLE_CLOUD_E2E=1 CONSOLE_E2E_URL="$EDGEPILOT_PUBLIC_ORIGIN"

# Limit the test API listener to loopback, while using the Railway launcher itself.
export EDGEPILOT_LISTEN_HOST=127.0.0.1
cd "$repo/frontend"
npm run build
node --experimental-strip-types e2e/cloud-server.ts >"$run_dir/gateway.log" 2>&1 &
gateway_pid=$!
cd "$repo"
for _ in {1..40}; do
  if curl --silent --fail --cacert "$CONSOLE_TEST_CERT" "$EDGEPILOT_PUBLIC_ORIGIN/" >/dev/null; then
    break
  fi
  sleep 0.25
done
.venv/bin/python scripts/cloud-artifacts.py serve >"$run_dir/api.log" 2>&1 &
api_pid=$!
for _ in {1..80}; do
  if curl --silent --fail --cacert "$CONSOLE_TEST_CERT" "$EDGEPILOT_PUBLIC_ORIGIN/api/v1/readiness" >/dev/null; then
    (cd "$repo/frontend" && npm run e2e -- e2e/cloud.spec.ts)
    exit
  fi
  if ! kill -0 "$api_pid" || ! kill -0 "$gateway_pid"; then break; fi
  sleep 0.5
done
cat "$run_dir/gateway.log" "$run_dir/api.log"
exit 1
