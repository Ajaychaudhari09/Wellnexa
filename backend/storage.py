import os
import re
from urllib.parse import quote

import httpx

DOCUMENT_STORAGE = os.getenv("WELLNEXA_DOCUMENT_STORAGE", "").strip().lower()


def postgres_only() -> bool:
    return DOCUMENT_STORAGE == "postgres"


SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_BUCKET_NAME = os.getenv("SUPABASE_BUCKET_NAME", "wellnexa-documents")


def is_configured() -> bool:
    return not postgres_only() and bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY and SUPABASE_BUCKET_NAME)


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {"apikey": SUPABASE_SERVICE_ROLE_KEY}
    # New Supabase secret API keys are not JWTs. The legacy service_role key is.
    if not SUPABASE_SERVICE_ROLE_KEY.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
    if extra:
        headers.update(extra)
    return headers


def object_path(user_id: str, document_id: str, filename: str) -> str:
    safe_name = re.sub(r"[^\w.\-]", "_", filename)[:120].strip("._") or "document"
    return f"{user_id}/{document_id}_{safe_name}"


def upload_bytes(path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    if not is_configured():
        raise RuntimeError("Supabase Storage is not configured.")
    encoded = quote(path, safe="/")
    url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET_NAME}/{encoded}"
    resp = httpx.post(
        url,
        content=data,
        headers=_headers({"Content-Type": content_type, "x-upsert": "true"}),
        timeout=30.0,
    )
    resp.raise_for_status()
    return path


def download_bytes(path: str) -> bytes:
    if not is_configured():
        raise RuntimeError("Supabase Storage is not configured.")
    encoded = quote(path, safe="/")
    url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET_NAME}/{encoded}"
    resp = httpx.get(url, headers=_headers(), timeout=30.0)
    resp.raise_for_status()
    return resp.content


def create_signed_url(path: str, expires_in: int = 300) -> str:
    if not is_configured():
        raise RuntimeError("Supabase Storage is not configured.")
    encoded = quote(path, safe="/")
    url = f"{SUPABASE_URL}/storage/v1/object/sign/{SUPABASE_BUCKET_NAME}/{encoded}"
    resp = httpx.post(
        url,
        json={"expiresIn": expires_in},
        headers=_headers({"Content-Type": "application/json"}),
        timeout=15.0,
    )
    resp.raise_for_status()
    signed = resp.json().get("signedURL", "")
    if signed.startswith("http"):
        return signed
    return f"{SUPABASE_URL}/storage/v1{signed}"


def delete_object(path: str) -> None:
    if not path:
        return
    if not is_configured():
        raise RuntimeError("Private document storage is not configured.")
    encoded = quote(path, safe="/")
    url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET_NAME}/{encoded}"
    response = httpx.delete(url, headers=_headers(), timeout=15.0)
    if response.status_code == 404:
        try:
            body = response.json()
        except ValueError:
            body = {}
        if isinstance(body, dict) and body.get("code") == "NoSuchKey":
            return  # Same object was already deleted; other 404s require investigation.
    response.raise_for_status()
