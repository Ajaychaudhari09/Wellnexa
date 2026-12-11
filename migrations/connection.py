"""Migration connections never share or fall back to application credentials."""
import os
from pathlib import PurePosixPath

from sqlalchemy import create_engine, event, pool
from sqlalchemy.engine import make_url


def migration_engine():
    value = os.getenv("WELLNEXA_MIGRATION_URL", "").strip()
    if not value:
        raise RuntimeError("Set WELLNEXA_MIGRATION_URL explicitly; DATABASE_URL is never used.")
    if value.startswith("postgres://"):
        value = "postgresql://" + value[len("postgres://"):]
    try:
        url = make_url(value)
    except Exception:
        raise RuntimeError("WELLNEXA_MIGRATION_URL is invalid.") from None
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("WELLNEXA_MIGRATION_URL must use PostgreSQL and psycopg.")
    hosts = url.normalized_query.get("host", (url.host,))
    local = len(hosts) == 1 and hosts[0] and (
        hosts[0] in {"127.0.0.1", "localhost", "::1"} or PurePosixPath(hosts[0]).is_absolute()
    ) and "hostaddr" not in url.query
    if not local and url.query.get("sslmode") != "verify-full":
        raise RuntimeError("Remote migration connections require sslmode=verify-full.")
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)

    @event.listens_for(engine, "connect", insert=True)
    def public_schema(dbapi_connection, _):
        # Apply as a session command instead of relying on a pooler's support
        # for libpq startup options. Migrations require direct/session mode.
        current_autocommit = dbapi_connection.autocommit
        try:
            dbapi_connection.autocommit = True
            with dbapi_connection.cursor() as cursor:
                cursor.execute("SET search_path TO public")
        finally:
            dbapi_connection.autocommit = current_autocommit

    return engine
