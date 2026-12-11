# WellNexa database relationships

## Physical relationships

Production uses PostgreSQL managed through Alembic, currently through revision `0004_reminder_delivery` in this checkout. Local SQLite follows the same public data model and enables foreign keys on every connection through `store.connect()`. The private PostgreSQL clinician-review ledger and PostgreSQL trigger implementation are not SQLite tables.

| Parent | Children | Delete behaviour |
|---|---|---|
| `users` | `sessions`, `resets`, `email_verifications`, `password_reset_otps`, `entries`, `reminder_preferences`, `reminder_delivery` | Cascade |
| `sessions` | `refresh.family` | Cascade |
| `entries` | `documents.id` (shared primary key) | Cascade |
| Patient `users` | `appointments.patient`, `grants.patient` | Cascade |
| Clinician `users` | `appointments.doctor` | SET NULL: preserves appointment history |
| Clinician `users` | `grants.doctor` | Cascade: removes consent linkage |
| Clinician `users` | `wellnexa_ops.doctor_reviews.doctor_id` (PostgreSQL only) | SET NULL: preserves the private review ledger |
| `users` | `audit.actor`, `audit.subject` | Trigger anonymizes references. There is no ordinary foreign key; trigger protects event contents and access history. |

The database enforces exact-slot uniqueness on active reservations. The booking service verifies role, consent, time windows, availability and neighboring-slot overlap using the same database transaction. A simulated reservation has no clinician account or clinician FK. Knowledge records, rate limits, and migration metadata are independent by design.

## Relationships inside encrypted records

Profile, nutrition, fitness, wellness, lab results, prescriptions, medicine schedules, dose history and other patient records reuse the owner-scoped encrypted `entries` table. Links inside encrypted payloads (for example, a medicine's source prescription) are not SQL foreign keys. Writing an entry with an existing ID now requires the stored owner and kind to match. Creation of linked records verifies ownership and expected record/document type. Deleting a patient-entered prescription or its uploaded source clears that patient's dependent optional medicine link in the same transaction; medicine schedules, dose history and reminders remain intact. Old missing prescription links are omitted from the workspace view without rewriting old records during a read.

The fix changes no table or migration and needs no production backfill. Moving encrypted relationships to public FK columns would expose linkage metadata and require a separately reviewed data migration.
