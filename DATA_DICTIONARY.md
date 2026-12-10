# WellNexa Data Dictionary

**Verified Schema Snapshot:** `0005_audit_fks_and_indexes` (PostgreSQL 16)  
**Schemas:** `public` (application tables), `wellnexa_ops` (governance metadata)  

> **Note:** Platform-managed Supabase schemas (`auth`, `storage`, etc.) and migration metadata tables (`public.alembic_version`, `public.schema_migrations`) are excluded from the application entity tables below.

---

## 1. `public.users`
**Purpose:** Core account table for all three roles (`patient`, `doctor`, `admin`), storing Argon2id password hashes, encrypted registration/TOTP secrets, lockout counters, and verification flags.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK` | — | — | 32-char hex UUID user identifier |
| `email` | `text` | NO | — | `UNIQUE` | — | — | Normalized lowercase login email |
| `name` | `text` | NO | — | — | — | — | Display name |
| `role` | `text` | NO | — | `CHECK (role IN ('patient','doctor','admin'))` | — | — | Portal role |
| `password` | `text` | NO | — | — | — | — | Argon2id password hash |
| `registration` | `bytea` | YES | — | — | — | — | AES-GCM encrypted clinician registration number |
| `verified` | `integer` | NO | `0` | — | — | — | `1` when doctor is approved (or non-doctor) |
| `totp` | `bytea` | YES | — | — | — | — | AES-GCM encrypted active TOTP secret |
| `pending_totp` | `bytea` | YES | — | — | — | — | AES-GCM encrypted unconfirmed TOTP secret |
| `totp_step` | `bigint` | NO | `-1` | — | — | — | Last accepted 30s TOTP step (replay guard) |
| `failures` | `integer` | NO | `0` | — | — | — | Consecutive failed sign-in count |
| `locked` | `bigint` | NO | `0` | — | — | — | Unix epoch until account lockout expires |
| `email_verified` | `integer` | NO | `0` | — | — | — | `1` when patient/user email is verified |

---

## 2. `public.sessions`
**Purpose:** Server-side session families for JWT access cookies and refresh token revocation.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK` | — | — | Session family ID (`sid` claim in JWT) |
| `user_id` | `text` | NO | — | `FK`, `IDX (sessions_user_id)` | `public.users.id` | `CASCADE` | Owning user |
| `expires` | `bigint` | NO | — | — | — | — | Unix epoch session expiration |
| `revoked` | `integer` | NO | `0` | — | — | — | `1` if logged out or revoked |

---

## 3. `public.refresh`
**Purpose:** Single-use rotating refresh tokens bound to a `sessions` family; reuse revokes the entire session family.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `hash` | `text` | NO | — | `PK` | — | — | SHA-256 hash of refresh token |
| `family` | `text` | NO | — | `FK` | `public.sessions.id` | `CASCADE` | Parent session family |
| `used` | `integer` | NO | `0` | — | — | — | `1` once rotated |

---

## 4. `public.resets`
**Purpose:** Legacy/link-based single-use password reset tokens.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `hash` | `text` | NO | — | `PK` | — | — | SHA-256 hash of reset token |
| `user_id` | `text` | NO | — | `FK` | `public.users.id` | `CASCADE` | Target user |
| `expires` | `bigint` | NO | — | — | — | — | Unix epoch expiration |

---

## 5. `public.email_verifications`
**Purpose:** Single-use hashed tokens for email address verification (`AUTH-03`).

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `hash` | `text` | NO | — | `PK` | — | — | SHA-256 hash of verification token |
| `user_id` | `text` | NO | — | `FK` | `public.users.id` | `CASCADE` | User verifying email |
| `expires` | `bigint` | NO | — | — | — | — | Unix epoch expiration |

---

## 6. `public.password_reset_otps`
**Purpose:** Short-lived 6-digit OTP records for email password reset with attempt limits.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK` | — | — | OTP record ID |
| `user_id` | `text` | NO | — | `FK` | `public.users.id` | `CASCADE` | Target user |
| `email` | `text` | NO | — | `IDX (idx_password_reset_otps_email)` | — | — | Normalized email |
| `otp_hash` | `text` | NO | — | — | — | — | Hashed 6-digit OTP |
| `expires_at` | `bigint` | NO | — | — | — | — | Unix epoch expiration |
| `attempts` | `integer` | NO | `0` | — | — | — | Failed verification attempts |
| `used` | `integer` | NO | `0` | — | — | — | `1` once consumed |
| `created_at` | `bigint` | NO | — | — | — | — | Unix epoch creation time |

---

## 7. `public.entries`
**Purpose:** Owner-scoped encrypted health & wellness record store (`profile`, `lab`, `vital`, `fitness`, `food`, `mood`, `journal`, `prescription`, `medicine`, `dose`, `dose_event`, `condition`, `note`, `reminder`, `reminder_state`, `document`, `consent_prefs`, `grocery_list`, `chat`).

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK` | — | — | 32-char hex entry ID |
| `owner` | `text` | NO | — | `FK`, `IDX (entries_owner_kind)` | `public.users.id` | `CASCADE` | Owning patient/user |
| `kind` | `text` | NO | — | `IDX (entries_owner_kind)` | — | — | Record category discriminator |
| `created` | `bigint` | NO | — | `IDX (entries_owner_kind)` | — | — | Unix epoch creation timestamp |
| `payload` | `bytea` | NO | — | — | — | — | AES-GCM encrypted JSON payload (AAD: `{owner}:{kind}:{id}`) |

---

## 8. `public.documents`
**Purpose:** 1-to-1 extension of `entries` (`kind='document'`) holding encrypted original uploaded file bytes and OCR worker queue/lease state.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK`, `FK` | `public.entries.id` | `CASCADE` | Document entry ID (1:1) |
| `body` | `bytea` | NO | — | — | — | — | AES-GCM encrypted raw file bytes (or empty marker if external storage) |
| `state` | `text` | NO | — | `CHECK (state IN ('queued','running','done'))` | — | — | OCR worker processing state |
| `lease` | `bigint` | NO | `0` | — | — | — | Unix epoch worker lease deadline |
| `storage_path` | `text` | YES | — | — | — | — | Optional private object storage key |

---

## 9. `public.appointments`
**Purpose:** Patient-booked visits (verified platform doctor or external clinician) with partial unique indexes preventing double-booking.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK` | — | — | Appointment ID |
| `patient` | `text` | NO | — | `FK`, `UQ (patient_slot)` | `public.users.id` | `CASCADE` | Booking patient |
| `doctor` | `text` | YES | — | `FK`, `UQ (doctor_slot)` | `public.users.id` | `SET NULL` | Platform doctor (`NULL` for external visit) |
| `slot` | `bigint` | NO | — | `UQ (doctor_slot, patient_slot)` | — | — | Minute-aligned Unix epoch visit time |
| `status` | `text` | NO | — | — | — | — | `requested`, `approved`, `declined`, `scheduled`, `completed`, `cancelled` |
| `payload` | `bytea` | NO | — | — | — | — | AES-GCM encrypted reason/external clinician details |

---

## 10. `public.grants`
**Purpose:** Time-bound, category-scoped, revocable sharing permissions from a patient to a verified doctor.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK` | — | — | Grant ID |
| `patient` | `text` | NO | — | `FK`, `IDX (grants_patient, grant_lookup)` | `public.users.id` | `CASCADE` | Granting patient |
| `doctor` | `text` | NO | — | `FK`, `IDX (grant_lookup)` | `public.users.id` | `CASCADE` | Recipient verified doctor |
| `category` | `text` | NO | — | `IDX (grant_lookup)` | — | — | Shared category (`profile`, `labs`, `medicines`, `vitals`, `fitness`, `nutrition`) |
| `expires` | `bigint` | NO | — | `IDX (grant_lookup)` | — | — | Unix epoch expiry |
| `revoked` | `integer` | NO | `0` | — | — | — | `1` when revoked |

---

## 11. `public.audit`
**Purpose:** Metadata-only immutable audit trail (180-day delete protection; anonymized to `NULL` via `ON DELETE SET NULL` + trigger when user deletes account).

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `bigint` | NO | `nextval('audit_id_seq')` | `PK` | — | — | Monotonic event ID |
| `time` | `bigint` | NO | — | `IDX (audit_subject)` | — | — | Unix epoch event timestamp |
| `actor` | `text` | YES | — | `FK`, `IDX (audit_actor)` | `public.users.id` | `SET NULL` | Acting user (`NULL` if anonymized/unknown) |
| `subject` | `text` | YES | — | `FK`, `IDX (audit_subject)` | `public.users.id` | `SET NULL` | Subject user (`NULL` if anonymized) |
| `action` | `text` | NO | — | — | — | — | Action verb (no PHI) |
| `category` | `text` | NO | — | — | — | — | Resource category |

---

## 12. `public.knowledge`
**Purpose:** Intentionally standalone curated public health education sources used by Nexa.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `text` | NO | — | `PK` | — | — | Source ID |
| `title` | `text` | NO | — | — | — | — | Topic title |
| `publisher` | `text` | NO | — | — | — | — | Publishing authority (e.g., WHO, CDC) |
| `url` | `text` | NO | — | — | — | — | HTTPS citation URL |
| `license` | `text` | NO | — | — | — | — | License/attribution note |
| `summary` | `text` | NO | — | — | — | — | Reviewed educational summary |
| `approver` | `text` | NO | — | — | — | — | Approver display label |

---

## 13. `public.limits`
**Purpose:** Intentionally standalone sliding-window rate limiter and bootstrap seed marker table.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `key` | `text` | NO | — | `PK` | — | — | Hashed rate-limit bucket key or seed marker |
| `expires` | `bigint` | NO | — | — | — | — | Unix epoch window expiry (`0` = permanent) |
| `count` | `integer` | NO | — | — | — | — | Request counter |

---

## 14. `public.reminder_preferences`
**Purpose:** 1-to-1 patient opt-in state for outbound reminder email delivery.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `user_id` | `text` | NO | — | `PK`, `FK` | `public.users.id` | `CASCADE` | Opted-in patient (1:1) |
| `enabled_since` | `bigint` | NO | — | — | — | — | Unix epoch when email reminders enabled |

---

## 15. `public.reminder_delivery`
**Purpose:** Idempotent delivery ledger for outbound reminder emails, preventing duplicate sends across restarts.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fingerprint` | `text` | NO | — | `PK` | — | — | Deterministic reminder occurrence hash |
| `user_id` | `text` | NO | — | `FK`, `IDX (reminder_delivery_owner_due)` | `public.users.id` | `CASCADE` | Recipient user |
| `due_at` | `bigint` | NO | — | `IDX (reminder_delivery_owner_due)` | — | — | Unix epoch reminder due time |
| `changed` | `bigint` | NO | — | `IDX (reminder_delivery_changed)` | — | — | Unix epoch last state change |
| `state` | `text` | NO | — | `CHECK (state IN ('attempting','accepted','unconfirmed','retry'))` | — | — | Delivery state |
| `attempts` | `integer` | NO | — | — | — | — | Dispatch attempt count |
| `channel` | `text` | NO | — | `CHECK (channel IN ('resend','gmail_vercel','mailpit'))` | — | — | Email provider channel |

---

## 16. `wellnexa_ops.doctor_reviews`
**Purpose:** Governance audit log (in `wellnexa_ops` schema) recording clinician credential approval or revocation decisions.

| Column | PostgreSQL Type | Nullable | Default | Key / Constraint | References | Delete Rule | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | `bigint` | NO | `Identity` | `PK` | — | — | Review decision ID |
| `doctor_id` | `text` | YES | — | `FK` | `public.users.id` | `SET NULL` | Reviewed clinician |
| `reviewer` | `text` | NO | — | — | — | — | Operator/reviewer identifier |
| `reviewed_at` | `timestamptz` | NO | `now()` | — | — | — | Review timestamp |
| `decision` | `text` | NO | — | `CHECK ('approved' \| 'revoked')` | — | — | Review outcome |
| `issuer` | `text` | YES | — | `CHECK (with decision)` | — | — | Licensing council name |
| `registration_number` | `text` | YES | — | `CHECK (with decision)` | — | — | Verified council number |
| `registry` | `text` | YES | — | `CHECK ('nmc' \| 'gmc')` | — | — | Registry code |
| `identity_method` | `text` | YES | — | `CHECK ('institutional_directory' \| 'clinic_confirmation')` | — | — | Verification method |
| `revocation_reason` | `text` | YES | — | `CHECK ('credential_status' \| 'security' \| 'withdrawal')` | — | — | Reason when revoked |
