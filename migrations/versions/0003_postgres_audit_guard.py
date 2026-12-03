"""Bring the standalone audit retention and immutability rules to PostgreSQL."""
from alembic import op

revision = "0003_postgres_audit_guard"
down_revision = "0002_doctor_reviews"
branch_labels = None
depends_on = None

AUDIT_GUARD = """
CREATE FUNCTION wellnexa_ops.guard_audit_event() RETURNS trigger
LANGUAGE plpgsql
SET search_path TO pg_catalog, pg_temp
AS $wellnexa$
BEGIN
    IF TG_OP='DELETE' THEN
        IF OLD.time >= floor(extract(epoch FROM statement_timestamp()))::bigint - 15552000 THEN
            RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='Audit retention window';
        END IF;
        RETURN OLD;
    END IF;
    IF pg_trigger_depth() < 2 OR NEW.id IS DISTINCT FROM OLD.id
       OR NEW.time IS DISTINCT FROM OLD.time OR NEW.action IS DISTINCT FROM OLD.action
       OR NEW.category IS DISTINCT FROM OLD.category
       OR (NEW.actor IS DISTINCT FROM OLD.actor AND (NEW.actor IS NOT NULL
               OR EXISTS(SELECT 1 FROM public.users WHERE id=OLD.actor)))
       OR (NEW.subject IS DISTINCT FROM OLD.subject AND (NEW.subject IS NOT NULL
               OR EXISTS(SELECT 1 FROM public.users WHERE id=OLD.subject))) THEN
        RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='Audit entries are immutable';
    END IF;
    RETURN NEW;
END;
$wellnexa$
"""

AUDIT_ANONYMIZE = """
CREATE FUNCTION wellnexa_ops.anonymize_deleted_user_events() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path TO pg_catalog, pg_temp
AS $wellnexa$
BEGIN
    UPDATE public.audit SET actor=NULL WHERE actor=OLD.id;
    UPDATE public.audit SET subject=NULL WHERE subject=OLD.id;
    RETURN OLD;
END;
$wellnexa$
"""


def upgrade():
    conn = op.get_bind()
    conn.exec_driver_sql(AUDIT_GUARD)
    conn.exec_driver_sql(AUDIT_ANONYMIZE)
    conn.exec_driver_sql("REVOKE ALL ON FUNCTION wellnexa_ops.guard_audit_event() FROM PUBLIC")
    conn.exec_driver_sql("REVOKE ALL ON FUNCTION wellnexa_ops.anonymize_deleted_user_events() FROM PUBLIC")
    conn.exec_driver_sql("""
        CREATE TRIGGER wellnexa_audit_protect_update BEFORE UPDATE ON public.audit
        FOR EACH ROW EXECUTE FUNCTION wellnexa_ops.guard_audit_event()
    """)
    conn.exec_driver_sql("""
        CREATE TRIGGER wellnexa_audit_protect_delete BEFORE DELETE ON public.audit
        FOR EACH ROW EXECUTE FUNCTION wellnexa_ops.guard_audit_event()
    """)
    conn.exec_driver_sql("""
        CREATE TRIGGER wellnexa_audit_anonymize AFTER DELETE ON public.users
        FOR EACH ROW EXECUTE FUNCTION wellnexa_ops.anonymize_deleted_user_events()
    """)


def downgrade():
    raise RuntimeError("PostgreSQL audit protections must remain enabled. Use a reviewed forward migration.")
