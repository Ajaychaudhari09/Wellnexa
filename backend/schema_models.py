"""SQLAlchemy Core metadata for the existing WellNexa PostgreSQL data model.

The baseline migration freezes its own DDL; changing these definitions does not
edit migration history. Do not use this module to auto-create tables at startup.
"""
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Identity, Index, Integer, MetaData, Table, Text, text,
)
from sqlalchemy.dialects.postgresql import BYTEA

metadata = MetaData()  # PostgreSQL migration sessions set public as the default schema.


def text_id(name="id"):
    return Column(name, Text, primary_key=True)


def fk(name, target, *, delete="CASCADE", nullable=False, primary_key=False):
    return Column(name, Text, ForeignKey(f"{target}.id", ondelete=delete),
                  nullable=nullable, primary_key=primary_key)


def required(name, sql_type=Text):
    return Column(name, sql_type, nullable=False)


def counter(name, default="0", sql_type=Integer):
    return Column(name, sql_type, nullable=False, server_default=text(default))


users = Table("users", metadata,
    text_id(), Column("email", Text, nullable=False, unique=True), required("name"),
    required("role"), required("password"), Column("registration", BYTEA),
    counter("verified"), Column("totp", BYTEA), Column("pending_totp", BYTEA),
    counter("totp_step", "-1", BigInteger), counter("failures"),
    counter("locked", "0", BigInteger), counter("email_verified"),
    CheckConstraint("role IN ('patient','doctor','admin')"),
)
sessions = Table("sessions", metadata, text_id(), fk("user_id", "users"),
    required("expires", BigInteger), counter("revoked"))
Index("sessions_user_id", sessions.c.user_id)
refresh = Table("refresh", metadata, text_id("hash"), fk("family", "sessions"),
    counter("used"))
resets = Table("resets", metadata, text_id("hash"), fk("user_id", "users"),
    required("expires", BigInteger))
limits = Table("limits", metadata, text_id("key"), required("expires", BigInteger),
    required("count", Integer))
entries = Table("entries", metadata, text_id(), fk("owner", "users"),
    required("kind"), required("created", BigInteger), required("payload", BYTEA))
Index("entries_owner_kind", entries.c.owner, entries.c.kind, entries.c.created)

documents = Table("documents", metadata, fk("id", "entries", primary_key=True),
    required("body", BYTEA), required("state"), counter("lease", "0", BigInteger),
    Column("storage_path", Text), CheckConstraint("state IN ('queued','running','done')"))

appointments = Table("appointments", metadata, text_id(), fk("patient", "users"),
    fk("doctor", "users", delete="SET NULL", nullable=True), required("slot", BigInteger),
    required("status"), required("payload", BYTEA))
Index("doctor_slot", appointments.c.doctor, appointments.c.slot, unique=True,
      postgresql_where=text("doctor IS NOT NULL AND status IN ('requested','approved')"))
Index("patient_slot", appointments.c.patient, appointments.c.slot, unique=True,
      postgresql_where=text("status IN ('requested','approved','scheduled')"))

grants = Table("grants", metadata, text_id(), fk("patient", "users"), fk("doctor", "users"),
    required("category"), required("expires", BigInteger), counter("revoked"))
Index("grant_lookup", grants.c.doctor, grants.c.patient, grants.c.category, grants.c.expires)
Index("grants_patient", grants.c.patient)

audit = Table("audit", metadata, Column("id", BigInteger, primary_key=True),
    required("time", BigInteger),
    fk("actor", "users", delete="SET NULL", nullable=True),
    fk("subject", "users", delete="SET NULL", nullable=True),
    required("action"), required("category"))
Index("audit_subject", audit.c.subject, audit.c.time)
Index("audit_actor", audit.c.actor)

knowledge = Table("knowledge", metadata, text_id(), required("title"), required("publisher"),
    required("url"), required("license"), required("summary"), required("approver"))
schema_migrations = Table("schema_migrations", metadata,
    Column("version", Integer, primary_key=True, autoincrement=False),
    required("applied_at", BigInteger), required("description"))
email_verifications = Table("email_verifications", metadata,
    text_id("hash"), fk("user_id", "users"), required("expires", BigInteger))
password_reset_otps = Table("password_reset_otps", metadata, text_id(), fk("user_id", "users"),
    required("email"), required("otp_hash"), required("expires_at", BigInteger),
    counter("attempts"), counter("used"), required("created_at", BigInteger))
Index("idx_password_reset_otps_email", password_reset_otps.c.email, password_reset_otps.c.created_at)

# Fixed adoption target for databases created by the former startup bootstrap.
baseline_metadata = MetaData()
for table in metadata.sorted_tables:
    table.to_metadata(baseline_metadata)


users.append_column(Column("operator_disabled", Boolean, nullable=False, server_default=text("false")))

# Private operations metadata; not required by the app's PostgreSQL role at startup.
doctor_reviews = Table(
    "doctor_reviews", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    fk("doctor_id", "users", delete="SET NULL", nullable=True),
    required("reviewer"),
    Column("reviewed_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    required("decision"), Column("issuer", Text), Column("registration_number", Text),
    Column("registry", Text), Column("identity_method", Text), Column("revocation_reason", Text),
    CheckConstraint("decision IN ('approved', 'revoked')"),
    CheckConstraint("registry IN ('nmc', 'gmc')"),
    CheckConstraint("identity_method IN ('institutional_directory', 'clinic_confirmation')"),
    CheckConstraint("revocation_reason IN ('credential_status', 'security', 'withdrawal')"),
    CheckConstraint("""(decision = 'approved' AND issuer IS NOT NULL AND registration_number IS NOT NULL
        AND registry IS NOT NULL AND identity_method IS NOT NULL AND revocation_reason IS NULL)
        OR (decision = 'revoked' AND issuer IS NULL AND registration_number IS NULL
        AND registry IS NULL AND identity_method IS NULL AND revocation_reason IS NOT NULL)"""),
    schema="wellnexa_ops",
)


reminder_preferences = Table(
    "reminder_preferences", metadata,
    fk("user_id", "users", primary_key=True), required("enabled_since", BigInteger),
)
reminder_delivery = Table(
    "reminder_delivery", metadata, text_id("fingerprint"), fk("user_id", "users"),
    required("due_at", BigInteger), required("changed", BigInteger), required("state"),
    required("attempts", Integer), required("channel"),
    CheckConstraint("state IN ('attempting','accepted','unconfirmed','retry')"),
    CheckConstraint("channel IN ('resend','gmail_vercel','mailpit')"),
)
Index("reminder_delivery_changed", reminder_delivery.c.changed)
Index("reminder_delivery_owner_due", reminder_delivery.c.user_id, reminder_delivery.c.due_at)


patient_access_audit = Table(
    "patient_access_audit", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    fk("subject_id", "users", delete="SET NULL", nullable=True),
    required("operator_name"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("statement_timestamp()")),
    required("action"), Column("reason", Text),
    CheckConstraint("action IN ('inspect','deactivate','reactivate','revoke_sessions')"),
    CheckConstraint("reason IN ('support_request','security','policy')"),
    CheckConstraint("(action='inspect') = (reason IS NULL)"),
    schema="wellnexa_ops",
)
