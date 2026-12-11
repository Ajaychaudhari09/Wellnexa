# WellNexa integrated release

Deploy the same Git commit to both Vercel and Render. This release combines the tested workspace, barcode/OCR and automatic account email changes. No database migrations, storage moves, credentials, or account rewrites are part of this release.

## What works together

| Workflow | Expected result |
|---|---|
| Signup → verification → sign-in → workspace | One automatic verification request; only the signed-in owner can use the token; an unverified account can still sign in, resend, and recover. |
| Upload → OCR → review → confirm | A report can create lab results, a prescription can create prescriptions, and the timeline changes only after explicit review. |
| Verified clinician → appointment → prescription → medicine → reminder | The reviewed clinician can prescribe; the patient can set a schedule; retrying a dose record must not double-debit stock. |
| Consent → authorized record access → revoke | The clinician sees only the shared category; revocation removes access. |
| Food catalog or package barcode → portion → confirmed log → dashboard | Lookup alone does not log food; saved portions count toward daily totals. Missing catalog data is not fabricated. |
| Fitness, mood and journal → workspace | Log entries persist; repeated sync batches do not duplicate metrics; journals remain private. |
| Health question → Nexa citations | Reviewed sources are cited; personal records require opt-in; off-topic queries do not receive a general-purpose answer. |

The local-only admin verification path is not a public production admin page. Physical Android Health Connect pairing and hosted delivery, storage, and role flows require their own production smoke tests.

## Verification and rollout

- Run all Python and JavaScript tests, Next production build, and then the synthetic end-to-end workflow. The test exercises genuine Tesseract, not a mocked OCR response. The barcode and verification-mail providers can be captured locally using synthetic fixtures.
- Verify the new Vercel build with the same existing account-mail secrets. Before switching on the verification gate, confirm a real WellNexa message arrived in the intended inbox, not just SMTP acceptance.
- Verify a restorable production backup before changing the broad release, or explicitly choose a narrower independently tested rollout. Do not export real records to public storage or apply schema changes.
- Frontend first: use production settings, not Preview environment variables. The frontend asks the backend whether to enforce email verification, so the previous backend remains compatible during cutover. Then deploy the same commit on Render and verify readiness and exact revision.
- Run one disposable synthetic test account through signup/verification, food logging, OCR and dashboard reload. Delete only the test account afterward. Test expected clinician policy with synthetic accounts. Roll back both hosts to their last known-good releases if a critical flow fails.
