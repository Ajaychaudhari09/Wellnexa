# Security Audit

**Baseline:** `main` (`tests/test_crypto.py`, `tests/test_master_vv.py`, `tests/test_workflows.py`)

| Control | Implementation | Verification | Status |
| --- | --- | --- | --- |
| SQL Injection Prevention | Parameterized `?` bindings across `store.py`, `auth.py`, `care.py`, `health.py`, `files.py` | `test_vv_boundaries_idor_csrf_and_replay` | PASS |
| XSS & CSP | React JSX auto-escaping (0 `innerHTML` sinks); PDF export `xml.sax.saxutils.escape`; strict CSP + `X-Frame-Options: DENY` | `test_vv_boundaries_idor_csrf_and_replay` | PASS |
| Password & Session Security | Argon2id (`PasswordHasher`), 5-failure lockout, 15-min HS256 JWT (`wn_access`), 7-day single-use rotating `wn_refresh` (`HttpOnly`, `SameSite=Strict`, `Secure` in prod) | `test_auth_lockout_refresh_csrf_and_data_deletion`, `test_vv_boundaries_idor_csrf_and_replay` | PASS |
| CSRF & Origin | `X-WellNexa-Request: 1`, `Sec-Fetch-Site != cross-site`, `Origin`/`Host` validation in `Security` middleware | `test_vv_boundaries_idor_csrf_and_replay` | PASS |
| Encryption at Rest | AES-GCM 12-byte random nonces with context AAD (`owner:kind:id`) & authenticated backup (`backup.py`) | `test_seal_nonce_randomness_tamper_and_context`, `test_backup_and_restore_encryption` | PASS |
| Real SMTP & Prod HTTPS | Guarded by `WELLNEXA_ENV=production` + `WELLNEXA_PUBLIC_URL=https://` | Not exercised in offline sandbox | NOT TESTED |
