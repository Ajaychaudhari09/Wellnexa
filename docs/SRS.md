# WellNexa Software Requirements Specification (SRS)

**Baseline:** `b36dfea` (standalone root)  
**Task:** `PLAN-01`  
**Sources:** `WellNexa_AI_Project_Proposal_Updated.pdf`, `WellNexa_AI_Diagrams_Enlarged.pptx`, `docs/FEATURE_AUDIT.md`, `docs/SCOPE_DECISIONS.md`  

> [!IMPORTANT]
> **Baseline Status:** Out of **100 functional acceptance items**, **70** have an Implemented path (`I`), **20** are Partial (`P`), and **10** are Missing (`M`). **70 `I` items is 70% implementation-path presence, NOT 70% production completion.** Every `I`, `P`, and `M` item requires passing acceptance/regression evidence under its assigned work package before being marked `DONE`.

---

## 1. Functional Requirements (100 Deduplicated Items)

### 1.1 Identity and Access (`AUTH-01`–`AUTH-07`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `AUTH-01` | Patient & clinician registration | `I` | `POST /api/auth/register` validates inputs, hashes password with Argon2id, enforces doctor registration number, and creates session. | `SCHEMA.md §2.1`; `BE-02` |
| `AUTH-02` | JWT cookie login, logout, and rotating refresh | `I` | `wn_access` (15m) + `wn_refresh` (7d) HttpOnly/SameSite=Strict cookies; refresh reuse revokes entire session family. | `SCHEMA.md §2.1`; `BE-02` |
| `AUTH-03` | Email account verification | `M` | One-use verification token with expiry, resend throttle, and explicit restrictions for unverified patients; separate from clinician approval. | `SCHEMA.md §2.1`; `BE-02` / `UI-02` |
| `AUTH-04` | Patient/doctor/admin role enforcement | `I` | Every endpoint enforces role gate; cross-role and cross-owner requests return `403`/`404`. | `SCHEMA.md §1.3`; `BE-02` |
| `AUTH-05` | Clinician verification & mandatory MFA | `I` | Doctors/admins require TOTP (`mfa=true`); doctors additionally require admin approval (`verified=true`). | `SCHEMA.md §1.3, §2.1`; `BE-02` |
| `AUTH-06` | Password recovery and reset | `I` | Single-use 30-min reset token revokes all sessions on reset; mail delivery tested via mock transport. | `SCHEMA.md §2.1`; `BE-02` |
| `AUTH-07` | Account security controls | `I` | 5-attempt lockout (15 min), rate limits (`429`), TOTP replay protection (`totp_step`), common-password rejection. | `SCHEMA.md §2.1`; `BE-02` |

### 1.2 Profile and Longitudinal Records (`PRO-01`–`PRO-10`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `PRO-01` | Date of birth and computed age | `I` | Validated `birth` (`1900..today`); server computes `age` using profile/local date rules. | `SCHEMA.md §2.3`; `BE-04` / `UI-03` |
| `PRO-02` | Height | `I` | Profile `height` validated (`40–260` cm). | `SCHEMA.md §2.3`; `BE-04` / `UI-03` |
| `PRO-03` | Shared current weight across modules | `P` | Single authoritative weight rule (`H12`): logging a `weight` metric updates authoritative current weight; BMI, calories, and dashboard stay consistent. | `SCHEMA.md §3.2`; `BE-04` / `UI-03` |
| `PRO-04` | BMI and profile-dependent estimates | `P` | Adult (`age >= 18`) BMI and Mifflin-St Jeor calorie estimate use authoritative weight and height. | `SCHEMA.md §3.2`; `BE-04` |
| `PRO-05` | Blood-pressure readings | `I` | `systolic` (`<=350`) and `diastolic` (`<=250`) metrics with `day` and optional `measured_at`. | `SCHEMA.md §2.3`; `BE-04` / `UI-03` |
| `PRO-06` | Blood glucose and pulse readings | `I` | `glucose` (`<=2000`) and `pulse` (`<=300`) numeric readings with date/time validation. | `SCHEMA.md §2.3`; `BE-04` / `UI-03` |
| `PRO-07` | Allergy list | `I` | Up to 40 allergy strings persisted in profile; exact case-insensitive match surfaced on medicines and meal plans. | `SCHEMA.md §2.3`; `BE-04` |
| `PRO-08` | Lifestyle and health goals | `I` | Free-text `lifestyle`/`health_goals` and numeric `goals` (`steps`, `exercise`, `sleep`, `water`, `weight`) persisted without clobbering (`H22`). | `SCHEMA.md §2.3, §3.2`; `BE-04` |
| `PRO-09` | Structured medical conditions & history | `M` | CRUD for `condition` records (`name`, `diagnosed_date`, `status`: `active`/`resolved`/`remission`, `notes`); included in timeline, export, and doctor summary. | `SCHEMA.md §2.3`; `BE-04` / `UI-03` |
| `PRO-10` | Chronological health timeline & filters | `I` | Derived timeline merges labs, vitals, documents, appointments, and conditions with category filters. | `UI-03` |

### 1.3 Documents, OCR and Report Review (`DOC-01`–`DOC-18`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `DOC-01` | PDF/JPEG/PNG upload | `I` | Magic-byte verified upload (`<=10 MB`) returns `202` and `queued` status. | `SCHEMA.md §2.2`; `BE-03` |
| `DOC-02` | WEBP upload support | `M` | `RIFF....WEBP` magic-byte and Pillow decode validation added; accepted in UI dropzone. | `SCHEMA.md §2.2`; `BE-03` / `UI-01` |
| `DOC-03` | File size, signature, page, and decoder limits | `I` | Rejects `>10 MB` (`413`), bad signature (`415`), encrypted/>20-page PDF (`422`), `>24 MP` image (`422`). | `SCHEMA.md §2.2`; `BE-03` |
| `DOC-04` | Owner-scoped SHA-256 deduplication | `M` | Identical file bytes by the same owner return existing document reference (`409 {"detail": "...", "existing_id": ...}` per `SCHEMA.md §2.2`) without leaking across users (`H05`). | `SCHEMA.md §3.1`; `BE-03` |
| `DOC-05` | Encrypted, owner-scoped originals | `I` | Original bytes sealed with AES-GCM (`file:{owner}:{doc_id}`); only owner can download/preview. | `SCHEMA.md §2.2`; `BE-03` |
| `DOC-06` | Durable queue, lease, and extraction outcome | `I` | SQLite `documents` state (`queued` -> `running` with 75s lease -> `done`) recovers stale leases on restart. | `SCHEMA.md §3.1`; `BE-03` |
| `DOC-07` | Text extraction from digital PDFs | `I` | PyMuPDF extracts text per page (`mode: "PDF text"`). | `BE-03` |
| `DOC-08` | Scanned image/PDF OCR | `P` | Tesseract 5 runs on rasterized/image pages (`mode: "OCR"`, confidence score); scan tests must execute when Tesseract is installed. | `BE-01` / `BE-03` |
| `DOC-09` | Lab name/value/unit/range extraction | `P` | Rule parser extracts lab candidates (`name`, `value`, `unit`, `low`, `high`) with `source_page`; limitations documented. | `BE-03` |
| `DOC-10` | Prescription drug/dose/frequency/duration extraction | `P` | Rule parser extracts prescription candidates (`name`, `dose`, `frequency`, `duration`) with `source_page`. | `BE-03` |
| `DOC-11` | Clinical report type inference | `M` | Deterministic `report_type` (`CBC`, `LIPID_PROFILE`, `BLOOD_GLUCOSE`, `THYROID`, `UNKNOWN`) persisted on `document`. | `SCHEMA.md §3.1`; `BE-03` |
| `DOC-12` | Human correction with saved provenance | `P` | Candidate retains `detected`, `confirmed`, `user_corrected`, `confirmed_by`, `confirmed_at`, `linked_record_id`. | `SCHEMA.md §3.1`; `BE-03` / `UI-01` |
| `DOC-13` | Persisted confirmation & duplicate-safe completion | `P` | `POST /api/health/documents/{id}/confirm` atomically confirms candidates, creates records, updates document to `partially_confirmed`/`confirmed`, and is idempotent on retry/reopen. | `SCHEMA.md §3.1`; `BE-03` / `UI-01` |
| `DOC-14` | Original scan alongside extracted values | `M` | Inline browser-safe preview (`GET /api/health/documents/{id}/download?inline=1` or blob URL) rendered beside candidate fields. | `UI-01` |
| `DOC-15` | Applicable reference ranges and severity flags | `P` | Uses patient-confirmed printed range or reviewed adult `reference_ranges.csv`; `CRITICAL` deferred (Gate D). | `SCHEMA.md §2.3`; `BE-04` |
| `DOC-16` | Plain-language report explanation | `P` | `GET /api/education/lab/{id}` explains individual labs; full-report LLM summary gated by Gate B. | `BE-06` / `UI-04` |
| `DOC-17` | Previous-result comparison and trend chart | `I` | Compares prior confirmed labs matching exact `name` + `unit` (case-insensitive). | `BE-04` / `UI-03` |
| `DOC-18` | Failed extraction feedback and manual entry | `I` | Failed documents display error + warnings, allow explicit retry (`POST /api/health/documents/{id}/retry`), and retain manual entry. | `SCHEMA.md §2.2`; `BE-03` / `UI-01` |

### 1.4 Medicines and Prescriptions (`MED-01`–`MED-07`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `MED-01` | Manual and reviewed prescription records | `I` | Patient can create manual or OCR-confirmed prescriptions (`POST /api/health/prescriptions` or `/confirm`). | `SCHEMA.md §2.3, §3.1`; `BE-03` |
| `MED-02` | Clinician-authored prescriptions | `I` | Verified doctor issues prescription linked to `approved`/`completed` appointment; read-only for patient deletion. | `SCHEMA.md §2.4`; `BE-05` |
| `MED-03` | Medicine schedule lifecycle | `P` | Supports create, history-preserving edit/stop (`PATCH /api/health/medicines/{id}` setting `status='stopped'`), and delete. | `SCHEMA.md §3.3`; `BE-04` / `UI-03` |
| `MED-04` | Taken/skipped/missed dose logging | `I` | Idempotent status logging per `(medicine, day, time)` without double-debiting stock. | `SCHEMA.md §3.3`; `BE-04` |
| `MED-05` | Medication history and adherence | `P` | 7/30-day adherence plus queryable `GET /api/health/medicines/{id}/history` (`dose_event` log). | `SCHEMA.md §3.3`; `BE-04` / `UI-03` |
| `MED-06` | Stock and dose quantities | `P` | `dosage_quantity` (default `1`) and `dosage_unit` per scheduled dose; stock decrements/reverses by `dosage_quantity`. | `SCHEMA.md §3.3`; `BE-04` / `UI-03` |
| `MED-07` | Low-stock refill detection | `I` | Triggers `refill` reminder when `quantity <= threshold` for active schedules. | `BE-07` |

### 1.5 Nutrition (`NUT-01`–`NUT-05`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `NUT-01` | Food selection, quantity, meal, and date logging | `I` | Logs catalog foods (`data/food.csv`) in grams by meal and local date. | `SCHEMA.md §2.3`; `BE-04` / `UI-03` |
| `NUT-02` | Calories and macronutrient totals | `I` | Computes daily `kcal`, `protein`, `carbs`, `fat` totals. | `BE-04` |
| `NUT-03` | Personal calorie target | `I` | Uses manual `profile.calories` override or adult Mifflin-St Jeor estimate. | `BE-04` |
| `NUT-04` | Personalized meal suggestions | `P` | `GET /api/health/meal-plan` filters by `diet`, `allergies`, and `calorie_target` with explicit source attribution. | `BE-04` |
| `NUT-05` | Grocery planning | `P` | Generated grocery list and checked state persist across reloads (`GET/PUT /api/health/grocery-list`). | `SCHEMA.md §2.3`; `BE-04` / `UI-03` |

### 1.6 Fitness and Lifestyle (`FIT-01`–`FIT-06`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `FIT-01` | Steps tracking | `I` | Numeric `steps` metric logged and charted over 7 days. | `BE-04` |
| `FIT-02` | Exercise type and duration | `I` | `exercise` minutes + `detail` note logged. | `BE-04` |
| `FIT-03` | Sleep tracking | `I` | `sleep` hours (`<=24`) logged and charted. | `BE-04` |
| `FIT-04` | Water tracking | `I` | `water` litres (`<=30`) logged and compared to goal. | `BE-04` |
| `FIT-05` | Weight log and trend | `I` | `weight` metric (`<=500` kg) logged and synchronized with authoritative weight (`PRO-03`). | `SCHEMA.md §3.2`; `BE-04` |
| `FIT-06` | Activity goals and progress | `I` | Profile `goals` map persisted and compared against daily totals. | `BE-04` / `UI-03` |

### 1.7 Mental Wellness (`WEL-01`–`WEL-06`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `WEL-01` | Private journal and tags | `I` | Journal entries excluded from doctor grants (`SUMMARY`) and include crisis phrase flagging. | `BE-06` |
| `WEL-02` | Mood check-in | `I` | `mood` scale `1–5` validated and stored. | `BE-04` |
| `WEL-03` | Stress check-in | `I` | `stress` scale `1–5` validated and stored. | `BE-04` |
| `WEL-04` | Reflective prompts | `I` | Static reflective prompts usable in browser. | `UI-03` |
| `WEL-05` | Relaxation exercises | `I` | Timed breathing/relaxation exercises with start/stop controls verified in browser. | `UI-03` |
| `WEL-06` | Mood/stress trends | `I` | 30-day mood/stress chart rendered and verified in browser. | `UI-03` |

### 1.8 Doctor Portal and Sharing (`CARE-01`–`CARE-09`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `CARE-01` | Verified clinician directory | `I` | `GET /api/doctors` lists only `role='doctor'`, `verified=1`, `totp IS NOT NULL`. | `BE-05` |
| `CARE-02` | Platform and external appointments | `I` | Unique `(doctor, slot)` and `(patient, slot)` constraints enforced (`409` on conflict). | `BE-05` |
| `CARE-03` | Appointment decisions and cancellation | `I` | Role-specific state machine (`requested`/`approved`/`scheduled` -> `approved`/`declined`/`cancelled`/`completed`). | `BE-05` |
| `CARE-04` | Scoped sharing with expiry | `I` | `POST /api/grants` shares selected categories (`1–90` days) with a named verified doctor; includes future records in those categories unless narrowed. | `SCHEMA.md §2.4`; `BE-05` |
| `CARE-05` | Revocation and access validation | `I` | `DELETE /api/grants/{id}` immediately blocks subsequent doctor reads and notes (`404`). | `BE-05` |
| `CARE-06` | Professional record review | `I` | `GET /api/doctor/patients/{id}` returns only actively granted categories; excludes journals, chats, raw documents. | `BE-05` |
| `CARE-07` | Clinical notes | `I` | `POST /api/doctor/patients/{id}/notes` requires active category grant and existing target record ID. | `BE-05` |
| `CARE-08` | 24-hour access-pass issuance/redemption | `M` | **Pending Gate A.** Implemented only if Option A2 is chosen; otherwise documented deviation. | `SCHEMA.md §2.4`; `BE-05` / `UI-02` |
| `CARE-09` | Integrated patient summary for clinician | `P` | Clinician view presents consolidated summary/trends across granted categories. | `UI-03` |

### 1.9 Assistant and Education (`AI-01`–`AI-07`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `AI-01` | Grounded public health education | `I` | Lexical retrieval over `knowledge` table (5 starter summaries + admin entries). | `BE-06` |
| `AI-02` | Source citations and administration | `I` | HTTPS-only source URLs; admin create/delete audited. | `BE-06` |
| `AI-03` | LLM-powered conversation | `P` | **Pending Gate B.** Current optional Ollama only ranks public IDs; no ungrounded generation. | `SCHEMA.md §3.4`; `BE-06` |
| `AI-04` | RAG over authorized uploaded documents | `M` | **Pending Gate B.** Currently matches structured records only; raw document chunking absent. | `SCHEMA.md §3.4`; `BE-06` |
| `AI-05` | Opt-in questions over saved records | `I` | Per-question `use_records=true` required; owner-scoped matching only. | `BE-06` |
| `AI-06` | AI labeling and limitations | `P` | Response carries explicit `provider_mode` (`deterministic_extractive` vs `ollama_ranked` vs `safety_refusal`) and honest UI label. | `SCHEMA.md §3.4`; `BE-06` / `UI-04` |
| `AI-07` | Clinical refusal and emergency/crisis handling | `P` | Evaluated against synthetic corpus (`education_cases.json`) for refusal, crisis, emergency, injection, and leakage. | `BE-06` / `UI-04` |

### 1.10 Reminders and Notifications (`REM-01`–`REM-09`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `REM-01` | Medicine due reminders | `I` | Computed from active schedules (`-1/0/+1` days) in profile timezone. | `BE-07` |
| `REM-02` | Appointment reminders | `I` | Computed 1 hour before `approved`/`scheduled` appointments. | `BE-07` |
| `REM-03` | Checkup reminders | `I` | Manual future reminder (`category='checkup'`). | `BE-07` |
| `REM-04` | Lab-test reminders | `I` | Manual future reminder (`category='lab'`). | `BE-07` |
| `REM-05` | Vaccination reminders | `I` | Manual future reminder (`category='vaccination'`). | `BE-07` |
| `REM-06` | Refill reminders | `I` | Computed when `quantity <= threshold` per `stock_cycle`. | `BE-07` |
| `REM-07` | Wellness reminders | `I` | Manual future reminder (`category='wellness'`). | `BE-07` |
| `REM-08` | Snooze and dismiss | `I` | One 15-minute snooze when due; persistent dismiss. | `BE-07` |
| `REM-09` | SMTP refill-alert dispatch | `M` | **Pending Gate C.** If enabled, uses persisted delivery log, retry, opt-in, and fake test transport. | `BE-07` |

### 1.11 Dashboard Integration (`DASH-01`–`DASH-06`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `DASH-01` | Medical/vital overview | `I` | Latest lab/vital readings link to Records. | `UI-03` |
| `DASH-02` | Medication overview | `I` | Today's scheduled doses with inline log actions. | `UI-03` |
| `DASH-03` | Nutrition overview | `I` | Daily calories/macros vs. `calorie_target`. | `UI-03` |
| `DASH-04` | Lifestyle/activity overview | `I` | Steps, water, sleep, and 7-day activity chart. | `UI-03` |
| `DASH-05` | Wellness overview | `I` | Today's mood/stress summary. | `UI-03` |
| `DASH-06` | Appointment overview | `I` | Next upcoming appointment card. | `UI-03` |

### 1.12 Preventive Analytics (`PRE-01`–`PRE-03`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `PRE-01` | Selected averages and directional trends | `I` | 30-day means and 3-point >10% directional change flags. | `BE-04` |
| `PRE-02` | Reference-based flags | `P` | Adult BP (`130/80`) + printed/reviewed lab ranges; `reference_ranges.csv` populated only from qualified clinical sources. | `BE-04` |
| `PRE-03` | Validated predictive risk calculations | `M` | **Deferred (Gate D).** Excluded from PoC until clinically validated model/protocol is provided. | `PLAN-01` |

### 1.13 Privacy, Administration and Data Lifecycle (`GOV-01`–`GOV-07`)

| ID | Requirement | Audit State | Acceptance Criterion | Contract / Owner |
| --- | --- | --- | --- | --- |
| `GOV-01` | Patient control of sharing and AI use | `I` | Category grants + per-question `use_records` opt-in. | `BE-05` / `BE-06` |
| `GOV-02` | Persistent consent preferences & retention | `P` | `GET/PUT /api/health/consent` stores `allow_ai_analysis`, `allow_doctor_sharing`, `data_retention_days`. | `SCHEMA.md §2.3`; `BE-05` / `UI-02` |
| `GOV-03` | Admin account/role management | `I` | Doctor verification approval, patient/admin role switch (with no-clinical-record guard), session revocation. | `BE-02` |
| `GOV-04` | Sensitive-action audit & access history | `I` | Metadata-only `audit` table with update-immutability trigger and 180-day delete-protection trigger. | `BE-08` |
| `GOV-05` | Encrypted record/document storage | `I` | AES-GCM (`KEY_ID` + `KEYS`) for `entries.payload`, `documents.body`, `appointments.payload`, `users.totp/registration`. | `BE-08` |
| `GOV-06` | JSON/PDF account export | `I` | `GET /api/account/export/{json,pdf}` exports records, appointments, consents, access history, and base64 originals (JSON). | `BE-08` |
| `GOV-07` | Account deletion & audit anonymization | `I` | `DELETE /api/account` cascades user records, revokes cookies, and `audit_anonymize` trigger sets `actor=NULL, subject=NULL`. | `BE-08` |

---

## 2. Supporting Engineering Requirements (`H01`–`H32`)

| ID | Requirement | State | Target Package |
| --- | --- | --- | --- |
| `H01` | Reproducible Windows Python 3.11+ setup with `tzdata` | `P` | `BE-01` |
| `H02` | Reliable cross-platform `scripts.mjs` launcher lifecycle | `P` | `BE-01` |
| `H03` | OCR lease recovery, timeout, and retry tests | `P` | `BE-03` |
| `H04` | Confirmation idempotency across retries and reopens | `M` | `BE-03` |
| `H05` | Owner-scoped upload deduplication (no cross-user leak) | `M` | `BE-03` |
| `H06` | Detected vs. corrected candidate provenance + source page | `M` | `BE-03` |
| `H07` | Atomic report/metric/timeline/audit completion transaction | `P` | `BE-03` |
| `H08` | Transactional deletion and reference consistency | `P` | `BE-04` / `BE-08` |
| `H09` | Explicit sharing granularity (category-wide vs. individual) | `P` | `PLAN-01` / `BE-05` |
| `H10` | Revocation and browser stale-data invalidation | `P` | `BE-05` / `UI-02` |
| `H11` | Consistent time-zone and date-only vs. instant semantics | `P` | `BE-04` / `UI-03` |
| `H12` | Single authoritative current weight / health value rule | `M` | `BE-04` |
| `H13` | Dose quantity, stock reversals, and refill cycles | `P` | `BE-04` |
| `H14` | History-preserving schedule stop/edit, DST, overdue policy | `P` | `BE-04` / `BE-07` |
| `H15` | Out-of-app delivery channel and patient opt-in | `M` | `BE-07` |
| `H16` | Delivery deduplication, retries, and cancellation | `M` | `BE-07` |
| `H17` | Loading/error/empty/session-expiry UI recovery | `P` | `UI-01` / `UI-05` |
| `H18` | Bounded history, pagination, and export limits | `M` | `BE-08` |
| `H19` | Retention across records, exports, and backups | `P` | `BE-08` |
| `H20` | Audit metadata without health-content disclosure | `I` | `BE-08` |
| `H21` | Key recovery, rotation, and complete backup restore | `P` | `BE-08` |
| `H22` | Optimistic concurrency (`version`) for shared profile forms | `P` | `BE-04` |
| `H23` | AI prompt-injection, leakage, and bias evaluation corpus | `P` | `BE-06` |
| `H24` | Knowledge provenance, version, and review lifecycle | `P` | `BE-06` |
| `H25` | Provider mode, fallback, and truthful UI labels | `P` | `BE-06` / `UI-04` |
| `H26` | Clinical-rule governance (no invented cutoffs) | `M` | `PLAN-01` / `BE-04` |
| `H27` | Repeatable real-browser Playwright acceptance suite | `M` | `UI-05` |
| `H28` | Parallel worktree runtime/port/state isolation | `M` | `ORCH-02` |
| `H29` | SQLite schema versioning, migration, and rollback | `M` | `BE-08` |
| `H30` | Source-to-contract-to-test traceability | `M` | `PLAN-01` |
| `H31` | Dose-time correctness (reject future time on today's date) | `P` | `BE-04` |
| `H32` | Strict input validation (`extra="forbid"`, `allow_inf_nan=False`) | `I` | `BE-02` / `BE-04` |

---

## 3. Non-Functional Requirements (`NF-01`–`NF-08`)

| ID | Category | Acceptance Gate | Owners |
| --- | --- | --- | --- |
| `NF-01` | Security | Cross-user/cross-role matrix, MFA recovery policy, key handling, dependency review, TLS/CSRF checks | `BE-02`, `BE-08` |
| `NF-02` | Privacy | Persistent consent preferences, export/deletion/backup lifecycle, AI disclosure, minimization checks | `BE-05`, `BE-06`, `BE-08` |
| `NF-03` | Usability & Accessibility | Keyboard traversal, modal focus/escape, mobile (375px) layout, contrast, clear errors across all portals | `UI-05` |
| `NF-04` | Performance | Measured latency/memory under agreed dataset/concurrency thresholds | `BE-08` |
| `NF-05` | Reliability | Duplicate-safe writes, OCR restart recovery, reminder delivery, restore drills, data consistency | `BE-03`, `BE-04`, `BE-07`, `BE-08` |
| `NF-06` | Scalability & Extensibility | Document SQLite/single-process limits and supported scale | `PLAN-01`, `BE-08` |
| `NF-07` | Maintainability | Current contracts/SRS, focused tests, CI workflow, schema migrations, reproducible setup | `PLAN-01`, `BE-01`, `BE-08` |
| `NF-08` | Transparency | Honest provider labels, source citations, limitations, and verified test record | `BE-06`, `UI-04` |

---

## 4. Academic Deliverables (`AC-01`–`AC-11`)

Tracked under `ACADEMIC-01` (drafting starts after `PLAN-01`; final behavior claims wait for tested implementation):
- `AC-01`: Problem identification/background (`I` in proposal)
- `AC-02`: Literature survey / competitor matrix (`P` -> `docs/LITERATURE_REVIEW.md`)
- `AC-03`: Objectives, scope, assumptions, constraints (`P` -> `docs/SCOPE_DECISIONS.md`)
- `AC-04`: Software Requirements Specification (`M` -> this `docs/SRS.md`)
- `AC-05`: Use-case and requirement models (`P` -> `docs/DIAGRAM_ALIGNMENT.md`)
- `AC-06`: Architecture and module design (`P` -> `docs/DESIGN.md`, `SCHEMA.md`)
- `AC-07`: ER diagram and database schema (`P` -> `docs/ER_MODEL.md`)
- `AC-08`: Data-flow and design diagrams (`P` -> `docs/DATA_FLOW.md`)
- `AC-09`: UI/UX wireframes and prototype (`P` -> `UI-05` + `docs/UI_QA.md`)
- `AC-10`: AI/OCR feasibility study (`P` -> `BE-03`/`BE-06` + `docs/FEASIBILITY.md`)
- `AC-11`: Timeline, allocation, testing strategy (`P` -> `docs/DELIVERY_PLAN.md`)

---

## 5. Optional and Future Scope (`FUT-01`–`FUT-11` — Out of Scope)

Excluded from the current PoC completion denominator (`docs/FEATURE_AUDIT.md`):
- `FUT-01`: Food recognition / computer vision
- `FUT-02`: Smartwatch / wearable integrations
- `FUT-03`: Voice assistant
- `FUT-04`: Multiple interface languages (optional OCR `WELLNEXA_OCR_LANG` is not localized UI)
- `FUT-05`: Telemedicine / video consultations
- `FUT-06`: Hospital / clinic integrations
- `FUT-07`: Pharmacy / medicine-delivery integrations
- `FUT-08`: Health-insurance integrations
- `FUT-09`: Family / caregiver access
- `FUT-10`: IoT health monitoring
- `FUT-11`: Advanced personalized analytics / recommendations (distinct from deferred `PRE-03`)
