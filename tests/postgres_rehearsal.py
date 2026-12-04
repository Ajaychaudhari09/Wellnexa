"""Opt-in integration rehearsal for an empty, disposable local PostgreSQL database.

This script creates tables and synthetic rows. It refuses non-loopback hosts,
non-test database names, URL host overrides, and any database with public tables.
"""
import importlib.util
import os
import re
import tempfile
from pathlib import Path

from alembic.command import check, stamp, upgrade
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
url = os.environ.get("WELLNEXA_PG_TEST_URL", "")
if not url:
    raise SystemExit("Set WELLNEXA_PG_TEST_URL to an explicitly disposable loopback database.")
target = make_url(url)
if (
    target.drivername != "postgresql+psycopg"
    or target.host not in ("127.0.0.1", "::1")
    or not (target.database or "").startswith("wellnexa_pg_test_")
    or set(target.query) - {"sslmode"}
):
    raise SystemExit("Only PostgreSQL on numeric loopback and a wellnexa_pg_test_* database is permitted.")
for key in (
    "WELLNEXA_JWT_KEY", "JWT_SECRET_KEY", "WELLNEXA_DATA_KEY", "WELLNEXA_OLD_KEYS",
    "WELLNEXA_KEY_ID", "WELLNEXA_ADMIN_EMAIL", "WELLNEXA_ADMIN_PASSWORD",
    "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_URL", "WELLNEXA_SMTP_HOST", "EMAIL_HOST",
):
    os.environ.pop(key, None)
for key, value in dict(WELLNEXA_MIGRATION_URL=url, DATABASE_URL=url,
                        WELLNEXA_LOCAL_LAUNCH="1", WELLNEXA_TESTING="1", WELLNEXA_NO_WORKER="1",
                        WELLNEXA_ENV="", WELLNEXA_DEMO="0", RENDER="false", EMAIL_PROVIDER="").items():
    os.environ[key] = value
state = tempfile.TemporaryDirectory()
os.environ["WELLNEXA_STATE"] = state.name

from backend import store
from migrations.reconcile_legacy import reconcile

engine = create_engine(url)
try:
    with engine.connect() as conn:
        if inspect(conn).get_table_names(schema="public"):
            raise RuntimeError("This rehearsal requires an empty disposable database.")
    try:
        store.initialize()
        raise AssertionError("Runtime startup created a schema or ignored absence")
    except RuntimeError as exc:
        assert "not initialized" in str(exc), str(exc)
    with engine.connect() as conn:
        assert not inspect(conn).get_table_names(schema="public")
    print("Runtime startup made no DDL or Alembic stamp")

    spec = importlib.util.spec_from_file_location("baseline", Path("migrations/versions/0001_wellnexa_baseline.py"))
    baseline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    ddl = baseline.FROZEN_DDL.replace(",\n email_verified INTEGER NOT NULL DEFAULT 0", "").replace(",\n storage_path TEXT", "")
    ddl = re.sub(r"CREATE TABLE (email_verifications|password_reset_otps) \([\s\S]*?\n\);\n", "", ddl)
    ddl = re.sub(r"CREATE INDEX idx_password_reset_otps_email .*?;", "", ddl)
    with engine.begin() as conn:
        for sql in ddl.split(";"):
            if sql.strip():
                conn.exec_driver_sql(sql.strip())
        conn.exec_driver_sql("INSERT INTO users (id,email,name,role,password) VALUES ('legacy1','legacy@example.invalid','Synthetic','patient','not-a-real-password-hash')")
    expected = {"users.email_verified", "documents.storage_path", "email_verifications",
                "password_reset_otps", "idx_password_reset_otps_email"}
    assert set(reconcile(engine)) == expected
    with engine.connect() as conn:
        assert "email_verified" not in {c["name"] for c in inspect(conn).get_columns("users")}
        assert not inspect(conn).has_table("alembic_version")
    print("Read-only reconciliation planning preserved the old schema")
    assert set(reconcile(engine, apply=True, confirm_database=target.database)) == expected
    assert reconcile(engine) == []
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT email_verified FROM users WHERE id='legacy1'").scalar_one() == 0
        assert not inspect(conn).has_table("alembic_version")
    print("Additive reconciliation preserved the synthetic row and did not stamp")
    stamp(cfg, baseline.revision)
    upgrade(cfg, "head")
    check(cfg)
    store.initialize()
    from backend.main import app
    from fastapi.testclient import TestClient

    headers = {"X-WellNexa-Request": "1"}
    with TestClient(app, headers=headers) as client:
        response = client.post("/api/auth/register", json={
            "name": "Synthetic Check", "email": "app@example.invalid", "password": "SyntheticOnly$1783",
            "role": "patient",
        })
        assert response.status_code == 201, response.text
        patient = response.json()
        assert client.get("/api/auth/me").json()["id"] == patient["id"]
        item = client.post("/api/health/labs", json={
            "name": "Hemoglobin", "day": "2025-10-01", "value": 13.2, "unit": "g/dL", "low": 12, "high": 15,
        })
        assert item.status_code == 201, item.text
        workspace = client.get("/api/health/workspace")
        assert workspace.status_code == 200, workspace.text
        assert any(row["id"] == item.json()["id"] for row in workspace.json()["rows"])
    print("FastAPI + SQLAlchemy PostgreSQL smoke: register, authenticate, persist/reload lab")
    from postgres_proposal_flows import proposal_flows

    proposal_flows(app)
    now = store.now()
    with engine.begin() as conn:
        event_id = conn.exec_driver_sql(
            "INSERT INTO audit(time,actor,subject,action,category) VALUES(%s,'legacy1','legacy1','test','account') RETURNING id",
            (now,),
        ).scalar_one()
    for statement in ("UPDATE audit SET action='modified' WHERE id=%s", "DELETE FROM audit WHERE id=%s"):
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(statement, (event_id,))
        except IntegrityError:
            pass
        else:
            raise AssertionError("Recent audit record should be immutable")
    with engine.begin() as conn:
        conn.exec_driver_sql("DELETE FROM users WHERE id='legacy1'")
        assert conn.exec_driver_sql(
            "SELECT actor,subject,action FROM audit WHERE id=%s", (event_id,),
        ).one() == (None, None, "test")
        stale = conn.exec_driver_sql(
            "INSERT INTO audit(time,action,category) VALUES(%s,'old','account') RETURNING id",
            (now - 15638400,),
        ).scalar_one()
        assert conn.exec_driver_sql("DELETE FROM audit WHERE id=%s", (stale,)).rowcount == 1
    print("PostgreSQL audit: immutable within retention, lawful aging and user anonymization verified")
finally:
    engine.dispose()
    state.cleanup()
