"""Reconcile the known legacy PostgreSQL bootstrap shape; never stamp a revision."""
import argparse
import re

from alembic.autogenerate import produce_migrations
from alembic.migration import MigrationContext
from alembic.operations import Operations, ops
from sqlalchemy import inspect

from backend.schema_models import baseline_metadata
from migrations.connection import migration_engine

NEW_COLUMNS = {("users", "email_verified"), ("documents", "storage_path")}
NEW_TABLES = {"email_verifications", "password_reset_otps"}
NEW_INDEX = ("password_reset_otps", "idx_password_reset_otps_email")
CHECKS = {
    "users": ("role = ANY (ARRAY['patient'::text, 'doctor'::text, 'admin'::text])",),
    "documents": ("state = ANY (ARRAY['queued'::text, 'running'::text, 'done'::text])",),
}
PARTIAL_INDEXES = {
    "doctor_slot": "doctor IS NOT NULL AND status = ANY (ARRAY['requested'::text, 'approved'::text])",
    "patient_slot": "status = ANY (ARRAY['requested'::text, 'approved'::text, 'scheduled'::text])",
}


def normalized(sql):
    return re.sub(r"[\s()]", "", sql.lower())


def compare(conn):
    def include_name(name, type_, parent_names):
        return type_ != "table" or name in baseline_metadata.tables

    context = MigrationContext.configure(
        conn, opts={"compare_type": True, "compare_server_default": True, "include_name": include_name},
    )
    planned = produce_migrations(context, baseline_metadata).upgrade_ops.ops
    flat = [sub for op in planned for sub in (op.ops if isinstance(op, ops.ModifyTableOps) else [op])]
    accepted = []
    for op in flat:
        if isinstance(op, ops.AddColumnOp) and (op.table_name, op.column.name) in NEW_COLUMNS:
            accepted.append((0, f"{op.table_name}.{op.column.name}", op))
        elif isinstance(op, ops.CreateTableOp) and op.table_name in NEW_TABLES:
            accepted.append((1, op.table_name, op))
        elif isinstance(op, ops.CreateIndexOp) and (op.table_name, op.index_name) == NEW_INDEX:
            accepted.append((2, op.index_name, op))
        else:
            raise RuntimeError(f"Unexpected schema difference: {type(op).__name__} "
                               f"in {getattr(op, 'table_name', 'application schema')}. Review manually.")

    inspector = inspect(conn)
    for name, table in baseline_metadata.tables.items():
        if not inspector.has_table(name, schema="public"):
            if name not in NEW_TABLES:
                raise RuntimeError(f"Missing legacy table {name}. Review manually.")
            continue
        pk = inspector.get_pk_constraint(name, schema="public")["constrained_columns"]
        if pk != list(table.primary_key.columns.keys()):
            raise RuntimeError(f"Unexpected primary key in {name}. Review manually.")
        actual_checks = {normalized(row["sqltext"]) for row in inspector.get_check_constraints(name, schema="public")}
        if actual_checks != {normalized(expression) for expression in CHECKS.get(name, ())}:
            raise RuntimeError(f"Unexpected check constraints in {name}. Review manually.")
    appointment_indexes = inspect(conn).get_indexes("appointments", schema="public")
    for name, expected in PARTIAL_INDEXES.items():
        found = next((idx for idx in appointment_indexes if idx["name"] == name), None)
        predicate = (found or {}).get("dialect_options", {}).get("postgresql_where", "")
        if not found or not found["unique"] or normalized(predicate) != normalized(expected):
            raise RuntimeError(f"Unexpected appointment index {name}. Review manually.")
    return context, sorted(accepted, key=lambda item: item[:2])


def reconcile(engine, *, apply=False, confirm_database=None):
    with engine.begin() as conn:
        if not apply:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        conn.exec_driver_sql("SET LOCAL search_path TO public")
        if apply:
            name = conn.exec_driver_sql("SELECT current_database()").scalar_one()
            if name != confirm_database:
                raise RuntimeError("Provide the exact approved database name with --confirm-database.")
            conn.exec_driver_sql("SET LOCAL lock_timeout TO '5s'")
            conn.exec_driver_sql("SELECT pg_catalog.pg_advisory_xact_lock(629734465298105601)")
        if inspect(conn).has_table("alembic_version", schema="public"):
            if conn.exec_driver_sql("SELECT 1 FROM public.alembic_version LIMIT 1").first():
                raise RuntimeError("Database already has Alembic history; use reviewed migrations.")
        context, plan = compare(conn)
        if apply:
            operation = Operations(context)
            for _, _, change in plan:
                operation.invoke(change)
            if compare(conn)[1]:
                raise RuntimeError("Baseline verification failed; all changes rolled back.")
        return [item[1] for item in plan]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Apply known additive changes only after a restore rehearsal and approval.")
    parser.add_argument("--confirm-database")
    args = parser.parse_args()
    engine = migration_engine()
    try:
        plan = reconcile(engine, apply=args.apply, confirm_database=args.confirm_database)
    finally:
        engine.dispose()
    print(("Applied: " if args.apply else "Pending additions: ") + (", ".join(plan) or "none"))
    print("No Alembic version was stamped. Schema adoption requires separate review.")


if __name__ == "__main__":
    main()
