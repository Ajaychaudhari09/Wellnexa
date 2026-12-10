#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

usage() {
  cat <<'EOF'
Usage: ./start.sh [mode] [options]

Modes:
  demo          Start local demo mode (default): http://127.0.0.1:3000 (API :8000)
  normal        Start normal local mode: http://localhost:3000 (API :8000)
  supabase      Start local UI + API connected to .env Supabase PostgreSQL
  admin [mode]  Start Local Admin Console (delegates to demo or normal)
  stop          Stop running local PostgreSQL clusters and WellNexa ports (3000/8000)

Options:
  --open        Open the app URL in your default browser after launch
  -h, --help    Show this help message
EOF
}

MODE="demo"
SUBMODE=""
OPEN_BROWSER=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    demo|normal|supabase|admin|stop)
      if [[ "$MODE" == "admin" && ( "$1" == "demo" || "$1" == "normal" ) ]]; then
        SUBMODE="$1"
      else
        MODE="$1"
      fi
      shift
      ;;
    --open)
      OPEN_BROWSER=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ "$MODE" == "admin" ]]; then
  exec "$ROOT_DIR/admin-run.sh" "${SUBMODE:-demo}"
fi

find_pg_bin() {
  if [[ -n "${LOCALAPPDATA:-}" && -x "$LOCALAPPDATA/wellnexa-pg/pgsql/bin/pg_ctl.exe" ]]; then
    echo "$(cygpath -u "$LOCALAPPDATA")/wellnexa-pg/pgsql/bin"
  elif command -v pg_ctl >/dev/null 2>&1; then
    dirname "$(command -v pg_ctl)"
  fi
}

if [[ "$MODE" == "stop" ]]; then
  PG_BIN="$(find_pg_bin || true)"
  for m in demo normal; do
    pg_dir="$ROOT_DIR/.state/pg_$m"
    if [[ -n "${LOCALAPPDATA:-}" && -d "$(cygpath -u "$LOCALAPPDATA")/wellnexa-pg/data_$m" ]]; then
      pg_dir="$(cygpath -u "$LOCALAPPDATA")/wellnexa-pg/data_$m"
    fi
    if [[ -n "$PG_BIN" && -f "$pg_dir/postmaster.pid" ]]; then
      echo "Stopping local PostgreSQL ($m)..."
      "$PG_BIN/pg_ctl" -D "$pg_dir" stop -m fast >/dev/null 2>&1 || true
    fi
  done
  if command -v docker >/dev/null 2>&1; then
    docker compose --profile demo --profile normal stop >/dev/null 2>&1 || true
  fi
  if command -v powershell.exe >/dev/null 2>&1; then
    powershell.exe -NoProfile -Command "foreach (\$p in 3000,8000) { Get-NetTCPConnection -LocalPort \$p -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Force -ErrorAction SilentlyContinue } }" >/dev/null 2>&1 || true
  fi
  echo "Stopped local WellNexa services."
  exit 0
fi

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Error: Node.js and npm are required." >&2
  exit 1
fi

# Free ports 3000 and 8000 if a previous local WellNexa instance is still running.
if command -v powershell.exe >/dev/null 2>&1; then
  powershell.exe -NoProfile -Command "foreach (\$p in 3000,8000) { Get-NetTCPConnection -LocalPort \$p -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Force -ErrorAction SilentlyContinue } }" >/dev/null 2>&1 || true
fi

if [[ ! -d "node_modules" ]]; then
  echo "Installing Node dependencies..."
  npm ci
fi

if [[ -x ".venv/Scripts/python.exe" ]]; then
  VENV_PY=".venv/Scripts/python.exe"
elif [[ -x ".venv/bin/python" ]]; then
  VENV_PY=".venv/bin/python"
else
  echo "Creating Python virtual environment (.venv)..."
  python -m venv .venv
  if [[ -x ".venv/Scripts/python.exe" ]]; then
    VENV_PY=".venv/Scripts/python.exe"
  else
    VENV_PY=".venv/bin/python"
  fi
  "$VENV_PY" -m pip install -r requirements.lock
fi

if [[ "$MODE" == "supabase" ]]; then
  if [[ ! -f ".env" ]]; then
    echo "Error: .env file not found. Copy .env.example to .env and set DATABASE_URL." >&2
    exit 1
  fi
  APP_URL="http://127.0.0.1:3000"
  echo "Starting WellNexa local app connected to .env Supabase PostgreSQL at $APP_URL (API http://127.0.0.1:8000)..."
  echo "Note: Reads and writes go directly to the DATABASE_URL configured in .env."
  if [[ "$OPEN_BROWSER" -eq 1 ]]; then
    (
      sleep 4
      if command -v cmd.exe >/dev/null 2>&1; then
        cmd.exe /c start "" "$APP_URL" >/dev/null 2>&1 || true
      elif command -v xdg-open >/dev/null 2>&1; then
        xdg-open "$APP_URL" >/dev/null 2>&1 || true
      elif command -v open >/dev/null 2>&1; then
        open "$APP_URL" >/dev/null 2>&1 || true
      fi
    ) &
  fi
  export WELLNEXA_ENV="development"
  export ENVIRONMENT="local"
  export WELLNEXA_DEMO="0"
  export WELLNEXA_PUBLIC_URL="http://127.0.0.1:8000"
  export FRONTEND_URL="http://127.0.0.1:3000"
  export ALLOWED_ORIGINS="http://127.0.0.1:3000,http://localhost:3000"
  export NEXT_PUBLIC_API_URL="http://127.0.0.1:8000"
  export NEXT_PUBLIC_WELLNEXA_SAME_ORIGIN_AUTH="0"

  "$VENV_PY" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log &
  API_PID=$!
  node node_modules/next/dist/bin/next dev frontend -H 127.0.0.1 -p 3000 &
  WEB_PID=$!
  trap 'kill "$API_PID" "$WEB_PID" 2>/dev/null || true' INT TERM EXIT
  wait "$API_PID" "$WEB_PID"
  exit $?
fi

if [[ "$MODE" == "demo" ]]; then
  DB_NAME="wellnexa_demo"
  DB_PORT="55432"
  DB_PASS="synthetic-demo-only"
  DB_URL_VAR="WELLNEXA_LOCAL_DEMO_DB_URL"
  APP_URL="http://127.0.0.1:3000"
else
  DB_NAME="wellnexa_normal"
  DB_PORT="55433"
  DB_URL_VAR="WELLNEXA_LOCAL_NORMAL_DB_URL"
  APP_URL="http://localhost:3000"
  if [[ -z "${WELLNEXA_LOCAL_NORMAL_DB_PASSWORD:-}" && -z "${WELLNEXA_LOCAL_NORMAL_DB_URL:-}" ]]; then
    read -rsp "Enter local PostgreSQL password for wellnexa_normal: " WELLNEXA_LOCAL_NORMAL_DB_PASSWORD
    echo
    export WELLNEXA_LOCAL_NORMAL_DB_PASSWORD
  fi
  DB_PASS="${WELLNEXA_LOCAL_NORMAL_DB_PASSWORD:-}"
fi

if command -v docker >/dev/null 2>&1; then
  echo "Starting local PostgreSQL & Mailpit ($MODE profile)..."
  docker compose --profile "$MODE" up -d --wait
elif [[ -z "${!DB_URL_VAR:-}" ]]; then
  PG_BIN="$(find_pg_bin || true)"
  if [[ -z "$PG_BIN" ]]; then
    echo "Error: Docker is not installed, no local PostgreSQL found, and $DB_URL_VAR is not set." >&2
    exit 1
  fi

  PG_DATA="$ROOT_DIR/.state/pg_$MODE"
  if [[ -n "${LOCALAPPDATA:-}" ]]; then
    PG_DATA="$(cygpath -u "$LOCALAPPDATA")/wellnexa-pg/data_$MODE"
  fi
  mkdir -p "$(dirname "$PG_DATA")"
  if [[ ! -f "$PG_DATA/PG_VERSION" ]]; then
    echo "Initializing local PostgreSQL cluster ($MODE)..."
    "$PG_BIN/initdb" -D "$PG_DATA" -U "$DB_NAME" --auth=trust -E UTF8 --no-locale >/dev/null
  fi

  if ! "$PG_BIN/pg_isready" -h 127.0.0.1 -p "$DB_PORT" >/dev/null 2>&1; then
    rm -f "$PG_DATA/postmaster.pid"
    echo "Starting local PostgreSQL on 127.0.0.1:$DB_PORT..."
    "$PG_BIN/pg_ctl" -D "$PG_DATA" -l "$PG_DATA/postgres.log" -o "-h 127.0.0.1 -p $DB_PORT" start >/dev/null
  fi

  "$PG_BIN/psql" -h 127.0.0.1 -p "$DB_PORT" -U "$DB_NAME" -d postgres -tc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 || \
    "$PG_BIN/createdb" -h 127.0.0.1 -p "$DB_PORT" -U "$DB_NAME" "$DB_NAME"
  "$PG_BIN/psql" -h 127.0.0.1 -p "$DB_PORT" -U "$DB_NAME" -d postgres -c "ALTER USER $DB_NAME WITH PASSWORD '$DB_PASS';" >/dev/null

  export "$DB_URL_VAR=postgresql://$DB_NAME:$DB_PASS@127.0.0.1:$DB_PORT/$DB_NAME"
fi

if [[ "$OPEN_BROWSER" -eq 1 ]]; then
  (
    sleep 4
    if command -v cmd.exe >/dev/null 2>&1; then
      cmd.exe /c start "" "$APP_URL" >/dev/null 2>&1 || true
    elif command -v xdg-open >/dev/null 2>&1; then
      xdg-open "$APP_URL" >/dev/null 2>&1 || true
    elif command -v open >/dev/null 2>&1; then
      open "$APP_URL" >/dev/null 2>&1 || true
    fi
  ) &
fi

if [[ "$MODE" == "demo" ]]; then
  echo "Starting WellNexa local demo at $APP_URL (API http://127.0.0.1:8000)..."
  exec npm run dev:demo
else
  echo "Starting WellNexa normal local mode at $APP_URL (API http://localhost:8000)..."
  exec npm run dev:normal
fi
