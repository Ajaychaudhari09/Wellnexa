"""Optional restricted PostgreSQL role rehearsal in an empty loopback test DB."""
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic.command import upgrade
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import make_url

from migrations.preflight import REQUIRED, USER_UPDATE, database_issues, postgres_report_issues


def run(url):
    use_report_rls = os.getenv("WELLNEXA_PG_TEST_REPORT_RLS") == "1"
    target = make_url(url)
    if (
        target.drivername != "postgresql+psycopg"
        or target.host not in ("127.0.0.1", "::1")
        or not (target.database or "").startswith("wellnexa_pg_test_")
        or set(target.query) - {"sslmode"}
    ):
        raise RuntimeError("Use an empty disposable wellnexa_pg_test_* database on numeric loopback.")
    os.environ["WELLNEXA_MIGRATION_URL"] = url
    migration_engine = create_engine(url)
    with migration_engine.begin() as conn:
        if inspect(conn).get_table_names(schema="public"):
            raise RuntimeError("Refusing a nonempty PostgreSQL database.")
    upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    app_role = f"wellnexa_pg_test_runtime_{uuid4().hex[:8]}"  # Owned, unique and safe as a quoted identifier.
    with migration_engine.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        assert "Runtime login has elevated database attributes." in database_issues(conn)
    with migration_engine.begin() as conn:
        conn.exec_driver_sql(f'CREATE ROLE "{app_role}" LOGIN')
        conn.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO "{app_role}"')
        for table, grants in REQUIRED.items():
            conn.exec_driver_sql(f'GRANT {", ".join(grants)} ON public.{table} TO "{app_role}"')
            if use_report_rls:
                conn.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
                conn.exec_driver_sql(f'CREATE POLICY wellnexa_runtime_access ON public.{table} TO "{app_role}" USING (true) WITH CHECK (true)')
        conn.exec_driver_sql(f'GRANT UPDATE ({", ".join(USER_UPDATE)}) ON public.users TO "{app_role}"')
        conn.exec_driver_sql(f'GRANT USAGE ON SEQUENCE public.audit_id_seq TO "{app_role}"')
    runtime_url = target.set(username=app_role, password=None)
    runtime_engine = create_engine(runtime_url)
    with runtime_engine.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        statements = []
        def record(_conn, _cursor, query, *_args):
            statements.append(query)
        event.listen(conn, "before_cursor_execute", record)
        assert not (issues := database_issues(conn, allow_runtime_rls=use_report_rls)), issues
        assert not postgres_report_issues(conn)
        assert len(statements) < 25, len(statements)
        print(f"Schema and permission preflight made {len(statements)} SQL calls.")
    with migration_engine.begin() as conn:
        conn.exec_driver_sql(f'REVOKE SELECT ON public.entries FROM "{app_role}"')
    with runtime_engine.begin() as conn:
        assert "Runtime login needs SELECT on public.entries." in database_issues(conn, allow_runtime_rls=use_report_rls)
    with migration_engine.begin() as conn:
        conn.exec_driver_sql(f'GRANT SELECT ON public.entries TO "{app_role}"')
    runtime_engine.dispose()
    print("PostgreSQL preflight accepts restricted runtime login; refuses migration-owner privileges.")

    # Start the public-path features as a genuine restricted DB login, on local transport.
    from fastapi.testclient import TestClient

    with TemporaryDirectory() as state:
        for key in (
            "WELLNEXA_JWT_KEY", "JWT_SECRET_KEY", "WELLNEXA_DATA_KEY", "WELLNEXA_OLD_KEYS",
            "WELLNEXA_KEY_ID", "WELLNEXA_ADMIN_EMAIL", "WELLNEXA_ADMIN_PASSWORD",
            "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_URL", "WELLNEXA_SMTP_HOST", "EMAIL_HOST",
        ):
            os.environ.pop(key, None)
        os.environ.update(DATABASE_URL=runtime_url.render_as_string(hide_password=False),
                          WELLNEXA_LOCAL_LAUNCH="1", WELLNEXA_TESTING="1", WELLNEXA_NO_WORKER="1",
                          WELLNEXA_STATE=state, WELLNEXA_ENV="", WELLNEXA_DEMO="0", RENDER="false",
                          EMAIL_PROVIDER="", WELLNEXA_DOCUMENT_STORAGE="postgres" if use_report_rls else "")
        from backend.main import app
        from backend.store import connect

        with TestClient(app, headers={"X-WellNexa-Request": "1"}) as client:
            signed_up = client.post("/api/auth/register", json={
                "name": "Synthetic Restricted Role", "email": "restricted-runtime@example.invalid",
                "password": "Synthetic-Rehearsal-Only-3", "role": "patient",
            })
            assert signed_up.status_code == 201, signed_up.text
            assert client.get("/api/auth/me").status_code == 200
            assert client.get("/api/health/workspace").status_code == 200
            # The dashboard can read and append its audit event while an unrelated
            # request holds the normal PostgreSQL write lock.
            with ThreadPoolExecutor(max_workers=1) as executor:
                with connect():
                    result = executor.submit(client.get, "/api/health/workspace").result(timeout=3)
                    assert result.status_code == 200, result.text
            actor = signed_up.json()["id"]
            with connect(write=False) as db:
                assert db.execute("SELECT 1 FROM audit WHERE actor=? AND category='patient_workspace'", (actor,)).fetchone()
            if use_report_rls:
                import fitz
                from backend import files
                with fitz.open() as pdf:
                    page = pdf.new_page()
                    page.insert_text((60, 60), "Synthetic lab report. Hemoglobin: 13.2 g/dL.")
                    raw = pdf.tobytes()
                up = client.post("/api/health/documents", data={"category": "report"},
                                 files={"file": ("fixture.pdf", raw, "application/pdf")})
                assert up.status_code == 202, up.text
                ident = up.json()["id"]
                with connect(write=False) as db:
                    row = db.execute("SELECT body,storage_path FROM documents WHERE id=?", (ident,)).fetchone()
                    assert row["storage_path"] is None and bytes(row["body"]) != raw
                assert files.run_one()
                assert client.get(f"/api/health/documents/{ident}").json()["status"] == "needs_review"
                assert client.get(f"/api/health/documents/{ident}/download").content == raw
                with TestClient(app, headers={"X-WellNexa-Request": "1"}) as second:
                    assert second.post("/api/auth/register", json={
                        "name": "Synthetic Second", "email": "second-runtime@example.invalid",
                        "password": "Synthetic-Rehearsal-Only-4", "role": "patient",
                    }).status_code == 201
                    assert second.get(f"/api/health/documents/{ident}/download").status_code == 404
                print("PostgreSQL RLS runtime stored only ciphertext; OCR and owner downloads work; another account was refused.")
            deleted = client.request("DELETE", "/api/account", json={
                "password": "Synthetic-Rehearsal-Only-3", "confirmation": "DELETE MY ACCOUNT",
            })
            assert deleted.status_code == 200, deleted.text
            with connect(write=False) as db:
                assert not db.execute("SELECT 1 FROM audit WHERE actor=? OR subject=?", (actor, actor)).fetchone()
            if use_report_rls:
                with connect(write=False) as db:
                    assert not db.execute("SELECT 1 FROM documents WHERE id=?", (ident,)).fetchone()
    print("Restricted role can start FastAPI, register, audit, read dashboard and delete a synthetic account.")
    migration_engine.dispose()


if __name__ == "__main__":
    url = os.environ.get("WELLNEXA_PG_TEST_URL")
    if not url:
        raise SystemExit("Set WELLNEXA_PG_TEST_URL to an explicitly disposable loopback database.")
    run(url)
