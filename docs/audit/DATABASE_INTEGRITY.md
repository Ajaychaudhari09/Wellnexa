# Database Integrity

- SQLite configured with `PRAGMA foreign_keys=ON`, `PRAGMA secure_delete=ON`, `PRAGMA journal_mode=WAL`, and `BEGIN IMMEDIATE` write transactions.
- Constraints: `CHECK(role IN ('patient','doctor','admin'))`, `CHECK(state IN ('queued','running','done'))`, `UNIQUE` `doctor_slot` and `patient_slot` partial indexes, `ON DELETE CASCADE` on user-owned tables, and immutable `audit` triggers (`audit_protect_update`, `audit_protect_delete`, `audit_anonymize`).
- Migrations: `schema_migrations` tracks `v1` (baseline) and `v2` (`email_verified`, `email_verifications`), verified via `test_legacy_v1_to_v2_migration_and_recovery`.
