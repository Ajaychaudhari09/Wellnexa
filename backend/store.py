import base64
import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import make_url

from . import schema_models

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv():
    if os.getenv("WELLNEXA_LOCAL_LAUNCH") == "1" or os.getenv("WELLNEXA_TESTING") == "1" or os.getenv("PYTEST_CURRENT_TEST"):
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


def _database_setting(*, hosted):
    names = ("DATABASE_URL", "SUPABASE_DB_URL", "POSTGRES_URL") if hosted else ("DATABASE_URL",)
    configured = []
    for name in names:
        value = os.getenv(name, "").strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1].strip()
        if value:
            configured.append((name, value))
    if not configured:
        return "DATABASE_URL", ""
    if len({value for _, value in configured}) > 1:
        raise RuntimeError("Conflicting database environment settings. Keep only the intended DATABASE_URL; no database was contacted.")
    return configured[0]


def _postgres_url(value, *, production=False, source="DATABASE_URL"):
    if value.startswith("postgres://"):
        value = "postgresql://" + value[len("postgres://"):]
    try:
        url = make_url(value)
    except Exception:
        raise RuntimeError(f"Invalid PostgreSQL {source}. Use the database URI, not the Supabase project URL.") from None
    if url.drivername not in {"postgresql", "postgresql+psycopg", "postgresql+psycopg2"} or not url.host:
        raise RuntimeError(f"Invalid PostgreSQL {source}. Use the database URI, not the Supabase project URL.")
    if production:
        if url.query.get("sslmode") != "verify-full":
            raise RuntimeError(f"Production {source} requires sslmode=verify-full and a trusted CA.")
        if set(url.query) - {"sslmode", "sslrootcert", "connect_timeout", "application_name"}:
            raise RuntimeError("Production database URI cannot override its network endpoint or use a service file.")
        project_host = urlsplit(os.getenv("SUPABASE_URL", "")).hostname or ""
        project = re.fullmatch(r"([a-z0-9]{16,32})\.supabase\.co", project_host)
        if project:
            ref = project.group(1)
            direct = url.host == f"db.{ref}.supabase.co"
            pooler = re.fullmatch(r"aws-[a-z0-9-]+\.pooler\.supabase\.com", url.host) and (
                (url.username or "").endswith("." + ref) and url.port in (5432, 6543))
            if not (direct or pooler):
                raise RuntimeError("Database URI and SUPABASE_URL do not identify the same Supabase project.")
    return url.set(drivername="postgresql+psycopg")


_load_dotenv()

STATE = Path(os.getenv("WELLNEXA_STATE", ROOT / ".state"))
ON_RENDER = os.getenv("RENDER", "").strip().lower() in {"true", "1"}
MODE = os.getenv("WELLNEXA_ENV", "").strip().lower()
if ON_RENDER and MODE and MODE != "production":
    raise RuntimeError("Render must use WELLNEXA_ENV=production; remove conflicting development settings.")
PRODUCTION = ON_RENDER or MODE == "production"
ENVIRONMENT = "production" if PRODUCTION else os.getenv("ENVIRONMENT", "local").strip().lower()
DATABASE_ENV_NAME, DATABASE_URL = _database_setting(hosted=PRODUCTION)
USE_POSTGRES = bool(DATABASE_URL)
# Only the isolated gateway sets this flag after discarding hosted credentials
# and creating a fresh private scratch directory. Never enable it on production.
HOSTED_DEMO = os.getenv("WELLNEXA_ISOLATED_HOSTED_DEMO") == "1"
if HOSTED_DEMO and (PRODUCTION or USE_POSTGRES or os.getenv("WELLNEXA_DEMO") != "1"
                    or os.getenv("WELLNEXA_LOCAL_LAUNCH") != "1"
                    or STATE.parent != Path("/tmp") or not STATE.name.startswith("wellnexa-college-")
                    or not STATE.is_dir() or STATE.is_symlink()
                    or STATE.stat().st_mode & 0o077):
    raise RuntimeError("College demo requires a private disposable SQLite state directory.")

if PRODUCTION and os.getenv("WELLNEXA_DEMO") == "1":
    raise RuntimeError("Demo mode is disabled for hosted production.")
if PRODUCTION and not USE_POSTGRES:
    raise RuntimeError("Set DATABASE_URL on the active Render backend to the Supabase PostgreSQL URI; refusing to use local SQLite.")
if USE_POSTGRES:
    _postgres_url(DATABASE_URL, production=PRODUCTION, source=DATABASE_ENV_NAME)
STATE.mkdir(mode=0o700, parents=True, exist_ok=True)


def local_admin_enabled():
    """Admin writes are supported only in the local app or isolated unit tests."""
    if PRODUCTION or HOSTED_DEMO or ENVIRONMENT != "local":
        return False
    if USE_POSTGRES:
        if os.getenv("WELLNEXA_LOCAL_LAUNCH") != "1":
            return False
        url = _postgres_url(DATABASE_URL)
        return (url.host in {"127.0.0.1", "::1"}
                and url.database in {"wellnexa_normal", "wellnexa_demo"}
                and dict(url.query) == {"sslmode": "disable"})
    return os.getenv("WELLNEXA_LOCAL_LAUNCH") == "1" or os.getenv("WELLNEXA_TESTING") == "1"


def local_admin_request(request):
    if not local_admin_enabled() or request.client is None:
        return False
    testing = os.getenv("WELLNEXA_TESTING") == "1"

    def loopback(host):
        try:
            return ip_address(host).is_loopback
        except ValueError:
            return host == "localhost"

    client = request.client.host
    hostname = request.url.hostname
    return ((loopback(client) or (testing and client == "testclient"))
            and (loopback(hostname) or (testing and hostname in {"testserver", "test"})))



@lru_cache(maxsize=2)
def _pg_engine(value, production):
    return create_engine(_postgres_url(value, production=production),
                         connect_args={"prepare_threshold": None}, pool_recycle=300,
                         pool_size=5, max_overflow=5, hide_parameters=True)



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
CREATE TABLE IF NOT EXISTS reminder_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    enabled_since INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reminder_delivery (
    fingerprint TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    due_at INTEGER NOT NULL,
    changed INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('attempting','accepted','unconfirmed','retry')),
    attempts INTEGER NOT NULL,
    channel TEXT NOT NULL CHECK(channel IN ('resend','gmail_vercel','mailpit'))
);
CREATE INDEX IF NOT EXISTS reminder_delivery_changed ON reminder_delivery(changed);
CREATE INDEX IF NOT EXISTS reminder_delivery_owner_due ON reminder_delivery(user_id,due_at);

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
 id INTEGER PRIMARY KEY, time INTEGER NOT NULL,
 actor TEXT REFERENCES users(id) ON DELETE SET NULL,
 subject TEXT REFERENCES users(id) ON DELETE SET NULL,
 action TEXT NOT NULL, category TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_subject ON audit(subject,time);
CREATE INDEX IF NOT EXISTS audit_actor ON audit(actor);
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
    translated = re.sub(r"\browid\b", "id", translated)
    return translated


class _PgResult:
    def __init__(self, result):
        self._result = result

    @property
    def rowcount(self):
        return self._result.rowcount

    @staticmethod
    def _map(row):
        if row is None:
            return None
        return _HybridRow(row._mapping.keys(), row)

    def fetchone(self):
        return self._map(self._result.fetchone())

    def fetchall(self):
        return [self._map(row) for row in self._result.fetchall()]

    def __iter__(self):
        return (self._map(row) for row in self._result)


class _PgConn:
    def __init__(self, conn):
        self._conn = conn

    @staticmethod
    def _parameters(params):
        return tuple(int(p) if isinstance(p, bool) else p for p in params)

    def execute(self, sql, params=()):
        if isinstance(sql, str):
            result = self._conn.exec_driver_sql(_translate_sql(sql), self._parameters(params))
        else:
            result = self._conn.execute(sql)
        return _PgResult(result)

    def executemany(self, sql, rows):
        parameters = [self._parameters(row) for row in rows]
        if parameters:
            return _PgResult(self._conn.exec_driver_sql(_translate_sql(sql), parameters))


@contextmanager
def connect(write=True, *, audit_only=False):
    if USE_POSTGRES:
        with _pg_engine(DATABASE_URL, PRODUCTION).begin() as conn:
            if not write:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql("SET LOCAL search_path TO public")
            if write and not audit_only:
                # Preserve BEGIN IMMEDIATE semantics until domain operations have fine-grained locks.
                # ponytail: one DB-level write lock; use finer-grained row locks before scaling.
                conn.exec_driver_sql("SELECT pg_catalog.pg_advisory_xact_lock(629734465298105602)")
            yield _PgConn(conn)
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


def database_ping():
    # A fixed SELECT 1 needs no schema search path, permissions change, or write lock.
    if USE_POSTGRES:
        with _pg_engine(DATABASE_URL, PRODUCTION).connect() as conn:
            conn.exec_driver_sql("SELECT 1").scalar_one()
        return
    with connect(write=False) as db:
        db.execute("SELECT 1").fetchone()


REMINDER_TABLES = {"reminder_preferences", "reminder_delivery"}


def allow_reminder_transition():
    """Production can stay on 0003 only while the new worker is disabled."""
    return PRODUCTION and os.getenv("WELLNEXA_REMINDER_EMAIL_ENABLED") != "1"


def verify_private_report_database():
    """Fail closed before serving reports if runtime or direct access is unsafe."""
    from migrations.preflight import database_issues, postgres_report_issues

    with _pg_engine(DATABASE_URL, True).begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        conn.exec_driver_sql("SET LOCAL statement_timeout TO '10s'")
        issues = database_issues(conn, allow_runtime_rls=True,
                                 allow_pending_reminder=allow_reminder_transition()) + postgres_report_issues(conn)
    if issues:
        raise RuntimeError("Private PostgreSQL report preflight: " + "; ".join(issues))


def initialize():
    if USE_POSTGRES:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        config = Config(str(ROOT / "alembic.ini"))
        expected_heads = set(ScriptDirectory.from_config(config).get_heads())
        if not expected_heads:
            raise RuntimeError("No Alembic revisions are packaged with the application.")
        with _pg_engine(DATABASE_URL, PRODUCTION).begin() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            inspector = inspect(conn)
            if not inspector.has_table("alembic_version", schema="public"):
                raise RuntimeError("PostgreSQL schema is not initialized. Run the reviewed Alembic workflow.")
            current_heads = set(conn.exec_driver_sql("SELECT version_num FROM public.alembic_version").scalars())
            pending_reminder = (allow_reminder_transition() and
                                expected_heads == {"0004_reminder_delivery"} and
                                current_heads == {"0003_postgres_audit_guard"})
            if current_heads != expected_heads and not pending_reminder:
                raise RuntimeError("PostgreSQL schema is not at the application Alembic revision.")
            modeled = {table.name: table for table in schema_models.metadata.tables.values()
                       if table.schema in (None, "public")
                       and not (pending_reminder and table.name in REMINDER_TABLES)}
            # PostgreSQL reflects the required tables in batches, not one network round trip per table.
            column_sets = inspector.get_multi_columns(schema="public", filter_names=list(modeled))
            for name, table in modeled.items():
                reflected = column_sets.get(("public", name))
                if reflected is None:
                    raise RuntimeError(f"PostgreSQL schema is missing table {name}.")
                if not set(table.c.keys()) <= {column["name"] for column in reflected}:
                    raise RuntimeError(f"PostgreSQL schema is missing expected columns in {name}.")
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
    values = dict(time=now(), actor=actor, subject=subject if subject is not None else actor,
                  action=action, category=category)
    if isinstance(db, _PgConn):
        db.execute(schema_models.audit.insert().values(values))
    else:
        db.execute("INSERT INTO audit(time,actor,subject,action,category) VALUES(?,?,?,?,?)", tuple(values.values()))


def put(db, owner, kind, payload, ident=None):
    ident = ident or uid()
    values = dict(id=ident, owner=owner, kind=kind, created=now(), payload=seal(payload, f"{owner}:{kind}:{ident}"))
    if isinstance(db, _PgConn):
        table = schema_models.entries
        stmt = pg_insert(table).values(values)
        result = db.execute(stmt.on_conflict_do_update(
            index_elements=["id"], set_={"payload": stmt.excluded.payload},
            where=(table.c.owner == stmt.excluded.owner) & (table.c.kind == stmt.excluded.kind),
        ).returning(table.c.id))
    else:
        result = db.execute("""INSERT INTO entries VALUES(?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET payload=excluded.payload
                    WHERE entries.owner=excluded.owner AND entries.kind=excluded.kind
                    RETURNING id""", tuple(values.values()))
    if result.fetchone() is None:
        raise RuntimeError("The stored record owner or type does not match.")
    return ident


def unpack(row):
    return {"id": row["id"], "kind": row["kind"], "created": row["created"],
            **reveal(row["payload"], f'{row["owner"]}:{row["kind"]}:{row["id"]}')}


def entries(db, owner, kinds, *, limit=None):
    kinds = tuple(kinds)
    if not kinds:
        return []
    if isinstance(db, _PgConn):
        table = schema_models.entries
        query = select(table).where(table.c.owner == owner, table.c.kind.in_(kinds)).order_by(table.c.created.desc(), table.c.id.desc())
        if limit is not None:
            query = query.limit(limit)
        return [unpack(row) for row in db.execute(query)]
    placeholders = ",".join("?" for _ in kinds)
    limit_sql = f" LIMIT {int(limit)}" if limit is not None else ""
    return [unpack(row) for row in db.execute(
        f"SELECT * FROM entries WHERE owner=? AND kind IN ({placeholders}) ORDER BY created DESC,rowid DESC{limit_sql}",
        (owner, *kinds))]


NEXA_PROVIDER_CHOICE = "nexa_provider_choice"


def nexa_provider_choice(db, owner):
    return next(iter(entries(db, owner, [NEXA_PROVIDER_CHOICE])), {}).get("choice")


def set_nexa_provider_choice(db, owner, choice):
    # A stable per-account key keeps retries and simultaneous tabs from creating duplicate preferences.
    ident = hashlib.sha256(f"{NEXA_PROVIDER_CHOICE}:{owner}".encode()).hexdigest()[:32]
    put(db, owner, NEXA_PROVIDER_CHOICE, {"choice": choice, "changed_at": now()}, ident)


OPERATOR_POLICY = "operator_account_policy"


def operator_policy(db, owner):
    if not local_admin_enabled():
        return {}
    return next(iter(entries(db, owner, [OPERATOR_POLICY])), {})


def account_active(db, owner, *, user_row=None):
    if PRODUCTION and isinstance(db, _PgConn):
        if user_row is not None and "operator_disabled" in user_row.keys():
            return not user_row["operator_disabled"]
        row = db.execute("SELECT operator_disabled FROM users WHERE id=?", (owner,)).fetchone()
        return row is not None and not row["operator_disabled"]
    return not operator_policy(db, owner).get("deactivated", False)


def set_operator_policy(db, owner, **changes):
    if not local_admin_enabled():
        raise RuntimeError("Local policy is not available on this database.")
    old = operator_policy(db, owner)
    data = {"deactivated": old.get("deactivated", False), "nexa_limit": old.get("nexa_limit"), **changes}
    return put(db, owner, OPERATOR_POLICY, data, old.get("id"))
