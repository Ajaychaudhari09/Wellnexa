#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

MODE="${1:-demo}"
if [[ "$MODE" != "demo" && "$MODE" != "normal" ]]; then
  echo "Usage: ./admin-run.sh [demo|normal]" >&2
  exit 1
fi

if [[ "$MODE" == "demo" ]]; then
  echo "Launching Local Admin Console (demo mode)..."
  echo "Open http://127.0.0.1:3000/workspace and select 'Admin demo'."
  exec "$ROOT_DIR/start.sh" demo
fi

if [[ -z "${WELLNEXA_LOCAL_ADMIN_EMAIL:-}" ]]; then
  read -rp "Local Admin Email: " WELLNEXA_LOCAL_ADMIN_EMAIL
  export WELLNEXA_LOCAL_ADMIN_EMAIL
fi

if [[ -z "${WELLNEXA_LOCAL_ADMIN_PASSWORD:-}" ]]; then
  read -rsp "Local Admin Password (min 10 chars): " WELLNEXA_LOCAL_ADMIN_PASSWORD
  echo
  export WELLNEXA_LOCAL_ADMIN_PASSWORD
fi

echo "Launching Local Admin Console (normal mode)..."
echo "Open http://localhost:3000/workspace, sign in as $WELLNEXA_LOCAL_ADMIN_EMAIL, and enroll in authenticator MFA."
exec "$ROOT_DIR/start.sh" normal
