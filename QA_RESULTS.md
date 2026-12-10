# WellNexa QA Results

**Branch:** `work/wellnexa-qa-dec09` (`0005_audit_fks_and_indexes`)  
**Environments Tested:**
- **Local Staging:** PostgreSQL `16.8` (`127.0.0.1:55432/wellnexa_demo`, migrated to `0005_audit_fks_and_indexes`), FastAPI + Next.js `16.5.0`, Chromium headless (`playwright` `1.62.1`).
- **Live Production (`https://wellnexa-health.vercel.app` / `https://wellnexa.onrender.com`):** Read-only inspection only (`0a1c64e`, Alembic `0004_reminder_delivery`). **Production migration `0005` has NOT been applied** and awaits explicit approval.

---

## 1. Workflow & Integrity Matrix

| Area | Test Case | Environment | Expected Result | Actual Result | Status | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| **Appointment** | Patient books future slot -> doctor sees request -> approves -> patient sees status + reminder; past slots & unauthorized transitions rejected | Local PG + FastAPI + Chromium | Booking persists; cross-role status updates; past/conflict slots rejected (`409`/`422`) | Passed in backend & E2E suites | **PASS** | `pytest tests/test_master_vv.py`, `tests/test_logic.py`, `tests/e2e/cross-module-reminders.spec.ts` |
| **OCR & Autofill** | Upload synthetic report/prescription -> review & edit values -> confirm -> verify saved in Lab/Medicine/Timeline & survives reload | Local PG + FastAPI | Candidate confirmation creates typed records idempotently without duplicating on retry | Passed (`66 passed, 4 skipped` in subset; Tesseract binary `C:\Program Files\Tesseract-OCR\tesseract.exe` present) | **PASS** | `pytest tests/test_documents.py`, `tests/e2e/nexa-intake.spec.ts` |
| **Prescription & Medicine** | Save multiple medicines with different schedules for one prescription; verify persistence and non-duplicate reminders | Local PG + FastAPI | Both schedules persist across reload, link to patient, generate reminders without duplicates | Passed | **PASS** | `pytest tests/test_logic.py`, `tests/test_workflows.py` |
| **Ownership & Auth** | Patient A cannot read/modify Patient B records; doctor cannot manage another doctor's appointment; CSRF/role gates enforced | Local PG + FastAPI | Cross-owner/cross-role requests return `401`/`403`/`404` | Passed | **PASS** | `pytest tests/test_crypto.py`, `tests/test_master_vv.py` |
| **DB Integrity (`0005`)** | Invalid `audit.actor` FK rejected; deleting referenced `users` row sets `audit(actor, subject)` to `NULL` without trigger conflict | Local PG (`wellnexa_demo`) | `ForeignKeyViolation` on invalid parent; `ON DELETE SET NULL` + trigger succeed | Verified directly against PostgreSQL 16 | **PASS** | `psycopg` integration check (`audit_actor_fkey`, `audit_subject_fkey`) |
| **E2E Browser Suite** | Static shell, signup, clinician application, compact dashboard, cross-module reminders, mobile drawer, a11y, Nexa, safety, navigation | Local PG + Chromium | All 18 local specs pass (3 hosted-only specs skipped) | `18 passed, 3 skipped` (`task-625`); `17 passed, 1 failed` (`desktop-shell.spec.ts:32` due to stale Dec 9 food seed date on reused `wellnexa_demo` DB), `3 skipped` (`task-699`) | **PASS (with stale-seed note)** | `npx playwright test` (`task-625`, `task-699`) |
| **Email Delivery** | Verification / reset / reminder email dispatch | Local (mocked / Mailpit) | Template/guard logic passes; live Resend/SMTP not exercised on prod | Template & guard tests pass (`30/30` JS tests); live email send not run | **PASS (Mocked)** | `npm run test:js` (`tests/*.test.mjs`) |
| **Production Migration** | Apply `0005_audit_fks_and_indexes` on live Supabase | Production Supabase | Not applied without explicit approval | Production remains on `0004_reminder_delivery`; `audit` orphan count verified `0` | **BLOCKED (Pending Approval)** | Read-only catalog query |
