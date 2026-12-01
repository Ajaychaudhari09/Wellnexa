# WellNexa AI — Automated Test & Verification Report

## Summary (Verified Execution)
- **Backend & Security Suite (`env -u PYTHONPATH .venv/bin/python -m pytest -q`):** **48 passed, 0 failed, 0 skipped** across `test_crypto.py`, `test_documents.py`, `test_education.py`, `test_environment.py`, `test_logic.py`, `test_master_vv.py`, `test_ml_nlp_sync.py`, and `test_workflows.py`.
- **Launcher Suite (`node --test tests/launcher.test.mjs`):** **8 passed, 0 failed**.
- **Frontend TypeScript Check (`npm run typecheck`):** **Passed (0 errors)**.

## Coverage Highlights
- **Authentication & RBAC:** Argon2id hashing, HS256 JWT + rotating refresh tokens, reuse detection, TOTP 2FA for doctors/admins, email verification, and cross-user isolation (`403`/`404`).
- **Clinical & Business Logic:** Past/overlapping appointment rejection, transactional booking, medicine stop/resume & dose stock accounting, OCR candidate provenance + idempotent confirmation, and profile optimistic locking (`409`).
- **NLP, ML & RAG:** Medical alias normalization, Hinglish/English food parsing, TF-IDF + Multinomial Logistic Regression intent classification (`held_out_accuracy >= 0.75`), allergy-safe food ranking, OLS trend/Z-score anomaly detection, and hybrid RAG with crisis/emergency/clinical-referral safety boundaries.
- **Android Health Connect Sync:** Device registration, idempotency-key deduplication, daily aggregate upsert (preventing step double-counting), and revoked-device `403` enforcement.

## Local / CI Environment Notes
- `npm run build` and `npx playwright test` require **Node.js 22.12+** (verified in `.github/workflows/verify.yml` and local Windows/Docker environments).
