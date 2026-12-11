"""Fresh PostgreSQL baseline equivalent to WellNexa's PostgreSQL source schema at 670aa36."""

from alembic import op
from sqlalchemy import inspect

revision = "0001_wellnexa_baseline"
down_revision = None
branch_labels = None
depends_on = None

APP_TABLES = ('users', 'sessions', 'refresh', 'resets', 'limits', 'entries', 'documents', 'appointments', 'grants', 'audit', 'knowledge', 'schema_migrations', 'email_verifications', 'password_reset_otps')
FROZEN_DDL = """
CREATE TABLE users (
 id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')), password TEXT NOT NULL,
 registration BYTEA, verified INTEGER NOT NULL DEFAULT 0, totp BYTEA,
 pending_totp BYTEA, totp_step BIGINT NOT NULL DEFAULT -1,
 failures INTEGER NOT NULL DEFAULT 0, locked BIGINT NOT NULL DEFAULT 0,
 email_verified INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE sessions (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires BIGINT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE refresh (
 hash TEXT PRIMARY KEY, family TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
 used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE resets (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires BIGINT NOT NULL
);
CREATE TABLE limits (
 key TEXT PRIMARY KEY, expires BIGINT NOT NULL, count INTEGER NOT NULL
);
CREATE TABLE entries (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, created BIGINT NOT NULL, payload BYTEA NOT NULL
);
CREATE INDEX entries_owner_kind ON entries(owner,kind,created);
CREATE TABLE documents (
 id TEXT PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE, body BYTEA NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','running','done')), lease BIGINT NOT NULL DEFAULT 0,
 storage_path TEXT
);
CREATE TABLE appointments (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT REFERENCES users(id) ON DELETE SET NULL, slot BIGINT NOT NULL,
 status TEXT NOT NULL, payload BYTEA NOT NULL
);
CREATE UNIQUE INDEX doctor_slot ON appointments(doctor,slot)
 WHERE doctor IS NOT NULL AND status IN ('requested','approved');
CREATE UNIQUE INDEX patient_slot ON appointments(patient,slot)
 WHERE status IN ('requested','approved','scheduled');
CREATE TABLE grants (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 category TEXT NOT NULL, expires BIGINT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX grant_lookup ON grants(doctor,patient,category,expires);
CREATE TABLE audit (
 id BIGSERIAL PRIMARY KEY, time BIGINT NOT NULL, actor TEXT, subject TEXT,
 action TEXT NOT NULL, category TEXT NOT NULL
);
CREATE INDEX audit_subject ON audit(subject,time);
CREATE TABLE knowledge (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, publisher TEXT NOT NULL, url TEXT NOT NULL,
 license TEXT NOT NULL, summary TEXT NOT NULL, approver TEXT NOT NULL
);
CREATE TABLE schema_migrations (
 version INTEGER PRIMARY KEY, applied_at BIGINT NOT NULL, description TEXT NOT NULL
);
CREATE TABLE email_verifications (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires BIGINT NOT NULL
);
CREATE TABLE password_reset_otps (
 id TEXT PRIMARY KEY,
 user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 email TEXT NOT NULL,
 otp_hash TEXT NOT NULL,
 expires_at BIGINT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0,
 used INTEGER NOT NULL DEFAULT 0,
 created_at BIGINT NOT NULL
);
CREATE INDEX idx_password_reset_otps_email ON password_reset_otps(email, created_at);
"""


def upgrade():
    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        raise RuntimeError("The baseline requires PostgreSQL.")
    connection.exec_driver_sql("SELECT pg_catalog.pg_advisory_xact_lock(629734465298105601)")
    inspector = inspect(connection)
    existing = sorted(name for name in APP_TABLES if inspector.has_table(name, schema="public"))
    if existing:
        raise RuntimeError("Existing WellNexa objects require schema reconciliation; no baseline applied: "
                           + ", ".join(existing))

    # Keep relation creation and reference resolution in public, regardless of the login's search path.
    connection.exec_driver_sql("SET LOCAL search_path TO public")
    for statement in FROZEN_DDL.split(";"):
        if statement.strip():
            connection.exec_driver_sql(statement.strip())


def downgrade():
    raise RuntimeError("Baseline downgrade is intentionally disabled. Use a reviewed forward migration.")
