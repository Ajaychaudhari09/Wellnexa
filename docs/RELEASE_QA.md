# WellNexa release QA

Run these checks against a **fresh synthetic demo**, not a public patient account or an existing demo database with prior test appointments. Use the separately provisioned loopback database documented in `docs/LOCAL_RUN.md`; the browser runner refuses a non-loopback URL. Do not enter actual health records.

## Run the checks

```
npm ci
npx playwright install chromium
npm run typecheck
npm run test:js
python -m pytest -q
npm run test:e2e
```

Install the locked Python dependencies and English Tesseract data before starting. If the loopback demo is already running against fresh synthetic fixtures, set `WELLNEXA_QA_BASE_URL` to its origin to reuse it. To run the separate, data-changing patient-to-clinician journey, follow `tests/e2e/CAPSTONE.md`. The examples and runner only target loopback.

## Release gates

- **Entry and navigation:** Land on the expected screen, use keyboard and touch, sign out from signup and password sign in again, and check for overflow. Verify account menu text matches its accessible name and dialog focus returns to the trigger. Run axe on the covered screens; automated rules aren't a complete accessibility audit.
- **Patient workflow:** For each data change, verify what the user sees and an exact stored value or status. Reload for persistence. OCR must not affect logs until confirmation; OCR-derived Nexa facts must match the confirmed data and require explicit record access.
- **Appointments:** Use separate browser contexts for Patient and Doctor. Verify pending and declined visits generate no reminder; approval creates a patient reminder and a reviewed prescription appears when the patient opens Medicines without a full browser reload.
- **Privacy and security:** Verify unauthorized roles and other patients cannot access reports, drafts, original bytes, exports or journals. Check scoped consent and revocation, logout, and origin rejection. Production-mode routes must not expose demo or admin. No passing suite proves that the application is invulnerable.
- **Hosted smoke:** Verify the deployed revision, gate, and both classroom roles separately. Never seed test data into the public clinic service. Hosted Gmail delivery, device pairing, physical iOS/Android hardware and production authenticated patient data need separate permission and environments.
