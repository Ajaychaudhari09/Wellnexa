# WellNexa requirements and implementation audit

Audit date: 2026-11-30 (Asia/Kolkata). Source baseline: `b36dfea`. Application code was not changed during this audit.

## Scope and counting rules

Sources: [updated proposal](../WellNexa_AI_Project_Proposal_Updated.pdf), all 10 pages; [enlarged diagram deck](../WellNexa_AI_Diagrams_Enlarged.pptx), all 20 slide texts and all five embedded diagram images; current standalone source, dependency files and existing tests. Relevant PDF requirement pages were also rendered and visually checked. Slide numbers below are physical slide positions.

The proposal names **10 major modules**, **11 broad functional requirements**, **8 non-functional categories**, **11 Semester-I deliverables**, **10 future-scope items**, and **1 optional food-recognition capability**. The deck names 12 modules because it separates timeline, review and privacy differently. These are overlapping views, not 22 independent modules.

For an actionable audit, those statements and the diagrams are decomposed into **100 functional/lifecycle acceptance items across 13 review areas**. These IDs are this audit's decomposition, not requirement numbers printed in the proposal. Supporting account/privacy lifecycle items are labeled as such. Dashboard integration is counted separately from underlying module data entry because it has a separate acceptance surface. The same requirement repeated across documents is counted once.

- **I — Implemented path:** source contains the relevant behavior and interface. This is NOT universal end-to-end verification, production readiness, or task DONE.
- **P — Partial:** some behavior exists but a material part, integration, or validation remains.
- **M — Missing:** no matching implementation found in this current root.
- Hidden/supporting requirements and quality gates are separate checklists. They overlap the functional items and must NOT be added to them as unique features.
- Future/optional work is excluded from the current completion denominator.
- Clinical thresholds, risk models, legal compliance and real deployment are not validated by this software audit.

## Count and practical conclusion

**100 functional acceptance items: 70 I, 20 P, 10 M.** Therefore **30 functional items need implementation completion**, while the other 70 still require the relevant acceptance/regression evidence. This is **70% implementation-path presence**, not “70% of development effort finished.” No reliable effort/time percentage follows from these counts.

| Review area | Items | I | P | M |
| --- | --- | --- | --- | --- |
| Identity and access | 7 | 6 | 0 | 1 |
| Profile and longitudinal records | 10 | 7 | 2 | 1 |
| Documents, OCR and report review | 18 | 7 | 7 | 4 |
| Medicines and prescriptions | 7 | 4 | 3 | 0 |
| Nutrition | 5 | 3 | 2 | 0 |
| Fitness and lifestyle | 6 | 6 | 0 | 0 |
| Mental wellness | 6 | 6 | 0 | 0 |
| Doctor portal and sharing | 9 | 7 | 1 | 1 |
| Assistant and education | 7 | 3 | 3 | 1 |
| Reminders and notifications | 9 | 8 | 0 | 1 |
| Dashboard integration | 6 | 6 | 0 | 0 |
| Preventive analytics | 3 | 1 | 1 | 1 |
| Privacy, administration and data lifecycle | 7 | 6 | 1 | 0 |

Additional checklists:
- **32 supporting requirements:** 2 I, 18 P, 12 M; 30 need follow-up.
- **8 non-functional categories:** none fully signed off.
- **11 academic deliverables:** 1 I, 9 P, 1 M.
- **11 optional/future items:** explicitly deferred, not blockers to the present web PoC.

The existing app is a substantial standalone prototype. It is not a complete implementation of every proposal/diagram promise. The most urgent work is reproducible Windows setup, durable OCR confirmation, consistent health values, then consent/AI/notification scope completion and browser verification.

## Verification actually performed

| Check | Observed result | Interpretation |
| --- | --- | --- |
| Default Python pytest | Collection failed: missing `fitz`; default Python 3.10 | Wrong/incomplete default environment; not an application test pass |
| Isolated Python 3.11.16 + requirements.lock | 6 failed, 3 passed, 1 skipped | Several health endpoints returned 500 |
| Direct ZoneInfo check | `ZoneInfoNotFoundError: Asia/Kolkata`; no tzdata package | Reproducible Windows setup gap |
| Same isolated environment + tzdata 2026.6 | **9 passed, 1 skipped** in 11.43 s | Existing backend suite passes with this additional prerequisite |
| Scan test | Skipped because Tesseract is unavailable | Digital-PDF extraction does not establish scanned-image OCR accuracy |
| `npm ci --ignore-scripts --no-audit --no-fund` | Passed after registry retry warnings | Dependency install, no package/lock edits |
| `npm run typecheck` | Passed | Static frontend types only |
| `npm run build` | Passed; Vite production build | Compilation, not browser workflow verification |
| Synthetic API probe: repeated identical PDF upload | Two distinct document IDs | No deduplication |
| Synthetic API probe: repeated same lab confirmation | Two distinct lab IDs; document still `needs_review` | No durable candidate-level confirmation/idempotency |
| Synthetic API probe: profile 60 kg then fitness log 80 kg at 165 cm | Fitness stores 80 kg; BMI remains 22.0 | Profile and logged weight have separate authorities |
| Browser inspection | Native browser pipe unavailable | No claim of current visual, keyboard or mobile browser pass |
| Docker, real SMTP, live Ollama, deployed HTTPS | Not exercised | Keep these acceptance gates open |

All API probes used temporary synthetic state. The temporary demo server was stopped. Python dependencies and document extraction images are outside the repository; npm dependencies/build output are ignored local artifacts. No fixes or application tests were added. This is a direct requirements/source assessment, not a CodeRabbit-generated review; no CodeRabbit review was executed.

### Existing test inventory

Ten test functions live in `tests/test_workflows.py`:
1. Line 70: patient/doctor/admin roles, appointments, prescriptions and consent.
2. Line 121: report upload/review/deletion, encryption and exports.
3. Line 151: medicines, nutrition, fitness, wellness and assistant.
4. Line 192: auth lockout/refresh/CSRF and account deletion.
5. Line 216: password reset, knowledge administration and audit immutability.
6. Line 244: document boundaries and synthetic scans (skipped once Tesseract is required).
7. Line 278: external care, reminders and read controls.
8. Line 300: 24 concurrent read/write requests.
9. Line 317: mocked local-model source ranking.
10. Line 353: synthetic encrypted backup/restore.

These tests bundle many assertions but are not exhaustive. Passing a broad test does not establish all hidden requirements, actual SMTP delivery, actual model execution, clinical accuracy or a browser UI pass.

## Source conflicts and decisions required

1. **Architecture drift:** PPT s6/s11 describe Next.js 14/React 18, PostgreSQL/SQLAlchemy/Alembic, OpenAI/pgvector and Poppler. Current code is React 19/TypeScript/Vite, FastAPI, SQLite encrypted JSON payloads, PyMuPDF/Tesseract, lexical retrieval plus optional Ollama ranking. The PDF p6 calls its technologies suggested alternatives. Keep the standalone architecture by default and document deviations; do not restore the removed project or migrate databases merely to resemble a slide.
2. **Swapped use-case images:** physical s12 is titled AI/Clinical/Governance but embeds the patient/OCR image (UC-101–113). Physical s13 is titled Patient/OCR but embeds the clinical/AI image (UC-201–210). Requirements below follow the actual image contents.
3. **Consent contract:** the deck depicts a 24-hour access pass and redemption; current grants bind directly to a named doctor for 1–90 days (UI default 14). Decide whether a literal pass is mandatory; do not silently count the current flow as the same.
4. **Ingestion contract:** deck s15 promises WEBP, checksum/deduplication, 300-DPI Poppler conversion, disk paths, 201/WebSocket response. Current API uses PDF/JPEG/PNG, database blobs, bounded PyMuPDF conversion, 202 plus polling. Separate equivalent design choices from genuinely missing behavior; 202/polling can be valid if accepted and documented.
5. **Confirmation contract:** deck s16 promises report types, detected versus confirmed values, a correction marker, durable CONFIRMED state and metric/timeline/audit completion. Current code saves independent lab records and leaves document status unchanged. This is a functional gap, not just a naming difference.
6. **Clinical reference rules:** the deck shows NORMAL/LOW/HIGH/CRITICAL. Current code has within/above/below/no-range and an empty reviewed catalog. Do not invent critical cutoffs. Qualified review and applicability are prerequisites.
7. **AI contract:** PDF explicitly asks for an LLM/RAG assistant over approved sources and authorized documents. Optional ranking of public snippets does not fulfill generation or raw-document retrieval. Decide the minimal accepted local model/document-retrieval scope and privacy boundary.
8. **Semester-I scope:** PDF p9 emphasizes requirements, design, prototype and feasibility. Full production clinical deployment and future integrations must not be mislabeled as mandatory Semester-I feature work.
9. **Team identity:** PDF p10 lists `NP` for MCA26A10, while PPT s1 names Ajay Chaudhari and separately identifies the mentor. Confirm the intended addendum wording before editing source documents.
10. **Preserve originals:** this audit does not edit either supplied artifact. Agents should first document corrections in `docs/SCOPE_DECISIONS.md`; source-artifact revision is a separate assignment.

## Functional inventory

Each row includes code evidence and the work package responsible for completion or verification. Line numbers refer to baseline b36dfea. “I” rows remain verification obligations, not instructions to rewrite working features.

### Identity and access

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| AUTH-01 | Patient registration | I | PDF p6; PPT s9 | backend/auth.py:145; frontend/src/account.tsx:23 | Registration returns a session; backend workflow tested. | BE-02 |
| AUTH-02 | JWT login, logout and session refresh | I | PDF p6; PPT s12 UC-102 | backend/auth.py:83,160,182,201; frontend/src/ui.tsx:7 | Cookies, rotation and reuse rejection exist; automated auth checks passed. | BE-02 |
| AUTH-03 | Email account verification | M | PPT s12 UC-101 + SMTP actor | backend/auth.py:145; backend/store.py:43 | No email verification token, send/verify route or UI. Doctor verification is a different operation. | BE-02 / UI-02 |
| AUTH-04 | Patient/doctor/admin role enforcement | I | PDF p6-8; PPT s10,13 UC-210 | backend/auth.py:107; backend/care.py:11 | Role gates and separate portals; cross-role tests passed. | BE-02 |
| AUTH-05 | Clinician verification and clinical MFA | I | PPT s10,13 governance | backend/care.py:233; backend/auth.py:219; frontend/src/account.tsx:64 | Manual admin approval plus TOTP gate; not an external registry integration. | BE-02 |
| AUTH-06 | Password recovery and reset | I | Supporting account lifecycle; PPT s9 account | backend/auth.py:241; frontend/src/account.tsx:20 | Single-use reset and revocation tested; real SMTP delivery remains unverified. | BE-02 |
| AUTH-07 | Account security controls | I | PDF p7 security | backend/auth.py:20,49,131,174 | Argon2, lockout, rate limits and TOTP replay checks present; not a full security assessment. | BE-02 |

### Profile and longitudinal records

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| PRO-01 | Date of birth and age | I | PDF p3 | backend/schemas.py:48; backend/health.py:66,205; frontend/src/account.tsx:110 | Validated birth date and computed age. | BE-04 / UI-03 |
| PRO-02 | Height | I | PDF p3 | backend/schemas.py:51; frontend/src/account.tsx:116 | Profile height field and bounds. | BE-04 / UI-03 |
| PRO-03 | Shared current weight across modules | P | PDF p1-3 one profile | backend/health.py:73,217; frontend/src/account.tsx:99 | Profile weight and fitness weight diverge; synthetic 60-to-80 kg log left BMI at 22.0. | BE-04 / UI-03 |
| PRO-04 | BMI and profile-dependent estimates | P | PDF p3; PPT s7 | backend/health.py:73; frontend/src/wellness.tsx:203 | Adult calculation exists, but relies on separately maintained profile weight. | BE-04 |
| PRO-05 | Blood-pressure readings | I | PDF p3 | backend/schemas.py:12; backend/health.py:217; frontend/src/patient.tsx:330 | Systolic/diastolic records exist; paired-reading semantics need verification. | BE-04 / UI-03 |
| PRO-06 | Blood glucose and pulse readings | I | PDF p3; PPT s7 | backend/health.py:217; frontend/src/patient.tsx:332 | Numeric measurements with date/time validation. | BE-04 / UI-03 |
| PRO-07 | Allergy list | I | PDF p3 | backend/schemas.py:55; frontend/src/account.tsx:118 | List persists and is shown; matching is deliberately limited. | BE-04 |
| PRO-08 | Lifestyle and health goals | I | PDF p3 | backend/schemas.py:53; frontend/src/account.tsx:119 | Free-text lifestyle/goals and numeric activity goals exist. | BE-04 |
| PRO-09 | Medical conditions and structured medical history | M | PPT s7,14 MedicalCondition | backend/schemas.py:48; backend/store.py:42 | No structured condition record/status/history workflow. | BE-04 / UI-03 |
| PRO-10 | Chronological health timeline and filters | I | PDF p2,9; PPT s12 UC-113 | frontend/src/patient.tsx:297,321 | Derived timeline combines records, documents and appointments; dedicated timeline entity is absent. | UI-03 |

### Documents, OCR and report review

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| DOC-01 | PDF/JPEG/PNG upload | I | PDF p2,6; PPT s15 | backend/files.py:41; frontend/src/patient.tsx:227 | Upload/storage path implemented; PDF acceptance tested; scan accuracy is separate. | BE-03 |
| DOC-02 | WEBP upload support | M | PPT s15 supported formats | backend/files.py:50; frontend/src/patient.tsx:241 | Only PDF/JPEG/PNG are accepted. | BE-03 / UI-01 |
| DOC-03 | File size, signature, page and decoder validation | I | PPT s15 | backend/files.py:45; backend/ocr_worker.py:60,109; backend/main.py:59 | Bounded upload and decoder checks; existing boundary checks inspected and partly executed. | BE-03 |
| DOC-04 | SHA-256 deduplication policy | M | PPT s15 duplicate branch | backend/files.py:63 | Identical uploads produced different IDs; no stored file digest/deduplication. | BE-03 |
| DOC-05 | Encrypted, owner-scoped originals | I | PDF p7-8; PPT s15 | backend/files.py:73,93; backend/store.py:151 | Encrypted database blobs instead of pictured disk paths; download/owner tests passed. | BE-03 |
| DOC-06 | Durable queue, lease and extraction outcome | I | PPT s15 | backend/files.py:105,125 | Queue and expired-lease recovery exist; worker reliability needs fault-injection tests. | BE-03 |
| DOC-07 | Text extraction from digital PDFs | I | PDF p4; PPT s15 | backend/ocr_worker.py:69; tests/test_workflows.py:121 | Digital PDF extraction passed in existing suite. | BE-03 |
| DOC-08 | Scanned image/PDF OCR | P | PDF p4; PPT s15 | backend/ocr_worker.py:28,82; tests/test_workflows.py:244 | Tesseract path exists; executable absent, scan test skipped. | BE-01 / BE-03 |
| DOC-09 | Lab name/value/unit/range extraction | P | PDF p3-4; PPT s16 | backend/ocr_worker.py:14,45 | Small regex vocabulary; common synthetic line covered, real layout/locale coverage unproven. | BE-03 |
| DOC-10 | Prescription drug/dose/frequency/duration extraction | P | PDF p3-4; PPT s16 | backend/ocr_worker.py:23,52 | Rule parser exists; handwriting, layout and incomplete-frequency handling need evaluation. | BE-03 |
| DOC-11 | Clinical report type inference | M | PPT s16 CBC/lipid/glucose/thyroid | backend/files.py:42; backend/ocr_worker.py:45 | Report versus prescription category exists; panel-type inference does not. | BE-03 |
| DOC-12 | Human correction with saved provenance | P | PPT s16 | frontend/src/patient.tsx:255; backend/health.py:231 | Editable values exist; detected/confirmed/corrected provenance is not durably linked. | BE-03 / UI-01 |
| DOC-13 | Persisted confirmation and duplicate-safe completion | P | PPT s16 | backend/health.py:231; frontend/src/patient.tsx:257,274 | Repeated confirmation created two labs; document stayed needs_review. | BE-03 / UI-01 |
| DOC-14 | Original scan alongside extracted values | M | PPT s16 review screen | frontend/src/patient.tsx:267 | Download original exists; no in-place original preview. | UI-01 |
| DOC-15 | Applicable reference ranges and severity flags | P | PDF p3; PPT s16 | backend/health.py:53; data/reference_ranges.csv:1 | Printed/adult reviewed ranges supported; catalog empty, no CRITICAL classification or population-specific rules. | BE-04 |
| DOC-16 | Plain-language report explanation | P | PDF p2-4,6; PPT s12 UC-108 | backend/education.py:25,116; frontend/src/patient.tsx:343 | Fixed explanation templates for individual labs; no full-report LLM summary. | BE-06 / UI-04 |
| DOC-17 | Previous-result comparison and trend chart | I | PDF p3,6,9 | backend/education.py:120; frontend/src/patient.tsx:344 | Compares exact name/unit groups; unit normalization is not implemented. | BE-04 / UI-03 |
| DOC-18 | Failed extraction feedback/manual entry | I | PPT s15 | backend/files.py:120; frontend/src/patient.tsx:269,272 | Failure is shown and manual entry available; no explicit retry UI. | BE-03 / UI-01 |

### Medicines and prescriptions

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| MED-01 | Manual and reviewed prescription records | I | PDF p3; PPT s12 UC-109 | backend/health.py:240; frontend/src/patient.tsx:176 | Manual/review entry exists; review deduplication tracked under DOC-13. | BE-03 |
| MED-02 | Clinician-authored prescriptions | I | PPT s10 professional interaction; existing workflow | backend/care.py:115; frontend/src/care.tsx:170 | Appointment-linked issuing and patient visibility passed backend checks. | BE-05 |
| MED-03 | Medicine schedule lifecycle | P | PDF p3,6 | backend/health.py:247; frontend/src/patient.tsx:104,201 | Create/delete available; no edit/stop lifecycle preserving history, limited schedule recurrence. | BE-04 / UI-03 |
| MED-04 | Taken/skipped/missed dose logging | I | PPT s12 UC-110 | backend/health.py:267; frontend/src/patient.tsx:14 | Repeated taken status does not double-debit in existing test. | BE-04 |
| MED-05 | Medication history and adherence | P | PDF p3 | backend/health.py:135,292; frontend/src/patient.tsx:146 | History events and 7/30-day totals exist; no complete per-dose history screen. | BE-04 / UI-03 |
| MED-06 | Stock and dose quantities | P | PPT s12 UC-109; s14 dosage_quantity | backend/health.py:278; backend/schemas.py:71 | Stock exists but decrements one unit per dose; prescribed multi-unit consumption is not represented. | BE-04 / UI-03 |
| MED-07 | Low-stock refill detection | I | PDF p3; PPT s12 UC-111 | backend/health.py:170; frontend/src/patient.tsx:201 | Threshold and refill cycle exist; outward delivery counted separately. | BE-07 |

### Nutrition

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| NUT-01 | Food selection, quantity, meal and date logging | I | PDF p3 | backend/health.py:297,302; frontend/src/wellness.tsx:63 | Small local food catalog; quantities and log dates supported. | BE-04 / UI-03 |
| NUT-02 | Calories and macronutrient totals | I | PDF p3 | backend/health.py:148; frontend/src/wellness.tsx:35 | Calories, protein, carbs and fat; no full micronutrient catalog claimed. | BE-04 |
| NUT-03 | Personal calorie target | I | PDF p2-4 personalized nutrition | backend/health.py:73; frontend/src/wellness.tsx:71 | Adult formula/manual target; not medical nutrition therapy. | BE-04 |
| NUT-04 | Personalized meal suggestions | P | PDF p3-4 | backend/health.py:312 | Deterministic diet/allergen/calorie filter; limited food catalog and personalization. | BE-04 |
| NUT-05 | Grocery planning | P | PDF p3 | frontend/src/wellness.tsx:59 | Generated checkboxes are component-local; plan/list is lost on reload/navigation. | BE-04 / UI-03 |

### Fitness and lifestyle

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| FIT-01 | Steps | I | PDF p3 | backend/health.py:217; frontend/src/wellness.tsx:80 | Logging and 7-day chart present. | BE-04 |
| FIT-02 | Exercise type and duration | I | PDF p3 | frontend/src/wellness.tsx:119; backend/health.py:217 | Exercise notes and minutes supported. | BE-04 |
| FIT-03 | Sleep tracking | I | PDF p3 | frontend/src/wellness.tsx:80; backend/health.py:219 | Hour logging, validation, chart present. | BE-04 |
| FIT-04 | Water tracking | I | PDF p3 | frontend/src/wellness.tsx:80; backend/health.py:219 | Litres and progress supported. | BE-04 |
| FIT-05 | Weight log and trend | I | PDF p3 | frontend/src/patient.tsx:6; frontend/src/wellness.tsx:84 | Weight history exists; shared profile synchronization is PRO-03. | BE-04 |
| FIT-06 | Activity goals and progress | I | PDF p3 | backend/schemas.py:60; frontend/src/wellness.tsx:96 | Goal editing/progress implemented; bounds and aggregates need edge-case tests. | BE-04 / UI-03 |

### Mental wellness

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| WEL-01 | Private journal and tags | I | PDF p3 | backend/health.py:346,352; frontend/src/wellness.tsx:168 | Journal persistence, access separation and delete exist. | BE-06 |
| WEL-02 | Mood check-in | I | PDF p3 | backend/health.py:339; frontend/src/wellness.tsx:181 | Mood scale 1-5. | BE-04 |
| WEL-03 | Stress check-in | I | PDF p3 | backend/schemas.py:101; frontend/src/wellness.tsx:184 | Stress scale 1-5. | BE-04 |
| WEL-04 | Reflective prompts | I | PDF p3 | frontend/src/wellness.tsx:132,174 | Four static prompts; no personalized model claim. | UI-03 |
| WEL-05 | Relaxation exercises | I | PDF p3 | frontend/src/wellness.tsx:133,178 | Two timed exercises, stop action; browser behavior unverified. | UI-03 |
| WEL-06 | Mood/stress trends | I | PDF p3 | frontend/src/wellness.tsx:147,164 | 30-day mean chart implemented; browser behavior unverified. | UI-03 |

### Doctor portal and sharing

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| CARE-01 | Verified clinician directory | I | PDF p3; PPT s10 | backend/care.py:54; frontend/src/care.tsx:58 | Verified MFA-enrolled clinicians only. | BE-05 |
| CARE-02 | Platform and external appointments | I | PDF p3,6 | backend/care.py:72; frontend/src/care.tsx:82 | Booking and exact-slot uniqueness tested. | BE-05 |
| CARE-03 | Appointment decisions and cancellation | I | PDF p6; PPT s13 UC-205 | backend/care.py:95; frontend/src/care.tsx:145 | Role-specific state transitions implemented. | BE-05 |
| CARE-04 | Scoped sharing with expiry | I | PDF p2-3,8; PPT s13 UC-201 | backend/care.py:147; frontend/src/care.tsx:89 | Category grants for named verified doctor, configurable days. | BE-05 |
| CARE-05 | Revocation and access validation | I | PDF p8; PPT s13 UC-202/203 | backend/care.py:159,176,199 | Expiry/revoke and unauthorized reads tested. | BE-05 |
| CARE-06 | Professional record review | I | PDF p3; PPT s13 UC-203 | backend/care.py:199; frontend/src/care.tsx:153 | Scoped records visible; raw reports not included in grant categories. | BE-05 |
| CARE-07 | Clinical notes | I | PDF p3; PPT s13 UC-204 | backend/care.py:214; frontend/src/care.tsx:174 | Notes tied to authorized record/category, visible to patient. | BE-05 |
| CARE-08 | 24-hour access-pass issuance/redemption | M | PPT s13 UC-201/202 | backend/care.py:147; backend/store.py:82 | Direct named-doctor grants exist; no token/pass issue or redemption flow. | BE-05 / UI-02 |
| CARE-09 | Integrated patient summary for clinician | P | PDF p3; PPT s10 | frontend/src/care.tsx:108,153 | Categorized records exist; no consolidated clinical summary/trend view. | UI-03 |

### Assistant and education

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| AI-01 | Grounded public health education | I | PDF p2-4,6 | backend/education.py:50; backend/seed.py:11 | Lexical retrieval over five starter summaries plus admin-approved entries. | BE-06 |
| AI-02 | Source citations and source administration | I | PDF p4,8; PPT s10 | backend/education.py:59,88; backend/care.py:263 | Source links and create/delete knowledge supported. | BE-06 |
| AI-03 | LLM-powered conversation | P | PDF p2,4,6; PPT s13 UC-206 | backend/local_model.py:9; backend/education.py:81 | Optional Ollama only ranks public snippets; no generative conversational answer or contextual multi-turn reasoning. | BE-06 |
| AI-04 | RAG over authorized uploaded documents | M | PDF p4 RAG; PPT s13 UC-207 | backend/education.py:64 | Structured lab/vital/medicine/fitness records are matched; raw document retrieval/chunking absent. | BE-06 |
| AI-05 | Opt-in questions over saved records | I | PDF p3; PPT s13 UC-207 | backend/education.py:64; frontend/src/assistant.tsx:34 | Per-question opt-in and owner-scoped matching tested. | BE-06 |
| AI-06 | AI labeling and limitations | P | PDF p7-8 | backend/education.py:13; frontend/src/assistant.tsx:31,42 | Disclaimer exists; deterministic output is universally labeled AI-generated; provider distinctions unclear. | BE-06 / UI-04 |
| AI-07 | Clinical refusal and emergency/crisis handling | P | PDF p8; PPT s13 UC-208 | backend/education.py:15,50; frontend/src/ui.tsx:205 | Phrase-based rules and some tests; no robust clinical/safety evaluation or localization validation. | BE-06 / UI-04 |

### Reminders and notifications

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| REM-01 | Medicine due reminders | I | PDF p3 | backend/health.py:162; frontend/src/care.tsx:75 | Computed in-app reminders only. | BE-07 |
| REM-02 | Appointment reminders | I | PDF p3 | backend/health.py:158 | One-hour advance in-app reminder; external care test passed. | BE-07 |
| REM-03 | Checkup reminders | I | PDF p3 | backend/schemas.py:172; backend/health.py:364 | Manual future reminder supported. | BE-07 |
| REM-04 | Lab-test reminders | I | PDF p3 | backend/schemas.py:175; frontend/src/care.tsx:98 | Manual lab category supported. | BE-07 |
| REM-05 | Vaccination reminders | I | PDF p3 | backend/schemas.py:175; frontend/src/care.tsx:98 | Manual vaccination category; no immunization schedule inference claimed. | BE-07 |
| REM-06 | Refill reminders | I | PDF p3 | backend/health.py:170 | In-app threshold reminder. | BE-07 |
| REM-07 | Wellness reminders | I | PDF p3 | backend/health.py:364; frontend/src/care.tsx:98 | Manual wellness category supported. | BE-07 |
| REM-08 | Snooze and dismiss | I | Supporting reminder lifecycle | backend/health.py:372 | One 15-minute snooze, persistent dismiss; tested. | BE-07 |
| REM-09 | SMTP refill-alert dispatch | M | PPT s12 UC-111 SMTP actor | backend/files.py:125; backend/auth.py:241 | SMTP is only used for password reset. No reminder delivery queue, sender or retry workflow. | BE-07 |

### Dashboard integration

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| DASH-01 | Medical/vital overview | I | PDF p3 Health Dashboard | frontend/src/patient.tsx:92 | Latest readings link to records. | UI-03 |
| DASH-02 | Medication overview | I | PDF p3 Health Dashboard | frontend/src/patient.tsx:83 | Today doses and actions. | UI-03 |
| DASH-03 | Nutrition overview | I | PDF p3 Health Dashboard | frontend/src/patient.tsx:87 | Daily calories/macros and target. | UI-03 |
| DASH-04 | Lifestyle/activity overview | I | PDF p3 Health Dashboard | frontend/src/patient.tsx:46,72 | Steps, water, sleep and activity chart. | UI-03 |
| DASH-05 | Wellness overview | I | PDF p3 Health Dashboard | frontend/src/patient.tsx:96 | Today mood/stress summary. | UI-03 |
| DASH-06 | Appointment overview | I | PDF p3 Health Dashboard | frontend/src/patient.tsx:76 | Upcoming appointment card. | UI-03 |

### Preventive analytics

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| PRE-01 | Selected averages and directional trends | I | PDF p2,4,6 | backend/health.py:88; frontend/src/wellness.tsx:205 | 30-day means and simple three-point direction rule; not a predictive model. | BE-04 |
| PRE-02 | Reference-based flags | P | PDF p4 validated risk calculations | backend/health.py:110; data/reference_ranges.csv:1 | Basic adult BP and printed-range rules; validated cohort/population applicability not demonstrated. | BE-04 |
| PRE-03 | Validated predictive risk calculations | M | PDF p4 | backend/health.py:88 | No implemented validated risk-score model or evaluation protocol. | PLAN-01 |

### Privacy, administration and data lifecycle

| ID | Acceptance item | State | Requirement source | Code evidence | Gap / qualification | Package |
| --- | --- | --- | --- | --- | --- | --- |
| GOV-01 | Patient control of sharing and AI use | I | PDF p7-8 | backend/care.py:147; backend/education.py:64 | Category grants and per-question AI record opt-in. | BE-05 / BE-06 |
| GOV-02 | Persistent consent preferences and retention choice | P | PPT s12 UC-104; s14 UserConsent | backend/store.py:82; backend/schemas.py:182 | Grants exist; no UserConsent equivalent for global analysis/sharing preferences or retention_days. | BE-05 / UI-02 |
| GOV-03 | Admin account/role management | I | PPT s10,13 | backend/care.py:226,242; frontend/src/care.tsx:187 | Eligible roles, MFA prerequisites and session revocation implemented. | BE-02 |
| GOV-04 | Sensitive-action audit and patient access history | I | PDF p6-8; PPT s13 UC-209 | backend/store.py:88,165; backend/care.py:168,257 | Metadata audit, immutability window and access history; not an external event bus. | BE-08 |
| GOV-05 | Encrypted record/document storage | I | PDF p7-8 | backend/store.py:147; backend/files.py:73 | AES-GCM record/file payloads; identity/metadata not all encrypted; threat review separate. | BE-08 |
| GOV-06 | JSON/PDF account export | I | Supporting privacy/data lifecycle | backend/main.py:163,193; frontend/src/account.tsx:107 | Export including original JSON blobs tested. | BE-08 |
| GOV-07 | Account deletion and audit anonymization | I | Supporting privacy/data lifecycle | backend/main.py:209; backend/store.py:101 | Cascade/session revocation/anonymization tested; backup retention separate. | BE-08 |

## Supporting requirements inferred from the workflows

These are engineering implications needed for dependable functionality, not claims that every detail is explicitly specified in the proposal. PLAN-01 must decide ambiguous product semantics before implementation.

| ID | Supporting requirement | State | Evidence / missing acceptance | Package |
| --- | --- | --- | --- | --- |
| H01 | Reproducible Windows environment | P | Missing tzdata caused six backend failures; Python 3.10 is the default shell interpreter. | BE-01 |
| H02 | Reliable launcher subprocess lifecycle | P | scripts.mjs:4 checks POSIX venv only; no child error listener; signal exit maps null to zero. | BE-01 |
| H03 | OCR lease recovery, timeout and retry | P | backend/files.py:105 implements leases; process-crash/restart/race tests absent. | BE-03 |
| H04 | Confirmation idempotency | M | Repeated lab confirmation produced two IDs; must survive retries and reopened dialogs. | BE-03 |
| H05 | Upload deduplication scope | M | Same bytes accepted twice; dedupe must be per owner and must not leak another user's documents. | BE-03 |
| H06 | Detected versus corrected provenance | M | Need original value, corrected value, reviewer/time, candidate identity and source page. | BE-03 |
| H07 | Atomic report/metric/timeline/audit completion | P | Single save transactions exist; no report-level confirmation transaction/state machine. | BE-03 |
| H08 | Deletion/reference consistency | P | backend/health.py:386 deletes selected linked rows, not a complete policy for prescription/medicine/note references. | BE-04 / BE-08 |
| H09 | Explicit sharing granularity | P | Current scope is category-wide including later records; distinguish this from selection of individual records/original files. | PLAN-01 / BE-05 |
| H10 | Revocation and browser stale-data behavior | P | Backend rejects revoked grants; doctor records load on version changes, not ongoing revocation notification. | BE-05 / UI-02 |
| H11 | Consistent time-zone and timestamp semantics | P | Appointments use device time; reminders use profile zone; birth age uses server date. Specify date-only versus instant. | BE-04 / UI-03 |
| H12 | Single authoritative current health values | M | Weight test demonstrated fitness/profile divergence; BMI/calorie/dashboard need agreed precedence. | BE-04 |
| H13 | Dose quantity, stock reversals and refill cycles | P | One-unit decrement; repeat/change handling exists but multi-unit, depletion and refill concurrency need tests. | BE-04 |
| H14 | Schedule stop/edit, DST and overdue policy | P | No history-preserving schedule update; define repeated/nonexistent local times and late-dose behavior. | BE-04 / BE-07 |
| H15 | Out-of-app delivery and patient opt-in | M | No background reminder sender; current UI polls only while visible. SMTP actor is an unfulfilled diagram promise. | BE-07 |
| H16 | Delivery deduplication, retries and cancellation | M | Need delivery identity, retries, persisted outcomes, revocation/cancellation and restart recovery for chosen channel. | BE-07 |
| H17 | Loading/error/empty/session-expiry recovery | P | Shared controls exist; browser coverage and each critical workflow are not verified. | UI-01 / UI-05 |
| H18 | Bounded history and pagination | M | backend/store.py:183 loads all matching entries; dashboard, history and exports need explicit bounds/streaming decisions. | BE-08 |
| H19 | Retention across records, exports and backups | P | Audit retention is fixed at 180 days; patient retention choice and backup deletion policy absent. | BE-08 |
| H20 | Audit metadata without health-content disclosure | I | Metadata-only audit schema; note content exclusion tested. | BE-08 |
| H21 | Key recovery/rotation and complete restore | P | Encrypted backup test passed; operational restore with original encryption keys and rotation not demonstrated. | BE-08 |
| H22 | Lost-update protection for shared profile forms | P | Several forms spread old profile into PUT; no record version/conditional update contract. | BE-04 |
| H23 | AI prompt-injection, leakage and bias evaluation | P | Constrained ranking and owner checks exist; no systematic adversarial/clinical evaluation corpus. | BE-06 |
| H24 | Knowledge provenance and review lifecycle | P | Publisher/url/approver exist; version/review dates, expiry and change history absent. | BE-06 |
| H25 | Provider mode, fallback and truthful labels | P | Deterministic mode versus optional model ranking not clearly disclosed in every UI response. | BE-06 / UI-04 |
| H26 | Clinical-rule governance | M | Reference CSV is empty; critical ranges and risk scores require qualified review and applicability evidence, not invented thresholds. | PLAN-01 / BE-04 |
| H27 | Repeatable real-browser acceptance tests | M | No Playwright/UI suite in this root; current browser session could not start. | UI-05 |
| H28 | Parallel worktree runtime isolation | M | Worktrees absent; ports, SQLite paths, generated keys and build output need per-worktree settings. | ORCH-02 |
| H29 | Schema evolution and rollback | M | store.py only creates tables if absent; no versioned migration strategy for existing encrypted state. | BE-08 |
| H30 | Source-to-contract-to-test traceability | M | No SCHEMA.md; documents still describe former architecture. | PLAN-01 |
| H31 | Dose-time correctness | P | record_dose rejects future dates but not a future time on today's date; agree early-dose logging policy and verify it. | BE-04 |
| H32 | Input validation and unauthorized-field rejection | I | Pydantic extra=forbid and allow_inf_nan=False; tested invalid reminder fields. | BE-02 / BE-04 |


## Non-functional gates

| ID | Proposal category | State | Acceptance still needed | Package |
| --- | --- | --- | --- | --- |
| NF-01 | Security | P | Cross-user/cross-role matrix, MFA recovery policy, key handling, dependency/security review, production TLS/host/CSRF tests | BE-02, BE-08 |
| NF-02 | Privacy | P | Granular consent policy, exports/deletion/backup lifecycle, AI disclosure and minimization checks | BE-05, BE-06, BE-08 |
| NF-03 | Usability/accessibility | Unverified | Keyboard/screen-reader checks, contrast, mobile layout, clear errors, all portal workflows | UI-05 |
| NF-04 | Performance | Unverified | Agreed workload/data size and measured latency/memory; 24 requests is not a benchmark | BE-08 |
| NF-05 | Reliability | P | Duplicate-safe writes, OCR restart recovery, reminder delivery, restore drills, data consistency | BE-03, BE-04, BE-07, BE-08 |
| NF-06 | Scalability/extensibility | Unverified | Document SQLite/process limits and supported scale; do not build future integrations now | PLAN-01, BE-08 |
| NF-07 | Maintainability | P | Current contracts/SRS, focused tests, CI, migration/versioning and reproducible setup | PLAN-01, BE-01, BE-08 |
| NF-08 | Transparency | P | Correct provider labels, applicability/source information, limitations and honest validation record | BE-06, UI-04 |

## Semester-I deliverables

| ID | Deliverable | State | Source/evidence | Remaining work |
| --- | --- | --- | --- | --- |
| AC-01 | Problem identification/background | I | PDF p1-2; PPT s2-4 | Present in supplied proposal. |
| AC-02 | Literature survey/existing-system analysis | P | PDF p10 competitor addendum | Two competitor summaries; no structured literature review/evidence matrix in this root. |
| AC-03 | Objectives/scope/assumptions/constraints | P | PDF p2; docs/REQUIREMENTS.md | Objectives/scope present; implementation deviations and accepted constraints need formal reconciliation. |
| AC-04 | Software Requirements Specification | M | PDF p7 deliverables | Feature list is not a complete SRS with uniquely testable acceptance criteria. |
| AC-05 | Use-case and requirement models | P | PPT s12-13 | Diagrams exist but swapped image/title pairing and obsolete flows need reconciliation. |
| AC-06 | Architecture and module design | P | PPT s6,11; docs/DESIGN.md | Deck and current implementation disagree. |
| AC-07 | ER diagram and database schema | P | PPT s14; backend/store.py:42 | Class diagram is not a current ER diagram; actual SQLite schema exists in source. |
| AC-08 | Data-flow and other design diagrams | P | PPT s15-16 | Activities exist; no matching current DFD and several promised states absent. |
| AC-09 | UI/UX wireframes and prototype | P | frontend/src/main.tsx; PDF p8 | Working source/build exists; no wireframe artifacts or current browser acceptance evidence. |
| AC-10 | AI/OCR feasibility study and initial PoC | P | backend/ocr_worker.py; backend/education.py | PoC exists; measured dataset, accuracy, safety and feasibility report incomplete. |
| AC-11 | Timeline, allocation, testing strategy and documentation | P | TASKS.md; README.md; tests/test_workflows.py | Allocation/setup/tests exist; dependency schedule, complete test strategy and delivery evidence still needed. |


## Optional and future scope — excluded from current completion

| ID | Item | Source | Disposition |
| --- | --- | --- | --- |
| FUT-01 | Food recognition/computer vision | PDF p3-4 optional | Not implemented; optional |
| FUT-02 | Smartwatch/wearables | PDF p8 | Future |
| FUT-03 | Voice assistant | PDF p8 | Future |
| FUT-04 | Multiple interface languages | PDF p8 | Future; optional OCR language setting is not a localized UI |
| FUT-05 | Telemedicine/video consultations | PDF p8 | Future; appointment booking is not telemedicine |
| FUT-06 | Hospital/clinic integrations | PDF p8 | Future |
| FUT-07 | Pharmacy/delivery integrations | PDF p8 | Future |
| FUT-08 | Insurance integrations | PDF p8 | Future |
| FUT-09 | Family/caregiver access | PDF p8 | Future; doctor grants do not fulfill caregiver roles |
| FUT-10 | IoT monitoring | PDF p8 | Future |
| FUT-11 | Advanced personalized analytics/recommendations | PDF p8 | Future; distinguish from the current basic validated-risk scope decision |

## Diagram inventory and mapping

The two use-case images contain **23 use cases**. These overlap the 100 acceptance items and are not added to the total.

| Use-case ID | Audit mapping |
| --- | --- |
| UC-101 | AUTH-01, AUTH-03 |
| UC-102 | AUTH-02 |
| UC-103 | PRO-01–08 |
| UC-104 | GOV-01–02 |
| UC-105 | DOC-01–05 |
| UC-106 | DOC-06–11 |
| UC-107 | DOC-12–14 |
| UC-108 | DOC-15–17 |
| UC-109 | MED-01–03, MED-06 |
| UC-110 | MED-04–05 |
| UC-111 | MED-07, REM-06, REM-09 |
| UC-112 | PRO-03–08, FIT-01–06 |
| UC-113 | PRO-10 |
| UC-201 | CARE-04, CARE-08 |
| UC-202 | CARE-05, CARE-08 |
| UC-203 | CARE-06, CARE-09 |
| UC-204 | CARE-07 |
| UC-205 | CARE-02–03 |
| UC-206 | AI-01–03 |
| UC-207 | AI-04–05 |
| UC-208 | AI-07 |
| UC-209 | GOV-04 |
| UC-210 | AUTH-04–05, GOV-03 |

The class image has **21 named classes**. This is a conceptual mapping, not a demand to create 19 classes/tables.

| Diagram classes | Current equivalent / gap |
| --- | --- |
| User, Role | users table with single role string; no separate roles relation |
| Profile | encrypted profile entry |
| UserConsent | grants plus per-request AI flag; persistent global settings absent |
| HealthMetric | vital/fitness/lab entries with differing shapes |
| Allergy | list inside profile, not severity/reaction entity |
| MedicalCondition | absent |
| HealthTimelineEvent | frontend-derived timeline, no dedicated event entity |
| Appointment | appointments table |
| PatientAccessGrant | grants table; access token absent |
| DoctorConsultation | record-linked note; full consultation/follow-up fields absent |
| Prescription, Medication | prescription/medicine entries |
| MedicationSchedule | times/start/end inside medicine; dosage_quantity absent |
| MedicationLog | dose and dose_event entries |
| MedicalDocument | document entry + encrypted documents blob |
| MedicalReport, ReportExtractionItem | document candidates + independent lab records; confirmation linkage/provenance incomplete |
| Notification | computed reminder plus reminder_state; no durable dispatched notification entity |
| ChatSession, ChatMessage | flat chat entries; no session grouping or conversational context |


## Handoff

Use [work packages](AGENT_WORK_PACKAGES.md) for acceptance criteria and dependencies, [agent prompts](AGENT_PROMPTS.md) to launch each external session, and [the root task board](../TASKS.md) for exact owned paths. Do not start every package at once. Work follows the waves and contract gates described there.
