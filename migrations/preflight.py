"""Read-only hosted release checks. No schema writes, user records, or Storage objects."""
import argparse
import os
import re
import sys
from pathlib import Path

import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from backend import storage
from backend.schema_models import metadata

REVISION_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"

# Runtime features (auth, OCR, timeline, maintenance) all use this one restricted DB role.
REQUIRED = {
    "alembic_version": ("SELECT",),
    "appointments": ("SELECT", "INSERT", "UPDATE"),
    "audit": ("SELECT", "INSERT", "DELETE"),
    "documents": ("SELECT", "INSERT", "UPDATE"),
    "email_verifications": ("SELECT", "INSERT", "DELETE"),
    "entries": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "grants": ("SELECT", "INSERT", "UPDATE"),
    "knowledge": ("SELECT", "INSERT"),  # bootstrap currently inserts seed material
    "limits": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "password_reset_otps": ("SELECT", "INSERT", "UPDATE"),
    "refresh": ("SELECT", "INSERT", "UPDATE"),
    "reminder_delivery": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "reminder_preferences": ("SELECT", "INSERT", "DELETE"),
    "resets": ("SELECT", "INSERT", "DELETE"),
    "sessions": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "users": ("SELECT", "INSERT", "DELETE"),
}
USER_UPDATE = ("email_verified", "failures", "locked", "password", "pending_totp", "totp", "totp_step")
CLIENT_ROLES = ("anon", "authenticated")
DANGEROUS_ROLES = ("pg_read_all_data", "pg_write_all_data", "pg_read_server_files",
                   "pg_write_server_files", "pg_execute_server_program")


def hosted_url(value, project):
    if not re.fullmatch(r"[a-z0-9]{16,32}", project):
        raise ValueError("Expected a Supabase project reference.")
    if value.startswith("postgres://"):
        value = "postgresql://" + value[len("postgres://"):]
    try:
        url = make_url(value)
    except Exception:
        raise ValueError("Set a valid WELLNEXA_PREFLIGHT_URL without sharing it.") from None
    if url.drivername not in {"postgresql", "postgresql+psycopg"} or not url.host:
        raise ValueError("The preflight DSN must use PostgreSQL over the Supabase network endpoint.")
    if set(url.query) - {"sslmode", "sslrootcert", "connect_timeout", "application_name"}:
        raise ValueError("The preflight DSN must not override its dashboard endpoint or use a service file.")
    if url.query.get("sslmode") != "verify-full":
        raise ValueError("The preflight requires sslmode=verify-full.")
    if url.host == f"db.{project}.supabase.co":
        pass
    elif (
        re.fullmatch(r"aws-[a-z0-9-]+\.pooler\.supabase\.com", url.host)
        and (url.username or "").endswith("." + project)
        and url.port in (5432, 6543)
    ):
        pass
    else:
        raise ValueError("Database endpoint and login suffix do not identify the expected Supabase project.")
    return url.set(drivername="postgresql+psycopg")


def table_privilege_issues(conn, names, allow_runtime_rls):
    """Check the same per-table permissions in three database round trips."""
    expected = [(name, permission) for name in names for permission in REQUIRED.get(name, ())]
    grants = {(name, permission): allowed for name, permission, allowed in conn.execute(text("""
        SELECT name, permission, has_table_privilege('public.' || name, permission)
        FROM unnest(CAST(:names AS text[]), CAST(:permissions AS text[])) AS checks(name, permission)
    """), {"names": [name for name, _ in expected], "permissions": [perm for _, perm in expected]}).tuples()}

    properties = {row["name"]: row for row in conn.execute(text("""
        SELECT checks.name, pg_has_role(c.relowner, 'MEMBER') AS owner_member,
               has_table_privilege(c.oid, 'TRUNCATE') AS can_truncate,
               row_security_active(c.oid) AS rls_active,
               (:allow_rls AND EXISTS (
                   SELECT 1 FROM pg_policies
                   WHERE schemaname='public' AND tablename=checks.name
                     AND policyname='wellnexa_runtime_access' AND roles=ARRAY[current_user]::name[]
                     AND cmd='ALL' AND permissive='PERMISSIVE' AND qual='true' AND with_check='true'
               )) AS exact_policy
        FROM unnest(CAST(:names AS text[])) AS checks(name)
        JOIN pg_catalog.pg_class c ON c.oid=to_regclass('public.' || checks.name)
    """), {"names": names, "allow_rls": allow_runtime_rls}).mappings()}

    client_access = {(name, role): granted for name, role, granted in conn.execute(text("""
        SELECT checks.name, clients.role,
            CASE WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname=clients.role)
            THEN has_any_column_privilege(CAST(clients.role AS name), 'public.' || checks.name, 'SELECT,INSERT,UPDATE,REFERENCES')
               OR has_table_privilege(CAST(clients.role AS name), 'public.' || checks.name, 'DELETE,TRUNCATE,TRIGGER')
            ELSE false END
        FROM unnest(CAST(:names AS text[])) AS checks(name)
        CROSS JOIN unnest(CAST(:roles AS text[])) AS clients(role)
    """), {"names": names, "roles": list(CLIENT_ROLES)}).tuples()}

    issues = []
    for name in names:
        target = f"public.{name}"
        for privilege in REQUIRED.get(name, ()):
            if not grants[name, privilege]:
                issues.append(f"Runtime login needs {privilege} on {target}.")
        checked = properties[name]
        if checked["owner_member"]:
            issues.append(f"Runtime login owns or can act as the owner of {target}.")
        if checked["can_truncate"]:
            issues.append(f"Runtime login can truncate {target}.")
        if name in REQUIRED and checked["rls_active"] and not checked["exact_policy"]:
            issues.append(f"Runtime row-security policies for {target} require isolated CRUD review.")
        for role in CLIENT_ROLES:
            if client_access[name, role]:
                issues.append(f"Browser-facing Supabase role {role} has grants on {target}.")
    return issues


def database_issues(conn, *, allow_runtime_rls=False, allow_pending_reminder=False):
    """Inspect privilege and schema metadata using the exact runtime login."""
    issues = []
    if conn.execute(text("""
        SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls OR rolreplication
        FROM pg_catalog.pg_roles WHERE rolname=current_user
    """)).scalar_one():
        issues.append("Runtime login has elevated database attributes.")
    if conn.execute(text("""
        SELECT has_schema_privilege('public','CREATE') OR has_database_privilege(current_database(),'CREATE')
    """)).scalar_one():
        issues.append("Runtime login can create schema objects.")
    role_checks = dict(conn.execute(text("""
        SELECT role, pg_has_role(CAST(role AS name), 'MEMBER')
        FROM unnest(CAST(:roles AS text[])) AS r(role)
    """), {"roles": list(DANGEROUS_ROLES)}).tuples().all())
    for role in DANGEROUS_ROLES:
        if role_checks[role]:
            issues.append(f"Runtime login is a member of {role}.")
    inspector = inspect(conn)
    names = {table.name for table in metadata.tables.values() if table.schema in (None, "public")} | {"alembic_version"}
    tables = set(inspector.get_table_names(schema="public"))
    expected = set(ScriptDirectory.from_config(Config(str(REVISION_PATH))).get_heads())
    revision = None
    can_read_revision = "alembic_version" in tables and conn.execute(
        text("SELECT has_table_privilege('public.alembic_version','SELECT')")).scalar_one()
    if can_read_revision:
        revision = set(conn.scalars(text("SELECT version_num FROM public.alembic_version")))
    pending = (allow_pending_reminder and expected == {"0004_reminder_delivery"}
               and revision == {"0003_postgres_audit_guard"})
    # A partial installation is not an allowed transition.
    if pending and not (tables & {"reminder_preferences", "reminder_delivery"}):
        names -= {"reminder_preferences", "reminder_delivery"}
    else:
        pending = False
    if names - tables:
        issues.append("Missing application tables: " + ", ".join(sorted(names - tables)) + ".")
    present = sorted(names & tables)
    reflected = inspector.get_multi_columns(schema="public", filter_names=present) if present else {}
    columns_by_table = {name: {c["name"] for c in cols} for (_, name), cols in reflected.items()}
    for table in metadata.tables.values():
        if table.schema in (None, "public") and table.name in tables:
            if not set(table.c.keys()) <= columns_by_table.get(table.name, set()):
                issues.append(f"Missing modeled columns in public.{table.name}.")
    if present:
        issues.extend(table_privilege_issues(conn, present, allow_runtime_rls))
    if conn.execute(text("""
        SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname='wellnexa_ops')
    """)).scalar_one() and conn.execute(text("""
        SELECT has_schema_privilege('wellnexa_ops','USAGE') OR has_schema_privilege('wellnexa_ops','CREATE')
    """)).scalar_one():
        issues.append("Runtime login can access the private operator schema.")
    if {"users", "audit"} <= tables:
        expected_triggers = {
            ("audit", "wellnexa_audit_protect_update"), ("audit", "wellnexa_audit_protect_delete"),
            ("users", "wellnexa_audit_anonymize"),
        }
        triggers = set(conn.execute(text("""
            SELECT c.relname, t.tgname FROM pg_catalog.pg_trigger t
            JOIN pg_catalog.pg_class c ON c.oid=t.tgrelid
            JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relname IN ('users','audit')
              AND NOT t.tgisinternal AND t.tgenabled IN ('O','A')
        """)).tuples())
        if not expected_triggers <= triggers:
            issues.append("Required PostgreSQL audit triggers are missing or disabled.")
    if "users" in tables:
        user_columns = columns_by_table.get("users", set())
        protected = [column for column in ("role", "verified", "operator_disabled") if column in user_columns]
        updates = dict(conn.execute(text("""
            SELECT col, has_column_privilege('public.users', col, 'UPDATE')
            FROM unnest(CAST(:columns AS text[])) AS checked(col)
        """), {"columns": [*USER_UPDATE, *protected]}).tuples().all())
        for column in USER_UPDATE:
            if not updates[column]:
                issues.append(f"Runtime login needs UPDATE on public.users.{column}.")
        for column in protected:
            if updates[column]:
                issues.append(f"Runtime login can change privileged public.users.{column}.")
    if "audit" in tables:
        if not conn.execute(text("""
            SELECT COALESCE(has_sequence_privilege(pg_get_serial_sequence('public.audit','id'),'USAGE'),false)
        """)).scalar_one():
            issues.append("Runtime login needs USAGE on the audit ID sequence.")
        if conn.execute(text("SELECT has_any_column_privilege('public.audit','UPDATE')")).scalar_one():
            issues.append("Runtime login can change existing audit events.")
    if revision is not None and revision != expected and not pending:
        issues.append("Database Alembic revision is not the release head.")
    return issues


def postgres_report_issues(conn):
    if conn.execute(text("SELECT EXISTS (SELECT 1 FROM public.documents WHERE storage_path IS NOT NULL)")).scalar_one():
        return ["Existing object-backed reports must be migrated and verified before switching to PostgreSQL report storage."]
    return []


def storage_issue(project):
    if (
        storage.SUPABASE_URL != f"https://{project}.supabase.co"
        or not storage.is_configured()
        or not re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", storage.SUPABASE_BUCKET_NAME)
        or storage.SUPABASE_SERVICE_ROLE_KEY.startswith("sb_publishable_")
    ):
        return "Storage configuration does not match the expected project and backend-private key."
    try:
        response = httpx.get(f"{storage.SUPABASE_URL}/storage/v1/bucket/{storage.SUPABASE_BUCKET_NAME}",
                             headers=storage._headers(), timeout=10, follow_redirects=False)
        response.raise_for_status()
        info = response.json()
    except (httpx.HTTPError, ValueError):
        return "Could not read Storage bucket metadata using the configured backend key."
    if not isinstance(info, dict) or info.get("id") != storage.SUPABASE_BUCKET_NAME or info.get("public") is not False:
        return "Bucket identity or private status did not match."
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-project-ref", required=True)
    args = parser.parse_args()
    try:
        url = hosted_url(os.getenv("WELLNEXA_PREFLIGHT_URL", ""), args.expected_project_ref)
    except ValueError as exc:
        print(f"Blocked: {exc}", file=sys.stderr)
        return 1
    engine = create_engine(url, hide_parameters=True, connect_args={"prepare_threshold": None})
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql("SET LOCAL statement_timeout TO '10s'")
            issues = database_issues(conn, allow_runtime_rls=storage.postgres_only())
            if storage.postgres_only() and not issues:
                issues.extend(postgres_report_issues(conn))
    except Exception:
        print("Blocked: could not complete the read-only database inspection. Verify the DSN, certificate, and grants privately.",
              file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    storage_error = None if storage.postgres_only() else storage_issue(args.expected_project_ref)
    if storage.postgres_only() and storage.SUPABASE_SERVICE_ROLE_KEY:
        storage_error = "PostgreSQL report mode must not have a Supabase service-role key."
    if storage_error:
        issues.append(storage_error)
    for issue in issues:
        print(f"Blocked: {issue}", file=sys.stderr)
    if issues:
        return 1
    print("Read-only database and private report storage checks passed. Verify restore and synthetic workflows separately.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
