"""Non-network checks for hosted PostgreSQL and Supabase Storage release checks."""
import pytest

from backend import storage
from migrations.preflight import hosted_url, storage_issue

PROJECT = "projectfixture123456"
BUCKET = "wellnexa-documents"


def test_hosted_preflight_validates_supabase_identity_and_tls():
    dsn = f"postgresql://wellnexa_app:synthetic@db.{PROJECT}.supabase.co/postgres"
    assert hosted_url(dsn + "?sslmode=verify-full", PROJECT).drivername == "postgresql+psycopg"
    pooler = f"postgresql://wellnexa_app.{PROJECT}:synthetic@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    assert hosted_url(pooler + "?sslmode=verify-full", PROJECT).port == 5432
    with pytest.raises(ValueError, match="sslmode=verify-full"):
        hosted_url(dsn + "?sslmode=require", PROJECT)
    with pytest.raises(ValueError, match="expected Supabase project"):
        hosted_url(pooler.replace(PROJECT, "anotherfixture54321") + "?sslmode=verify-full", PROJECT)
    with pytest.raises(ValueError, match="must not override"):
        hosted_url(dsn + "?sslmode=verify-full&hostaddr=127.0.0.1", PROJECT)


@pytest.mark.parametrize("key", ["sb_secret_synthetic", "eyJ.synthetic.fixture"])
def test_storage_bucket_preflight_checks_privacy_without_object_access(monkeypatch, key):
    monkeypatch.setattr(storage, "SUPABASE_URL", f"https://{PROJECT}.supabase.co")
    monkeypatch.setattr(storage, "SUPABASE_SERVICE_ROLE_KEY", key)
    monkeypatch.setattr(storage, "SUPABASE_BUCKET_NAME", BUCKET)
    seen = []
    public = False

    class Result:
        def raise_for_status(self):
            pass

        def json(self):
            return {"id": BUCKET, "public": public}

    def get(url, *, headers, timeout, follow_redirects):
        seen.append(url)
        assert headers["apikey"] == key
        assert not follow_redirects
        if key.startswith("sb_secret_"):
            assert "Authorization" not in headers
        else:
            assert headers["Authorization"] == f"Bearer {key}"
        return Result()

    monkeypatch.setattr(storage.httpx, "get", get)
    assert storage_issue(PROJECT) is None
    assert seen == [f"https://{PROJECT}.supabase.co/storage/v1/bucket/{BUCKET}"]
    public = True
    assert "private status" in storage_issue(PROJECT)
    assert "expected project" in storage_issue("anotherfixture54321")
    assert len(seen) == 2
