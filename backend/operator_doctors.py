"""Private doctor approval/revocation using a named, separately scoped PostgreSQL login.

Run from a trusted workstation; no FastAPI route exposes this function.
See the deployment runbook before provisioning reviewer credentials.
"""
import argparse
import os

import psycopg
from psycopg.conninfo import conninfo_to_dict

DB_VAR = "WELLNEXA_OPERATOR_DATABASE_URL"


def operator_url(value):
    try:
        parsed = conninfo_to_dict(value)
    except psycopg.Error:
        raise ValueError(f"{DB_VAR} must be a PostgreSQL URI.") from None
    if not value.startswith(("postgresql://", "postgres://")) or not parsed.get("user") or not parsed.get("dbname"):
        raise ValueError(f"{DB_VAR} must be a separate PostgreSQL URI with a named reviewer.")
    if parsed.get("hostaddr") or parsed.get("service") or not parsed.get("host") or "," in parsed["host"]:
        raise ValueError("A single explicit host is required for the operator connection.")
    if parsed["host"] not in {"127.0.0.1", "::1", "localhost"} and parsed.get("sslmode") != "verify-full":
        raise ValueError("Remote operator connections require sslmode=verify-full.")
    return value


def perform_review(conn, doctor_id, decision, *, name=None, issuer=None, registration=None, registry=None,
                   identity_method=None, reason=None):
    return conn.execute(
        "SELECT wellnexa_ops.review_doctor(%s,%s,%s,%s,%s,%s,%s,%s)",
        (doctor_id, decision, name, issuer, registration, registry, identity_method, reason),
    ).fetchone()[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Private, auditable doctor review. Never use the app database login.")
    parser.add_argument("action", choices=("approve", "revoke"))
    parser.add_argument("doctor_id", help="Doctor's WellNexa application reference")
    args = parser.parse_args(argv)
    try:
        dsn = operator_url(os.getenv(DB_VAR, "").strip())
    except ValueError as exc:
        parser.error(str(exc))

    try:
        if args.action == "approve":
            print("Check the exact registration with NMC or the state council, and confirm the applicant separately.")
            evidence = {
                "name": input("Legal name as verified: ").strip(),
                "issuer": input("Issuing State Medical Council (full official name): ").strip(),
                "registration": input("Registration number verified with council: ").strip(),
                "registry": input("Registry checked (nmc/gmc): ").strip().lower(),
                "identity_method": input("Identity method (institutional_directory/clinic_confirmation): ").strip().lower(),
            }
            decision = "approved"
            confirm = "APPROVE"
        else:
            evidence = {"reason": input("Reason (credential_status/security/withdrawal): ").strip().lower()}
            decision = "revoked"
            confirm = "REVOKE"
        if input(f"Type {confirm} {args.doctor_id} to record the decision: ").strip() != f"{confirm} {args.doctor_id}":
            print("Cancelled. No database change.")
            return 1
    except (EOFError, KeyboardInterrupt):
        print("Cancelled. No database change.")
        return 1

    try:
        with psycopg.connect(dsn, connect_timeout=10, options="-c statement_timeout=15000") as conn:
            review_id = perform_review(conn, args.doctor_id, decision, **evidence)
    except (psycopg.OperationalError, psycopg.InterfaceError):
        parser.exit(1, "Review was not confirmed: check the private connection and credentials without sharing the URI.\n")
    except psycopg.Error as exc:
        if exc.sqlstate in {"22023", "23505", "42501"}:
            parser.exit(1, f"Review rejected ({exc.sqlstate}); check the submitted evidence and reviewer access.\n")
        parser.exit(1, "Review was not confirmed; check the private audit record before retrying.\n")
    print(f"Doctor review {review_id} recorded: {decision}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
