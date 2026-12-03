# WellNexa PostgreSQL data dictionary

> Candidate SQLAlchemy metadata. This is not an inspection of the deployed Supabase database. Update it against the exact Alembic revision before presenting it as the release schema.

The dictionary covers the application tables, not managed Supabase tables or Alembic’s revision bookkeeping. The app stores some logical records in encrypted `entries.payload`; their field names need not be physical database columns. Where present, Unix timestamps are represented as integer seconds.

## `audit`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `BIGINT` | Yes | PK; Sequence-backed primary key |
| `time` | `BIGINT` | Yes | — |
| `actor` | `TEXT` | No | — |
| `subject` | `TEXT` | No | — |
| `action` | `TEXT` | Yes | — |
| `category` | `TEXT` | Yes | — |

- `audit_subject`: (subject, time)

## `knowledge`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK |
| `title` | `TEXT` | Yes | — |
| `publisher` | `TEXT` | Yes | — |
| `url` | `TEXT` | Yes | — |
| `license` | `TEXT` | Yes | — |
| `summary` | `TEXT` | Yes | — |
| `approver` | `TEXT` | Yes | — |

## `limits`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `key` | `TEXT` | Yes | PK |
| `expires` | `BIGINT` | Yes | — |
| `count` | `INTEGER` | Yes | — |

## `schema_migrations`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `version` | `INTEGER` | Yes | PK |
| `applied_at` | `BIGINT` | Yes | — |
| `description` | `TEXT` | Yes | — |

## `users`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK |
| `email` | `TEXT` | Yes | UNIQUE |
| `name` | `TEXT` | Yes | — |
| `role` | `TEXT` | Yes | — |
| `password` | `TEXT` | Yes | — |
| `registration` | `BYTEA` | No | — |
| `verified` | `INTEGER` | Yes | Default `0` |
| `totp` | `BYTEA` | No | — |
| `pending_totp` | `BYTEA` | No | — |
| `totp_step` | `BIGINT` | Yes | Default `-1` |
| `failures` | `INTEGER` | Yes | Default `0` |
| `locked` | `BIGINT` | Yes | Default `0` |
| `email_verified` | `INTEGER` | Yes | Default `0` |

- CHECK `role IN ('patient','doctor','admin')`

## `appointments`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK |
| `patient` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `doctor` | `TEXT` | No | FK → `users.id` (SET NULL) |
| `slot` | `BIGINT` | Yes | — |
| `status` | `TEXT` | Yes | — |
| `payload` | `BYTEA` | Yes | — |

- `doctor_slot`: UNIQUE (doctor, slot) WHERE `doctor IS NOT NULL AND status IN ('requested','approved')`
- `patient_slot`: UNIQUE (patient, slot) WHERE `status IN ('requested','approved','scheduled')`

## `email_verifications`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `hash` | `TEXT` | Yes | PK |
| `user_id` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `expires` | `BIGINT` | Yes | — |

## `entries`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK |
| `owner` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `kind` | `TEXT` | Yes | — |
| `created` | `BIGINT` | Yes | — |
| `payload` | `BYTEA` | Yes | — |

- `entries_owner_kind`: (owner, kind, created)

## `grants`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK |
| `patient` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `doctor` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `category` | `TEXT` | Yes | — |
| `expires` | `BIGINT` | Yes | — |
| `revoked` | `INTEGER` | Yes | Default `0` |

- `grant_lookup`: (doctor, patient, category, expires)

## `password_reset_otps`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK |
| `user_id` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `email` | `TEXT` | Yes | — |
| `otp_hash` | `TEXT` | Yes | — |
| `expires_at` | `BIGINT` | Yes | — |
| `attempts` | `INTEGER` | Yes | Default `0` |
| `used` | `INTEGER` | Yes | Default `0` |
| `created_at` | `BIGINT` | Yes | — |

- `idx_password_reset_otps_email`: (email, created_at)

## `resets`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `hash` | `TEXT` | Yes | PK |
| `user_id` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `expires` | `BIGINT` | Yes | — |

## `sessions`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK |
| `user_id` | `TEXT` | Yes | FK → `users.id` (CASCADE) |
| `expires` | `BIGINT` | Yes | — |
| `revoked` | `INTEGER` | Yes | Default `0` |

## `documents`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `id` | `TEXT` | Yes | PK; FK → `entries.id` (CASCADE) |
| `body` | `BYTEA` | Yes | — |
| `state` | `TEXT` | Yes | — |
| `lease` | `BIGINT` | Yes | Default `0` |
| `storage_path` | `TEXT` | No | — |

- CHECK `state IN ('queued','running','done')`

## `refresh`

| Column | PostgreSQL type | Required | Key, default or delete rule |
|---|---|---:|---|
| `hash` | `TEXT` | Yes | PK |
| `family` | `TEXT` | Yes | FK → `sessions.id` (CASCADE) |
| `used` | `INTEGER` | Yes | Default `0` |
