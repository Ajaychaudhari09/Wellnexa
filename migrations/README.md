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

## Hosted cutover gate

A new build refuses to start before its Alembic head is installed, and rejects
a production runtime DSN without `sslmode=verify-full`. A green HTTP health
response from an older instance does not prove this release is ready.

1. Match the actual Vercel project, Render service, Supabase project reference,
   database endpoint, and **private** document bucket in their dashboards.
   Use the exact direct endpoint or the session pooler if the runtime needs
   IPv4; the pooler username for a custom role includes the Supabase project
   reference. Keep migration/operator credentials off Render.
2. In Supabase Database Settings → SSL Configuration, download the provider
   CA. Mount it as a Render secret file, and add
   `sslmode=verify-full&sslrootcert=/etc/secrets/supabase-ca.crt` to the runtime
   DSN. Follow the dashboard's exact hostname; do not use an IP or lower TLS
   verification when troubleshooting. Keep SSL enforcement enabled. See
   [Supabase SSL](https://supabase.com/docs/guides/platform/ssl-enforcement)
   and [Render secret files](https://render.com/docs/configure-environment-variables#secret-files).
3. From a trusted workstation, use a separate, unprivileged runtime login.
   Grant only the operations listed in `migrations/preflight.py`; for
   `users`, grant UPDATE only on the listed account-maintenance columns,
   not role or doctor verification. The runtime needs CONNECT, public schema
   USAGE, and audit ID sequence USAGE; no ownership, CREATE, TRUNCATE, or
   private operator schema access. Revoke direct privileges on these app
   tables from browser-facing Supabase `anon` and `authenticated` roles and
   PUBLIC, and review default privileges for the migration role so future
   tables aren't exposed. Do not blanket-revoke unrelated application grants.
4. Pass the **actual runtime DSN** privately through
   `WELLNEXA_PREFLIGHT_URL` and configure the matching backend Storage
   variables. Run
   `python -m migrations.preflight --expected-project-ref PROJECT_REF`
   against the authorized rehearsal environment first. It inspects only
   database metadata (including the Alembic version) and bucket metadata. It
   rejects mismatched project identity, missing grants, powerful login roles,
   unsafe public grants, missing audit triggers, revision drift, and a public
   bucket. It never migrates, lists Storage objects, reads patient rows or
   prints credentials. Do not run it against live without approval. A passing
   check is **not** proof of backup, retention, encryption key availability,
   data correctness, email, or end-to-end private file flows.
5. Create separate encrypted backups of the database and all referenced
   object data. Retain the current and required old application encryption
   keys in approved secret storage. On a restricted isolated restore,
   establish exactly which database rows and object paths exist, compare
   row counts and object checksums and confirm decryptability. Verify schema
   parity, constraints, triggers, grants, Alembic state, and a complete
   synthetic registration/login/OCR/upload/download/export lifecycle on the
   restored target. Never expose the restore publicly or copy real records to
   the local demo. Allow for objects with no database row or rows with missing
   objects; investigate mismatches, do not delete them automatically. A
   [Supabase DB backup](https://supabase.com/docs/guides/platform/backups)
   does not preserve files stored via its Storage API.
6. Record the app commit, expected revision, targets, backup/restore proof,
   maintenance window, rollback decision and operator. Disable overlapping
   automatic releases for cutover. Block writes while taking the final agreed
   recoverable snapshot; do not restore over live new writes without a
   reviewed recovery and explicit approval. Only then apply the approved
   forward migration procedure and publish the matched backend and frontend.
   In the release environment confirm normal-only mode and synthetic smoke
   flows, and keep a monitored rollback or forward-repair cutoff.

Both backend Storage key formats are accepted: modern `sb_secret_` is sent
only in `apikey`; the legacy `service_role` JWT retains both `apikey` and
Bearer headers. Never configure a browser publishable key as the backend
Storage credential. See [Supabase API key guidance](https://supabase.com/docs/guides/getting-started/api-keys).

A second opt-in staging test proves more than running the app as a PostgreSQL
owner. On a separate empty loopback `wellnexa_pg_test_*` database in a
disposable cluster, run `PYTHONPATH=. python tests/postgres_preflight_rehearsal.py`
with `WELLNEXA_PG_TEST_URL`. It creates a restricted synthetic login, verifies
the grant matrix, and exercises runtime startup, signup, audit, dashboard,
and account deletion. Do not keep that disposable test cluster or role.
