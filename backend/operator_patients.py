"""Private Supabase account operations from a trusted workstation."""
import argparse
import os

import psycopg
from psycopg.conninfo import conninfo_to_dict
from sqlalchemy.engine import make_url

from migrations.preflight import hosted_url

DB_VAR = "WELLNEXA_PATIENT_OPERATOR_URL"
ACTIONS = ("inspect", "deactivate", "reactivate", "revoke_sessions")
REASONS = ("support_request", "security", "policy")


def checked_url(value, project):
    normalized = hosted_url(value, project).set(drivername="postgresql")
    if normalized.host.endswith(".pooler.supabase.com") and normalized.port != 5432:
        raise ValueError("Use the Supabase session pooler, not transaction mode.")
    conninfo = normalized.render_as_string(hide_password=False)
    p = conninfo_to_dict(conninfo)
    role = (p.get("user") or "").split(".", 1)[0]
    if not role or role in {"postgres", "anon", "authenticated", "service_role", "wellnexa_runtime", "wellnexa_patient_operator"}:
        raise ValueError("Use a separate named patient operator login.")
    return conninfo


def perform(conn, email, action, reason=None):
    return conn.execute(
        "SELECT * FROM wellnexa_ops.patient_access(%s,%s,%s)", (email, action, reason),
    ).fetchone()


def main(argv=None):
    p = argparse.ArgumentParser(description="Private patient access operations. No clinical data or account deletion.")
    p.add_argument("action", choices=ACTIONS)
    p.add_argument("email", help="Exact address of the patient account to check")
    p.add_argument("--reason", choices=REASONS)
    a = p.parse_args(argv)
    if bool(a.reason) != (a.action != "inspect"):
        p.error("A reason is required for changes and not used with inspect.")
    try:
        url = checked_url(os.getenv(DB_VAR, "").strip(), os.getenv("WELLNEXA_EXPECTED_SUPABASE_PROJECT", "").strip())
    except (ValueError, psycopg.Error):
        p.error("Set the dedicated operator URI and expected Supabase project. Never share the URI in chat.")
    if a.action != "inspect":
        phrase = f"{a.action.upper()} {a.email}"
        try:
            if input(f"Type {phrase}: ").strip() != phrase:
                return 1
        except (EOFError, KeyboardInterrupt):
            return 1
    try:
        with psycopg.connect(url, connect_timeout=10) as conn:
            conn.execute("SET LOCAL statement_timeout = '15s'")
            ident, disabled, verified, audit = perform(conn, a.email, a.action, a.reason)
    except psycopg.Error as exc:
        p.exit(1, f"Patient operation not confirmed ({exc.sqlstate or 'connection error'}). "
                  "Check the named login and private audit before retrying.\n")
    print(f"Patient {ident} | {'deactivated' if disabled else 'active'} | email "
          f"{'verified' if verified else 'unverified'} | audit {audit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
