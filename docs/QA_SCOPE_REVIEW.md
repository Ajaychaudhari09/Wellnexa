# WellNexa proposal scope and QA

This review compares proposal pages 2–7 with GitHub review commit `33a092b` and this follow-up QA revision. “Implemented” means the branch has an application path and local checks; it does not mean that a production URL, clinician onboarding, clinical validity, or every browser interaction has been verified.

| Proposal module | What the branch supports | Limit or missing evidence |
|---|---|---|
| Personal health profile | Profile, allergies, vitals, BMI, goals, structured conditions and owned records | No clinical validation of indicators or proof of production data permissions |
| Medical report analyzer | PDF/image and prescription OCR, review/correction, confirmed structured values, single-lab explanation and trends | Extractive candidates and template explanations, not a full-report LLM summary. The reviewed range catalog has no entries; the UI may use supplied document ranges or show that no reference is available |
| Prescription and medicine manager | Patient and clinician prescriptions, OCR confirmation, schedules, doses, stock, history and in-app refill cues | External links are navigation, not pharmacy ordering or fulfillment |
| Nutrition planner | Food logging from a finite catalog, calories and macronutrients, rule-based suggestions and saved grocery planning | Optional food-image recognition remains deferred; suggestions are not medical dietary advice |
| Fitness and lifestyle | Manual metrics, goals, progress, modeled daily summaries and device sync API | Health Connect integration code exists; Android installation, permissions, background work and live sync need real-device QA |
| Mental wellness | Private journal, mood and stress history, prompts, relaxation exercises and trends | No clinical evaluation; educational crisis routing is not diagnostic or emergency monitoring |
| Doctor portal | Requests, decisions, category-level grants, expiry/revocation, clinical notes and private PostgreSQL reviewer workflow | Review credentials must be provisioned and hosted onboarding rehearsed; named-doctor grants replace token redemption shown in the older diagrams; the app checks overlap for its default 30-minute visits, not arbitrary visit duration |
| Nexa health assistant | Deterministic reviewed-source retrieval with citations, optional local reranking over public sources and opt-in access to eligible structured records | No default generative LLM, vector database, or retrieval across raw uploaded documents; safety checks are not clinically validated |
| Smart reminders | In-app medicine, refill and appointment cues, manual reminder categories, snooze and dismissal | No background email, push, or SMS delivery; transactional verification/reset email is separate |
| Health dashboard and preventive trends | One place for recent records, medication, appointments, nutrition, activity, mood, descriptive averages and flags | No validated predictive risk model. The QA regression now covers synced zero readings that previously prevented the dashboard from loading |

## Release gates, in priority order

1. The recorded Next.js/PostCSS audit findings are no longer reported after the Next.js 16.5.0 upgrade. Recheck the exact release build and do not treat the audit as proof that the app is vulnerability-free.
2. Test cutover in an isolated restore of the actual hosted schema. Verify PostgreSQL, key continuity and separate document-storage backup/restore before any live change.
3. Rehearse real hosted signup, link/OTP receipt with a new test code, password reset, private file upload/export and clinician consent. Branch tests used local or mocked mail transport, disposable PostgreSQL and mocked storage; the actual Render, Vercel, Resend and Supabase settings were not verified.
4. Use a clean browser and synthetic data to rehearse the December demo. Capture real screenshots from that run and check the final diagrams/dictionary against the deployed revision. Demo shortcuts are local-only in the reviewed code; a local rehearsal does not prove what the public host is currently serving.

Useful code and test anchors: `backend/health.py`, `backend/care.py`, `backend/education.py`, `backend/files.py`, `backend/operator_doctors.py`, `tests/test_documents.py`, `tests/test_logic.py`, `tests/test_ml_nlp_sync.py`, `tests/test_education.py`, `tests/test_transactional_mail.py`, and `tests/postgres_rehearsal.py`. See `CAPSTONE_RELEASE_GATES.md` for the recorded review checks; some older architecture/feature audit documents describe obsolete baselines.

### Confirmed in the follow-up

- Chromium on separate local PostgreSQL: pasted-email registration, eleven patient navigation screens, distinct 08:00 / 22:00 medicine reminders, and authenticated original PDF open/download with downloaded bytes matching the upload. Verification and OTP recovery were also rehearsed with an isolated local SMTP capture service.
- End-to-end API rehearsal on disposable PostgreSQL used real Tesseract OCR and exercised patient/doctor booking, consent and revocation, medicine/dose/refill, health tracking, fitness sync API, Nexa consent, and record deletion.
- The public Vercel app still serves the earlier interface and its status reports demo mode. No live registration, mailbox delivery or migration was executed.
