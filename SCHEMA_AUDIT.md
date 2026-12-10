# WellNexa PostgreSQL Schema Audit

**Repository Baseline:** `work/wellnexa-qa-dec09` (`0005_audit_fks_and_indexes`)  
**Production Supabase Baseline (Read-Only Verified):** `0004_reminder_delivery` (Alembic head before `0005`)  
**Live App:** `https://wellnexa-health.vercel.app/workspace#overview` -> `https://wellnexa.onrender.com` (`0a1c64e`)  

---

## 1. Executive Summary

A read-only catalog inspection of the production Supabase PostgreSQL database (`public` and `wellnexa_ops` schemas) found **zero schema drift** between `backend/schema_models.py`, `migrations/versions/0001`–`0004`, and the deployed database.

In the **Supabase Schema Visualizer** (`public` schema), **three application tables** (`public.audit`, `public.knowledge`, `public.limits`) plus **two migration metadata tables** (`public.alembic_version`, `public.schema_migrations`) appeared with zero relationship lines, and **`wellnexa_ops.doctor_reviews`** was in a separate schema (`wellnexa_ops`) with a cross-schema FK to `public.users(id)`.

---

## 2. Disconnected Tables: Before vs. After (`0005_audit_fks_and_indexes`)

| Table | Schema | Incoming / Outgoing FKs (Before) | Classification | Resolution (`0005`) | Incoming / Outgoing FKs (After) |
| --- | --- | --- | --- | --- | --- |
| `audit` | `public` | `0` in / `0` out | **Missing foreign keys** (`actor`, `subject` store `users.id`) | Added `audit_actor_fkey` and `audit_subject_fkey` (`ON DELETE SET NULL`) + `audit_actor` index; preserves 180-day anonymized audit trail | `0` in / **`2` out** (`users.id`) |
| `knowledge` | `public` | `0` in / `0` out | **Intentionally independent** | Curated public health education catalog (`approver` is a display label, not `users.id`). Kept standalone. | `0` in / `0` out |
| `limits` | `public` | `0` in / `0` out | **Intentionally independent** | Ephemeral rate-limit & seed-marker key-value store (`key` is hashed IP/channel or `'seed:knowledge'`). Kept standalone. | `0` in / `0` out |
| `doctor_reviews` | `wellnexa_ops` | `0` in / `1` out (`public.users.id`) | **Separate schema** | Cross-schema FK already exists (`ON DELETE SET NULL`). Hidden when Visualizer filters to `public` only. | `0` in / `1` out |
| `alembic_version` | `public` | `0` in / `0` out | **Migration metadata** | Alembic-managed version table; excluded from presentation ERD. | `0` in / `0` out |
| `schema_migrations` | `public` | `0` in / `0` out | **Legacy SQLite migration metadata** | Unused in PostgreSQL (kept in baseline DDL for SQLite compatibility); excluded from presentation ERD. | `0` in / `0` out |

---

## 3. Suspected Issue Analysis

| `table.column` | Current Behavior | Evidence from Code / Data | Intended Relationship & Cardinality | Proposed Fix | Affected Workflow |
| --- | --- | --- | --- | --- | --- |
| `audit.actor` | Nullable `TEXT`, anonymized by `AFTER DELETE` trigger `wellnexa_audit_anonymize`; no FK | `store.py` writes `users.id` or `NULL`; production orphan count = `0` | Many-to-one optional (`audit.actor -> users.id`, `0..* : 0..1`) | Add `FOREIGN KEY (actor) REFERENCES public.users(id) ON DELETE SET NULL` + index `audit_actor` | Account deletion, Admin audit log |
| `audit.subject` | Nullable `TEXT`, anonymized by `AFTER DELETE` trigger; no FK | `store.py` writes `users.id`; production orphan count = `0` | Many-to-one optional (`audit.subject -> users.id`, `0..* : 0..1`) | Add `FOREIGN KEY (subject) REFERENCES public.users(id) ON DELETE SET NULL` | Patient access history, Account deletion |
| `sessions.user_id` | FK exists (`ON DELETE CASCADE`), no index | `auth.py` queries/revokes sessions by `user_id` | Many-to-one (`sessions.user_id -> users.id`) | Add index `sessions_user_id` | Login, logout, password reset, role change |
| `grants.patient` | FK exists (`ON DELETE CASCADE`), `grant_lookup` starts with `doctor` | `care.py` `GET /api/grants` filters `WHERE patient=?` | Many-to-one (`grants.patient -> users.id`) | Add index `grants_patient` | Patient sharing & revocation |
| `entries.payload` (prescription/medicine) | Encrypted JSON (`kind='prescription'` has `medicines[]`; `kind='medicine'` has optional `prescription` ID) | `health.py`, `care.py` support multiple medicines with distinct schedules per prescription | Logical 1-to-many inside encrypted `entries` | **No extra table needed**; keep encrypted `entries` design | OCR prescription -> Medicines |
| `knowledge.approver` | `TEXT` display name (`"WellNexa starter summaries"` or admin name) | `seed.py`, `care.py` | Display string, not an account FK | **No FK** (intentional) | Admin knowledge curation |

---

## 4. Production Deployment Status & Rollback Plan

- **Local/Staging Verification:** Migration `0005_audit_fks_and_indexes` was tested on disposable PostgreSQL 16 (`wellnexa_demo`): `alembic upgrade head` succeeded, invalid `audit.actor` FK was rejected (`ForeignKeyViolation`), and deleting a referenced `users` row cleanly anonymized `audit(actor, subject)` to `NULL` without conflicting with `wellnexa_audit_protect_update`.
- **Production Status:** **NOT YET APPLIED to production Supabase.** Production remains at `0004_reminder_delivery` until explicitly approved.
- **Production Rollback Plan:** `0005_audit_fks_and_indexes.py` has a non-destructive `downgrade()` that drops the 3 new indexes and 2 FK constraints without touching any row data.
