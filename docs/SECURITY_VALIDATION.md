# G2-SECURITY Security & Governance Validation Report

**Agent:** Gemini 2
**Branch:** `agent/gemini-2`
**Baseline:** `7bbd2e5`
**Verification command:** `env -u PYTHONPATH .venv/bin/python -m pytest tests/test_crypto.py tests/test_workflows.py tests/test_environment.py -v`
**Observed result:** **18 passed, 0 failed, 0 skipped** (7 in `tests/test_crypto.py`, 10 in `tests/test_workflows.py`, 1 in `tests/test_environment.py`).

## 1. Implemented Fixes & Migrations

1. **SQLite Schema Versioning & Email Verification (`AUTH-03`, `H29`):**
   - Added `schema_migrations(version, applied_at, description)` in `backend/store.py` recording baseline `v1` and additive `v2` (`users.email_verified`, `email_verifications` table).
   - Added `POST /api/auth/verify-email/request` (authenticated, 3/hour rate limit, single-use 30-min token hashed with SHA-256) and `POST /api/auth/verify-email/confirm` (`400` on invalid/expired/reused token) in `backend/auth.py`, plus `email_verified` in `public(user)`.
2. **Persistent Consent Preferences (`GOV-02`):**
   - Added `GET /api/health/consent` and `PUT /api/health/consent` in `backend/main.py` storing encrypted `consent_prefs` (`allow_ai_analysis`, `allow_doctor_sharing`, `data_retention_days` bounded `30..3650`) and auditing changes.
3. **Cryptography & V&V Verification (`tests/test_crypto.py`):**
   - Verified AES-GCM 12-byte random nonces, `InvalidTag` on ciphertext tampering or wrong owner/context, `old_keys` rotation compatibility and malformed config rejection, authenticated backup/restore, `extra="forbid"`, `413` oversize rejection, CSP/X-Frame-Options headers, IDOR `404`, role `403`, CSRF `403`, duplicate `409`, and refresh-token reuse revocation `401`.

## 2. All 14 Assigned Feature IDs

| ID | Feature | Status | Evidence / Notes |
| --- | --- | --- | --- |
| AUTH-01 | Patient registration | passed | `tests/test_workflows.py`, `tests/test_crypto.py` |
| AUTH-02 | JWT login, logout and session refresh | passed | `tests/test_workflows.py`, `tests/test_crypto.py` |
| AUTH-03 | Email account verification | passed | `POST /api/auth/verify-email/request` & `/confirm` tested in `tests/test_crypto.py` (dev console link; real SMTP delivery not exercised) |
| AUTH-04 | Patient/doctor/admin role enforcement | passed | `tests/test_workflows.py`, `tests/test_crypto.py` |
| AUTH-05 | Clinician verification and clinical MFA | passed | `tests/test_workflows.py` |
| AUTH-06 | Password recovery and reset | passed | `tests/test_workflows.py` |
| AUTH-07 | Account security controls | passed | Argon2id, lockout, rate limits, CSRF, CSP tested |
| GOV-01 | Patient control of sharing and AI use | passed | `tests/test_workflows.py` |
| GOV-02 | Persistent consent preferences and retention choice | passed | `GET/PUT /api/health/consent` tested in `tests/test_crypto.py` |
| GOV-03 | Admin account/role management | passed | `tests/test_workflows.py` |
| GOV-04 | Sensitive-action audit and patient access history | passed | Immutable `audit` triggers tested in `tests/test_workflows.py` |
| GOV-05 | Encrypted record/document storage | passed | AES-GCM record/file encryption tested in `tests/test_crypto.py` |
| GOV-06 | JSON/PDF account export | passed | `tests/test_workflows.py`, `tests/test_crypto.py` |
| GOV-07 | Account deletion and audit anonymization | passed | `tests/test_workflows.py` |

## 3. Operational & Security Prerequisites (Not Compliance Certification)

- **Plaintext metadata:** `users` (`id`, `email`, `name`, `role`, `verified`, `email_verified`), `appointments` (`id`, `patient`, `doctor`, `slot`, `status`), `grants` (`id`, `patient`, `doctor`, `category`, `expires`, `revoked`), `entries` (`id`, `owner`, `kind`, `created`), and `audit` (`id`, `time`, `actor`, `subject`, `action`, `category`) store relational metadata in plaintext SQLite while payloads/documents/registrations/TOTP secrets are AES-GCM encrypted.
- **Key separation & ACLs:** Keep `WELLNEXA_JWT_KEY` and `WELLNEXA_DATA_KEY` distinct and outside source control; restrict `.state/` directory permissions (`0700` on POSIX; equivalent NTFS ACLs on Windows).
- **HTTPS & recovery:** Production (`WELLNEXA_ENV=production`) requires `WELLNEXA_PUBLIC_URL=https://...` and `WELLNEXA_SMTP_HOST`; test encrypted backup/restore (`backend/backup.py`) before schema migrations.
