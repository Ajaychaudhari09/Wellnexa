"""Add foreign keys from audit(actor, subject) to users(id) and FK indexes."""
from alembic import op

revision = "0005_audit_fks_and_indexes"
down_revision = "0004_reminder_delivery"
branch_labels = None
depends_on = None


def upgrade():
    op.create_foreign_key(
        "audit_actor_fkey",
        "audit",
        "users",
        ["actor"],
        ["id"],
        source_schema="public",
        referent_schema="public",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "audit_subject_fkey",
        "audit",
        "users",
        ["subject"],
        ["id"],
        source_schema="public",
        referent_schema="public",
        ondelete="SET NULL",
    )
    op.create_index("audit_actor", "audit", ["actor"], schema="public")
    op.create_index("sessions_user_id", "sessions", ["user_id"], schema="public")
    op.create_index("grants_patient", "grants", ["patient"], schema="public")


def downgrade():
    op.drop_index("grants_patient", table_name="grants", schema="public")
    op.drop_index("sessions_user_id", table_name="sessions", schema="public")
    op.drop_index("audit_actor", table_name="audit", schema="public")
    op.drop_constraint("audit_subject_fkey", "audit", schema="public", type_="foreignkey")
    op.drop_constraint("audit_actor_fkey", "audit", schema="public", type_="foreignkey")
