import base64
import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv():
    if os.getenv("WELLNEXA_TESTING") == "1" or os.getenv("PYTEST_CURRENT_TEST"):
        return
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        if key:
            os.environ.setdefault(key, val)


_load_dotenv()

STATE = Path(os.getenv("WELLNEXA_STATE", ROOT / ".state"))
PRODUCTION = os.getenv("WELLNEXA_ENV") == "production"
ENVIRONMENT = os.getenv("ENVIRONMENT", "production" if PRODUCTION else "local").lower()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DIRECT_URL = os.getenv("DIRECT_URL", "").strip() or DATABASE_URL
USE_POSTGRES = DATABASE_URL.startswith(("postgres://", "postgresql://"))
STATE.mkdir(mode=0o700, parents=True, exist_ok=True)


def _ensure_sslmode(url: str) -> str:
    if not url or "sslmode=" in url:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}sslmode=require"


def secret(name, fallback_env=None):
    value = os.getenv(name) or (os.getenv(fallback_env) if fallback_env else None)
    if not value:
        if PRODUCTION:
            raise RuntimeError(f"{name} is required")
        path = STATE / name.lower()
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as handle:
                handle.write(base64.urlsafe_b64encode(os.urandom(32)).decode())
        except FileExistsError:
            pass
        value = path.read_text()
    try:
        key = base64.b64decode(value, altchars=b"-_", validate=True)
        if len(key) == 32:
            return key
    except Exception:
        pass
    if fallback_env and os.getenv(fallback_env) and len(value.encode()) >= 32:
        return hashlib.sha256(value.encode()).digest()
    raise RuntimeError(f"{name} must encode 32 bytes")


SIGNING_KEY = secret("WELLNEXA_JWT_KEY", fallback_env="JWT_SECRET_KEY")
KEY_ID = os.getenv("WELLNEXA_KEY_ID", "v1")


def old_keys(raw, current_id):
    """Reject ambiguous envelopes and malformed rotation keys before opening data."""
    values = json.loads(raw)
    if not isinstance(values, dict) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", current_id):
        raise ValueError("Use a valid key ID and a JSON object for old keys.")
    result = {}
    for ident, value in values.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", ident) or ident == current_id or not isinstance(value, str):
            raise ValueError("Old key IDs must be valid and distinct from the current ID.")
        key = base64.b64decode(value, altchars=b"-_", validate=True)
        if len(key) != 32:
            raise ValueError("Each old data key must encode 32 bytes.")
        result[ident] = key
    return result


KEYS = old_keys(os.getenv("WELLNEXA_OLD_KEYS", "{}"), KEY_ID)
KEYS[KEY_ID] = secret("WELLNEXA_DATA_KEY")
if SIGNING_KEY in KEYS.values():
    raise RuntimeError("Use separate JWT signing and data encryption keys.")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')), password TEXT NOT NULL,
 registration BLOB, verified INTEGER NOT NULL DEFAULT 0, totp BLOB,
 pending_totp BLOB, totp_step INTEGER NOT NULL DEFAULT -1,
 failures INTEGER NOT NULL DEFAULT 0, locked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS refresh (
 hash TEXT PRIMARY KEY, family TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
 used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS resets (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS limits (
 key TEXT PRIMARY KEY, expires INTEGER NOT NULL, count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, created INTEGER NOT NULL, payload BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS entries_owner_kind ON entries(owner,kind,created);
CREATE TABLE IF NOT EXISTS documents (
 id TEXT PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE, body BLOB NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','running','done')), lease INTEGER NOT NULL DEFAULT 0,
 storage_path TEXT
);
CREATE TABLE IF NOT EXISTS appointments (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT REFERENCES users(id) ON DELETE SET NULL, slot INTEGER NOT NULL,
 status TEXT NOT NULL, payload BLOB NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS doctor_slot ON appointments(doctor,slot)
 WHERE doctor IS NOT NULL AND status IN ('requested','approved');
CREATE UNIQUE INDEX IF NOT EXISTS patient_slot ON appointments(patient,slot)
 WHERE status IN ('requested','approved','scheduled');
CREATE TABLE IF NOT EXISTS grants (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 category TEXT NOT NULL, expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS grant_lookup ON grants(doctor,patient,category,expires);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, time INTEGER NOT NULL, actor TEXT, subject TEXT,
 action TEXT NOT NULL, category TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_subject ON audit(subject,time);
CREATE TRIGGER IF NOT EXISTS audit_protect_update BEFORE UPDATE ON audit
 WHEN NEW.id IS NOT OLD.id OR NEW.time IS NOT OLD.time OR NEW.action IS NOT OLD.action OR NEW.category IS NOT OLD.category
 OR (NEW.actor IS NOT OLD.actor AND (NEW.actor IS NOT NULL OR EXISTS(SELECT 1 FROM users WHERE id=OLD.actor)))
 OR (NEW.subject IS NOT OLD.subject AND (NEW.subject IS NOT NULL OR EXISTS(SELECT 1 FROM users WHERE id=OLD.subject)))
 BEGIN SELECT RAISE(ABORT, 'Audit entries are immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_protect_delete BEFORE DELETE ON audit
 WHEN OLD.time >= unixepoch() - 15552000
 BEGIN SELECT RAISE(ABORT, 'Audit retention window'); END;
CREATE TRIGGER IF NOT EXISTS audit_anonymize AFTER DELETE ON users
 BEGIN
   UPDATE audit SET actor=NULL WHERE actor=OLD.id;
   UPDATE audit SET subject=NULL WHERE subject=OLD.id;
 END;
CREATE TABLE IF NOT EXISTS knowledge (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, publisher TEXT NOT NULL, url TEXT NOT NULL,
 license TEXT NOT NULL, summary TEXT NOT NULL, approver TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_migrations (
 version INTEGER PRIMARY KEY, applied_at INTEGER NOT NULL, description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS email_verifications (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS password_reset_otps (
 id TEXT PRIMARY KEY,
 user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 email TEXT NOT NULL,
 otp_hash TEXT NOT NULL,
 expires_at INTEGER NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0,
 used INTEGER NOT NULL DEFAULT 0,
 created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_password_reset_otps_email ON password_reset_otps(email, created_at);
"""

PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')), password TEXT NOT NULL,
 registration BYTEA, verified INTEGER NOT NULL DEFAULT 0, totp BYTEA,
 pending_totp BYTEA, totp_step BIGINT NOT NULL DEFAULT -1,
 failures INTEGER NOT NULL DEFAULT 0, locked BIGINT NOT NULL DEFAULT 0,
 email_verified INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires BIGINT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS refresh (
 hash TEXT PRIMARY KEY, family TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
 used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS resets (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS limits (
 key TEXT PRIMARY KEY, expires BIGINT NOT NULL, count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, created BIGINT NOT NULL, payload BYTEA NOT NULL
);
CREATE INDEX IF NOT EXISTS entries_owner_kind ON entries(owner,kind,created);
CREATE TABLE IF NOT EXISTS documents (
 id TEXT PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE, body BYTEA NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','running','done')), lease BIGINT NOT NULL DEFAULT 0,
 storage_path TEXT
);
CREATE TABLE IF NOT EXISTS appointments (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT REFERENCES users(id) ON DELETE SET NULL, slot BIGINT NOT NULL,
 status TEXT NOT NULL, payload BYTEA NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS doctor_slot ON appointments(doctor,slot)
 WHERE doctor IS NOT NULL AND status IN ('requested','approved');
CREATE UNIQUE INDEX IF NOT EXISTS patient_slot ON appointments(patient,slot)
 WHERE status IN ('requested','approved','scheduled');
CREATE TABLE IF NOT EXISTS grants (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 category TEXT NOT NULL, expires BIGINT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS grant_lookup ON grants(doctor,patient,category,expires);
CREATE TABLE IF NOT EXISTS audit (
 id BIGSERIAL PRIMARY KEY, time BIGINT NOT NULL, actor TEXT, subject TEXT,
 action TEXT NOT NULL, category TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_subject ON audit(subject,time);
CREATE TABLE IF NOT EXISTS knowledge (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, publisher TEXT NOT NULL, url TEXT NOT NULL,
 license TEXT NOT NULL, summary TEXT NOT NULL, approver TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_migrations (
 version INTEGER PRIMARY KEY, applied_at BIGINT NOT NULL, description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS email_verifications (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS password_reset_otps (
 id TEXT PRIMARY KEY,
 user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 email TEXT NOT NULL,
 otp_hash TEXT NOT NULL,
 expires_at BIGINT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0,
 used INTEGER NOT NULL DEFAULT 0,
 created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_password_reset_otps_email ON password_reset_otps(email, created_at);
"""


def now():
    return int(time.time())


def uid():
    return uuid4().hex


class _HybridRow(dict):
    def __init__(self, cols, values):
        super().__init__(zip(cols, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _hybrid_row_factory(cursor):
    cols = [desc[0] for desc in cursor.description] if cursor.description else []
    def make_row(values):
        return _HybridRow(cols, values)
    return make_row


def _translate_sql(sql: str) -> str:
    # Translate SQLite ? placeholders outside single-quoted string literals to %s
    out = []
    in_str = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            in_str = not in_str
            out.append(ch)
        elif ch == "?" and not in_str:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    translated = "".join(out)
    if re.match(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\s+", translated, re.IGNORECASE):
        translated = re.sub(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\s+", "INSERT INTO ", translated, count=1, flags=re.IGNORECASE)
        translated = translated.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    translated = re.sub(r"\browid\b", "ctid", translated)
    return translated


class _PgConn:
    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql: str, params=()):
        cur = self._conn.cursor(row_factory=_hybrid_row_factory)
        pg_params = tuple(int(p) if isinstance(p, bool) else p for p in params) if params else params
        cur.execute(_translate_sql(sql), pg_params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


@contextmanager
def connect(write=True):
    if USE_POSTGRES:
        import psycopg
        conn = psycopg.connect(_ensure_sslmode(DATABASE_URL), prepare_threshold=None)
        db = _PgConn(conn)
        try:
            yield db
            if write:
                db.commit()
            else:
                db.rollback()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
        return

    db = sqlite3.connect(STATE / "wellnexa.db", timeout=8, isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA secure_delete=ON")
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def initialize():
    if USE_POSTGRES:
        import psycopg
        with psycopg.connect(_ensure_sslmode(DIRECT_URL), prepare_threshold=None) as conn:
            with conn.cursor() as cur:
                for stmt in PG_SCHEMA.split(";"):
                    s = stmt.strip()
                    if s:
                        cur.execute(s)
                cur.execute("INSERT INTO schema_migrations VALUES(1, %s, 'Baseline standalone schema') ON CONFLICT DO NOTHING", (now(),))
                cur.execute("INSERT INTO schema_migrations VALUES(2, %s, 'Add email_verified and email_verifications') ON CONFLICT DO NOTHING", (now(),))
                cur.execute("INSERT INTO schema_migrations VALUES(3, %s, 'Add password_reset_otps and documents.storage_path') ON CONFLICT DO NOTHING", (now(),))
            conn.commit()
        return

    path = STATE / "wellnexa.db"
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    os.close(fd)
    with sqlite3.connect(path, timeout=8) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        cols = {row[1] for row in db.execute("PRAGMA table_info(users)").fetchall()}
        if "email_verified" not in cols:
            db.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0")
        doc_cols = {row[1] for row in db.execute("PRAGMA table_info(documents)").fetchall()}
        if "storage_path" not in doc_cols:
            db.execute("ALTER TABLE documents ADD COLUMN storage_path TEXT")
        db.execute("INSERT OR IGNORE INTO schema_migrations VALUES(1, ?, 'Baseline standalone schema')", (now(),))
        db.execute("INSERT OR IGNORE INTO schema_migrations VALUES(2, ?, 'Add email_verified and email_verifications')", (now(),))
        db.execute("INSERT OR IGNORE INTO schema_migrations VALUES(3, ?, 'Add password_reset_otps and documents.storage_path')", (now(),))
        db.commit()


def seal(value, context):
    return seal_bytes(json.dumps(value, ensure_ascii=False).encode(), context)


def seal_bytes(value, context):
    nonce = os.urandom(12)
    return KEY_ID.encode() + b":" + nonce + AESGCM(KEYS[KEY_ID]).encrypt(nonce, value, context.encode())


def open_bytes(value, context):
    key, raw = bytes(value).split(b":", 1)
    return AESGCM(KEYS[key.decode()]).decrypt(raw[:12], raw[12:], context.encode())


def reveal(value, context):
    return json.loads(open_bytes(value, context))


def audit(db, actor, action, category, subject=None):
    db.execute("INSERT INTO audit(time,actor,subject,action,category) VALUES(?,?,?,?,?)",
               (now(), actor, subject if subject is not None else actor, action, category))


def put(db, owner, kind, payload, ident=None):
    ident = ident or uid()
    db.execute("""INSERT INTO entries VALUES(?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET payload=excluded.payload""",
               (ident, owner, kind, now(), seal(payload, f"{owner}:{kind}:{ident}")))
    return ident


def unpack(row):
    return {"id": row["id"], "kind": row["kind"], "created": row["created"],
            **reveal(row["payload"], f'{row["owner"]}:{row["kind"]}:{row["id"]}')}


def entries(db, owner, kinds):
    kinds = tuple(kinds)
    if not kinds:
        return []
    placeholders = ",".join("?" for _ in kinds)
    return [unpack(row) for row in db.execute(
        f"SELECT * FROM entries WHERE owner=? AND kind IN ({placeholders}) ORDER BY created DESC,rowid DESC",
        (owner, *kinds))]
