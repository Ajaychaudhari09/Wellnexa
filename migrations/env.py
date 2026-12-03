"""Run explicitly authorized PostgreSQL migrations under a dedicated role."""
from alembic import context

from backend.schema_models import metadata
from migrations.connection import migration_engine

if context.is_offline_mode():
    raise RuntimeError("Offline migration execution is disabled: the baseline must inspect its target.")


def include_name(name, type_, parent_names):
    # Restrict autogenerate to owned tables; never propose drops for unrelated objects.
    if type_ == "schema":
        return name in (None, "public", "wellnexa_ops")
    if type_ == "table":
        schema = parent_names.get("schema_name")
        return (name if schema in (None, "public") else f"{schema}.{name}") in metadata.tables
    return True


engine = migration_engine()
try:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata,
                          version_table_schema="public", compare_type=True, include_schemas=True,
                          compare_server_default=True, include_name=include_name)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
