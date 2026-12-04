import base64
import os
import subprocess
import sys

import pytest


def app_import(tmp_path, setup=None, code="import backend.main"):
    values = {
        **os.environ,
        "WELLNEXA_TESTING": "1",
        "WELLNEXA_STATE": str(tmp_path),
        "RENDER": "true",
        "WELLNEXA_ENV": "production",
        "WELLNEXA_DEMO": "0",
        "WELLNEXA_PUBLIC_URL": "https://api.example.test",
        "FRONTEND_URL": "https://app.example.test",
        "DATABASE_URL": "postgresql://test:test@db.example.test/test?sslmode=verify-full",
        "SUPABASE_DB_URL": "",
        "POSTGRES_URL": "",
        "SUPABASE_URL": "https://storage.example.test",
        "SUPABASE_SERVICE_ROLE_KEY": "synthetic-not-a-real-key",
        "EMAIL_PROVIDER": "resend",
        "RESEND_API_KEY": "synthetic-not-a-real-key",
        "RESEND_FROM": "WellNexa <mail@example.test>",
        "WELLNEXA_JWT_KEY": base64.urlsafe_b64encode(b"j" * 32).decode(),
        "WELLNEXA_DATA_KEY": base64.urlsafe_b64encode(b"d" * 32).decode(),
    }
    return subprocess.run([sys.executable, "-c", code], env={**values, **(setup or {})},
                          capture_output=True, text=True, timeout=15)


@pytest.mark.parametrize("values, message", [
    ({"WELLNEXA_ENV": "development"}, "must use WELLNEXA_ENV=production"),
    ({"WELLNEXA_DEMO": "1"}, "Demo mode is disabled"),
    ({"DATABASE_URL": ""}, "refusing to use local SQLite"),
    ({"DATABASE_URL": "https://test.example.test"}, "Use the database URI, not the Supabase project URL"),
    ({"DATABASE_URL": "postgresql://test@db.example.test/test?sslmode=require"}, "requires sslmode=verify-full"),
    ({"EMAIL_PROVIDER": "gmail_smtp"}, "requires a configured Resend"),
    ({"SUPABASE_SERVICE_ROLE_KEY": ""}, "requires private document storage"),
])
def test_hosted_startup_refuses_unsafe_config(tmp_path, values, message):
    result = app_import(tmp_path, values)
    assert result.returncode != 0
    assert message in result.stderr


def test_hosted_user_application_does_not_mount_local_admin_routes(tmp_path):
    result = app_import(tmp_path, code="""
from backend.main import DEMO, app
assert not DEMO
paths = app.openapi()["paths"]
assert "/api/auth/login" in paths
assert "/api/admin/users" not in paths
assert "/api/admin/account-activity" not in paths
""")
    assert result.returncode == 0, result.stderr



def test_hosted_accepts_quoted_uri_without_weakening_tls(tmp_path):
    result = app_import(
        tmp_path,
        {"DATABASE_URL": "'postgresql+psycopg2://test@db.example.test/test?sslmode=verify-full'"},
        code="from backend.store import DATABASE_URL, _postgres_url; "
             "assert _postgres_url(DATABASE_URL, production=True).drivername == 'postgresql+psycopg'",
    )
    assert result.returncode == 0, result.stderr



def test_render_defaults_to_production_without_explicit_mode(tmp_path):
    result = app_import(tmp_path, {"WELLNEXA_ENV": "", "ENVIRONMENT": "local"}, code="""
from backend.main import DEMO, app
from backend.store import ENVIRONMENT, PRODUCTION
from fastapi.testclient import TestClient
assert PRODUCTION and ENVIRONMENT == "production" and not DEMO
client = TestClient(app, base_url="http://render-internal-probe")
assert client.get("/health").status_code == 200
assert client.get("/api/status").status_code == 400
""")
    assert result.returncode == 0, result.stderr



PROJECT = "wellnexafixtureabcde"
OTHER_PROJECT = "differentfixtureabcd"
STORAGE = f"https://{PROJECT}.supabase.co"
DIRECT = f"postgresql://wellnexa:fixture-password@db.{PROJECT}.supabase.co:5432/postgres?sslmode=verify-full"


@pytest.mark.parametrize("key", ["DATABASE_URL", "SUPABASE_DB_URL", "POSTGRES_URL"])
def test_render_reads_existing_postgres_settings_without_leaking_values(tmp_path, key):
    result = app_import(
        tmp_path, {"DATABASE_URL": "", "SUPABASE_URL": STORAGE, key: DIRECT},
        code=f"from backend.store import DATABASE_ENV_NAME; assert DATABASE_ENV_NAME == {key!r}",
    )
    assert result.returncode == 0, result.stderr
    assert "fixture-password" not in result.stdout + result.stderr


def test_render_refuses_conflict_instead_of_switching_database(tmp_path):
    result = app_import(tmp_path, {"DATABASE_URL": DIRECT, "POSTGRES_URL": DIRECT.replace(PROJECT, OTHER_PROJECT)})
    assert result.returncode != 0
    assert "Conflicting database environment settings" in result.stderr
    assert "fixture-password" not in result.stderr


@pytest.mark.parametrize("url, error", [
    (DIRECT.replace(PROJECT, OTHER_PROJECT), "do not identify the same Supabase project"),
    (DIRECT + "&hostaddr=127.0.0.1", "cannot override its network endpoint"),
    (f"postgresql://runtime.{OTHER_PROJECT}:fixture-password@aws-0-example.pooler.supabase.com:5432/postgres?sslmode=verify-full",
     "do not identify the same Supabase project"),
])
def test_render_checks_database_and_storage_are_for_same_project(tmp_path, url, error):
    result = app_import(tmp_path, {"SUPABASE_URL": STORAGE, "DATABASE_URL": url})
    assert result.returncode != 0
    assert error in result.stderr
    assert "fixture-password" not in result.stderr


def test_render_accepts_session_pooler_of_the_same_project(tmp_path):
    value = f"postgresql://runtime.{PROJECT}:fixture-password@aws-0-example.pooler.supabase.com:5432/postgres?sslmode=verify-full"
    result = app_import(tmp_path, {"SUPABASE_URL": STORAGE, "DATABASE_URL": value})
    assert result.returncode == 0, result.stderr


def test_render_accepts_google_via_signed_https_bridge(tmp_path):
    result = app_import(tmp_path, {
        "EMAIL_PROVIDER": "gmail_vercel",
        "RESEND_API_KEY": "",
        "RESEND_FROM": "",
        "WELLNEXA_MAIL_BRIDGE_URL": "https://app.example.test/api/internal/account-mail",
        "WELLNEXA_MAIL_SHARED_KEY": "bc" * 32,
    })
    assert result.returncode == 0, result.stderr


def test_hosted_postgres_reports_need_no_service_role_key(tmp_path):
    config = {"WELLNEXA_DOCUMENT_STORAGE": "postgres", "SUPABASE_SERVICE_ROLE_KEY": ""}
    result = app_import(tmp_path, config, code="""
from backend.main import app, storage
assert storage.postgres_only() and not storage.is_configured()
assert "/api/admin/users" not in app.openapi()["paths"]
""")
    assert result.returncode == 0, result.stderr
    prohibited = app_import(tmp_path, {**config, "SUPABASE_SERVICE_ROLE_KEY": "not-a-real-key"})
    assert prohibited.returncode != 0
    assert "must not have a Supabase service-role key" in prohibited.stderr
