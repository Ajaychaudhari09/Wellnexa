# WellNexa PostgreSQL migration foundation

This candidate records the exact 14 current source tables with SQLAlchemy Core
metadata and a frozen Alembic baseline. FastAPI's PostgreSQL adapter runs through
SQLAlchemy, and startup verifies without applying migrations. This foundation
does not verify production Supabase, seed an account, or copy patient records. Current source
models app and file metadata in PostgreSQL; actual hosted bucket objects are
backed up and restored separately.

## Fresh sandbox only

Set a separate `WELLNEXA_MIGRATION_URL` for an explicitly authorized disposable
PostgreSQL database, using a migration role authorized to create objects in
`public`. A dedicated variable is required; the app's runtime `DATABASE_URL`
is never read here. For remote use a direct connection or session pooler with
TLS certificate verification and the CA supplied by the provider.

From the repository root, with SQLAlchemy 2.0, Alembic and psycopg installed,
run `python -m alembic upgrade head`. Use a new empty sandbox only: the
baseline refuses to create objects over any existing WellNexa table. Offline
execution and destructive baseline downgrades are intentionally disabled.
Alembic owns its own version table. The legacy `schema_migrations` table is
included structurally for compatibility; it does not determine Alembic state.

## Existing databases: never run the baseline blindly

1. Capture PostgreSQL **schema metadata** and application revision, including
   types, keys, checks, indexes/predicates, triggers, privileges, and object
   `storage_path` references. Compare with proof from a separate restored copy.
2. Encrypt and restore a database backup, bucket-object backup, and necessary
   encryption key versions in isolation. Verify row counts/keys and sampled
   synthetic fixtures, file checksums/object links, and decryptability.
3. Write a reviewed forward reconciliation migration for any discrepancy;
   do not stamp an existing database without a proven match and approval.
   Keep privileged migrations separate from the runtime app account.
4. Verify the SQLAlchemy runtime against the approved Alembic head. Test
   pending schema, retry behavior and concurrency on PostgreSQL. The baseline
   reflects original PostgreSQL instead of copying SQLite triggers. A separate
   successor adds PostgreSQL audit immutability, retention and anonymization.
5. Rehearse upgrade and restore on an isolated copy. Backups are not a release
   gate until restore has been demonstrated. Never add a production migration
   to an app startup command or apply it to a live project as part of this
   candidate.

## Runtime and adoption workflow

PostgreSQL runtime uses the SQLAlchemy engine with psycopg, including bound
statements and explicit transactions. It does **not** run Alembic, create
tables, or mark schema versions at startup. The image must package
`alembic.ini` and `migrations/`; the runtime role must read
`public.alembic_version` and the application's public tables, but must not
have permission to alter them. Remote hosted runtime requires
`sslmode=verify-full` with the correct CA available. Migrate with separate
privileged credentials via a direct or session connection.

For an approved restored copy of the known legacy PostgreSQL schema, run
`python -m migrations.reconcile_legacy` first. This default is read-only. The
only allowed changes are adding the known email verification / OTP tables,
`users.email_verified`, `documents.storage_path`, and the associated OTP
index. Unexpected schema differences fail closed. After backup/restore and
review, use `--apply --confirm-database EXACT_RESTORED_DB_NAME` to rehearse those
additive operations on the copy. It never creates or changes an Alembic stamp.
Compare constraints, triggers, grants, migrated counts, and bucket links again.
Only when explicitly approved, a separate `alembic stamp 0001_wellnexa_baseline`
adopts the reconciled shape; then `alembic upgrade head` applies successors.
Never stamp a legacy schema that has not passed review.

The runtime serializes SQL write transactions with a PostgreSQL-scoped advisory
lock to preserve SQLite's previous write exclusion while domain SQL still
contains read-before-write operations. This is intentionally capped capacity
for the application; migrate each invariant to row locks/atomic SQL before
increasing write concurrency. Read-only transactions do not take that lock.

## Repeatable integration rehearsal

Create an **empty, disposable** PostgreSQL database on loopback named
`wellnexa_pg_test_rehearsal`. Set `WELLNEXA_PG_TEST_URL` to that database as a
`postgresql+psycopg://` URL and run
`PYTHONPATH=. python tests/postgres_rehearsal.py`. The script checks that runtime
makes no DDL and exercises legacy reconciliation without a false stamp.
Install Tesseract with English language data to run the full rehearsal.
Its synthetic FastAPI workflows cover profile and dashboard, Tesseract
scan/review/idempotent confirmation and linked deletion, local doctor review
and consent, medicines and reminders, nutrition, fitness API deduplication and
disconnect, mood and private journal, and Nexa citations/scope/record consent.
It leaves only fixtures in the disposable database. It does not exercise a
hosted email inbox, Supabase Storage, or a physical Android device.
