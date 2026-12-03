"""Migration connections never share or fall back to application credentials."""
import os
from pathlib import PurePosixPath

from sqlalchemy import create_engine, pool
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
    return create_engine(url, poolclass=pool.NullPool, hide_parameters=True,
                         connect_args={"options": "-c search_path=public"})
