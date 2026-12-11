"""Patient opt-in and stable, non-clinical reminder delivery ledger."""
from alembic import op

revision = "0004_reminder_delivery"
down_revision = "0003_postgres_audit_guard"
branch_labels = None
depends_on = None

PREFERENCES = """CREATE TABLE reminder_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    enabled_since BIGINT NOT NULL
)"""
DELIVERY = """CREATE TABLE reminder_delivery (
    fingerprint TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    due_at BIGINT NOT NULL,
    changed BIGINT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('attempting','accepted','unconfirmed','retry')),
    attempts INTEGER NOT NULL,
    channel TEXT NOT NULL CHECK(channel IN ('resend','gmail_vercel','mailpit'))
)"""
INDEX = "CREATE INDEX reminder_delivery_changed ON reminder_delivery(changed)"


def upgrade():
    conn = op.get_bind()
    for statement in (PREFERENCES, DELIVERY, INDEX, "CREATE INDEX reminder_delivery_owner_due ON reminder_delivery(user_id,due_at)"):
        conn.exec_driver_sql(statement)
    for role in ("anon", "authenticated", "service_role"):
        if conn.exec_driver_sql("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).scalar():
            conn.exec_driver_sql(f"REVOKE ALL ON reminder_preferences, reminder_delivery FROM {role}")
    conn.exec_driver_sql("REVOKE ALL ON reminder_preferences, reminder_delivery FROM PUBLIC")


def downgrade():
    raise RuntimeError("Reminder delivery history must be preserved; use a reviewed forward migration.")
