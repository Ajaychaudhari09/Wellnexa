# WellNexa Diagram Alignment

**Source Deck:** `WellNexa_AI_Diagrams_Enlarged.pptx` (read-only; 20 slides, 5 embedded UML diagrams)  
**Baseline:** `b36dfea`  
**Task:** `PLAN-01`  

> [!WARNING]
> **Slide 12 / Slide 13 Title–Image Swap:**  
> In `WellNexa_AI_Diagrams_Enlarged.pptx`, the titles/captions of physical **Slide 12** and **Slide 13** are swapped relative to their embedded images:
> - **Physical Slide 12** (`ppt/slides/slide12.xml`) is titled *"Use Case Diagram I — AI, Clinical Portal & Governance"*, but embeds `ppt/media/image1.png`, which actually depicts **Patient Portal & Diagnostic Health Subsystem (`UC-101`–`UC-113`)** with actors `Patient / User`, `Tesseract OCR Engine`, and `SMTP Alert Service`.
> - **Physical Slide 13** (`ppt/slides/slide13.xml`) is titled *"Use Case Diagram II — Patient Portal & OCR"*, but embeds `ppt/media/image2.png`, which actually depicts **Clinical Portal, AI Assistant & Governance (`UC-201`–`UC-210`)** with actors `Patient / User`, `Administrator`, `Doctor / Clinician`, `OpenAI LLM Engine (RAG Pipeline)`, and `Audit Event Bus (System Log)`.
>
> All mappings below follow the **actual image contents** without modifying the read-only PPTX.

---

## 1. Use-Case Diagram Mapping (23 Use Cases)

### 1.1 Patient Portal & Diagnostic Health Subsystem (`image1.png`, embedded on Slide 12)

| Use-Case ID | Diagram Label | Subsystem / Package | Audit IDs | Current Standalone Equivalent | Alignment / Gap |
| --- | --- | --- | --- | --- | --- |
| `UC-101` | Register & Verify Account | Identity, Profile & Privacy | `AUTH-01`, `AUTH-03` | `POST /api/auth/register` creates session immediately; no email verification | `AUTH-03` missing; planned in `BE-02` / `UI-02` |
| `UC-102` | Authenticate (JWT Login) | Identity, Profile & Privacy | `AUTH-02` | `POST /api/auth/login`, `/refresh`, `/logout` with `wn_access`/`wn_refresh` cookies | Implemented (`BE-02` regression checks) |
| `UC-103` | Manage Demographics Profile | Identity, Profile & Privacy | `PRO-01`–`PRO-08` | `PUT /api/health/profile`, `GET /api/health/workspace` | Weight sync (`PRO-03`), `MedicalCondition` (`PRO-09`), and optimistic locking (`H22`) in `BE-04` |
| `UC-104` | Configure Consent & Privacy | Identity, Profile & Privacy | `GOV-01`, `GOV-02` | Category grants (`POST /api/grants`) + per-chat `use_records` flag | Persistent `UserConsent` preferences & `retention_days` (`GOV-02`) in `BE-05` / `UI-02` |
| `UC-105` | Upload Medical Document | Diagnostic OCR Lab Pipeline | `DOC-01`–`DOC-05` | `POST /api/health/documents` (`202`, encrypted SQLite `documents.body`) | Missing WEBP (`DOC-02`) and SHA-256 deduplication (`DOC-04`, `H05`) in `BE-03` |
| `UC-106` | Extract OCR Lab Biomarkers | Diagnostic OCR Lab Pipeline | `DOC-06`–`DOC-11` | `backend/files.py` worker + `backend/ocr_worker.py` (PyMuPDF + Tesseract) | Tesseract missing in default Windows env (`BE-01`); panel type inference (`DOC-11`) in `BE-03` |
| `UC-107` | Review & Confirm Lab Values | Diagnostic OCR Lab Pipeline | `DOC-12`–`DOC-14` | `GET /api/health/documents/{id}` + `POST /api/health/labs` | Lacks candidate IDs, provenance, idempotent confirmation, and side-by-side preview (`BE-03` / `UI-01`) |
| `UC-108` | Explain Lab Findings | Diagnostic OCR Lab Pipeline | `DOC-15`–`DOC-17` | `GET /api/education/lab/{id}` (fixed template + previous reading) | `reference_ranges.csv` empty (`DOC-15`, `H26`); full-report explanation (`DOC-16`) gated by Gate B |
| `UC-109` | Manage Prescriptions & Stock | Pharmacy & Medication Adherence | `MED-01`–`MED-03`, `MED-06` | `POST /api/health/prescriptions`, `/medicines`, `PATCH /medicines/{id}/stock` | Schedule edit/stop (`MED-03`), `dosage_quantity` (`MED-06`) in `BE-04` |
| `UC-110` | Log Daily Medication Dose | Pharmacy & Medication Adherence | `MED-04`, `MED-05` | `POST /api/health/medicines/{id}/dose` + `dose_event` | Queryable per-dose history & future-time guard (`H31`) in `BE-04` / `UI-03` |
| `UC-111` | Dispatch Low-Stock Refill Alert | Pharmacy & Medication Adherence | `MED-07`, `REM-06`, `REM-09` | Computed in-app `refill` reminder in `workspace.reminders` | Outbound `SMTP Alert Service` (`REM-09`) pending Gate C (`BE-07`) |
| `UC-112` | Monitor Health Metrics & Vitals | Longitudinal Health Records | `PRO-03`–`PRO-08`, `FIT-01`–`FIT-06` | `POST /api/health/metrics`, `GET /api/health/workspace` | Weight authority (`PRO-03`, `H12`) in `BE-04` |
| `UC-113` | Track Longitudinal Timeline Events | Longitudinal Health Records | `PRO-10` | Derived frontend timeline in `frontend/src/patient.tsx` | Remains derived view (no separate table required unless needed); enriched with conditions in `UI-03` |

### 1.2 Clinical Portal, AI Assistant & Governance (`image2.png`, embedded on Slide 13)

| Use-Case ID | Diagram Label | Subsystem / Package | Audit IDs | Current Standalone Equivalent | Alignment / Gap |
| --- | --- | --- | --- | --- | --- |
| `UC-201` | Issue 24h Access Grant Pass | Clinical Telehealth & Patient Data Sharing | `CARE-04`, `CARE-08` | Direct named-doctor grant (`POST /api/grants`, 1–90 days) | 24h access pass (`CARE-08`) pending Gate A |
| `UC-202` | Validate & Redeem Access Grant | Clinical Telehealth & Patient Data Sharing | `CARE-05`, `CARE-08` | `active()` grant check on `/api/doctor/patients*` | Pass redemption (`CARE-08`) pending Gate A; revocation invalidation (`H10`) in `BE-05` / `UI-02` |
| `UC-203` | Review Consented Patient Records | Clinical Telehealth & Patient Data Sharing | `CARE-06`, `CARE-09` | `GET /api/doctor/patients/{id}` | Consolidated clinician summary (`CARE-09`) in `UI-03` |
| `UC-204` | Record Clinical Consultation Note | Clinical Telehealth & Patient Data Sharing | `CARE-07` | `POST /api/doctor/patients/{id}/notes` | Implemented; note-to-record authorization enforced (`BE-05`) |
| `UC-205` | Schedule & Manage Appointments | Clinical Telehealth & Patient Data Sharing | `CARE-02`, `CARE-03` | `GET/POST /api/appointments`, `PATCH /api/appointments/{id}` | Implemented (`BE-05` regression checks) |
| `UC-206` | Query Grounded AI Assistant | RAG-Grounded AI Health Assistant | `AI-01`–`AI-03` | `POST /api/education/chat` (lexical + optional Ollama ranking) | Diagram shows `OpenAI LLM Engine`; standalone keeps local-first boundary pending Gate B (`BE-06`) |
| `UC-207` | Ground Response in EHR Biomarkers | RAG-Grounded AI Health Assistant | `AI-04`, `AI-05` | `use_records=true` matches `lab`/`medicine`/`vital`/`fitness` entries | Raw document RAG (`AI-04`) absent; scope pending Gate B (`BE-06`) |
| `UC-208` | Trigger Emergency Clinical Triage | RAG-Grounded AI Health Assistant | `AI-07` | Regex `CRISIS`, `EMERGENCY`, `REFUSE` routing in `backend/education.py` | Systematic adversarial/clinical safety evaluation needed (`BE-06` / `UI-04`) |
| `UC-209` | Audit Access Logs & Events | System Governance & Security Auditing | `GOV-04` | SQLite `audit` table (`GET /api/access`, `GET /api/admin/audit`) | Replaces external `Audit Event Bus` with immutable-window SQLite table (`BE-08`) |
| `UC-210` | Enforce Role-Based Access Controls | System Governance & Security Auditing | `AUTH-04`, `AUTH-05`, `GOV-03` | `authorization(*roles, verified=...)` + TOTP MFA + `/api/admin/users*` | Implemented (`BE-02`) |

---

## 2. Class Diagram Mapping (`image3.png`, Slide 14 — 21 Classes)

Slide 14 models 21 conceptual domain classes across 6 packages. Because the standalone backend stores encrypted JSON payloads in `entries(id, owner, kind, created, payload)` rather than normalized PostgreSQL tables, **this mapping is conceptual and does not require 21 separate SQLite tables**.

| # | Diagram Class | Package | Current Standalone Representation | Schema / Contract Evolution |
| --- | --- | --- | --- | --- |
| 1 | `User` | 1. Identity & Access Governance | `users` table (`id, email, name, role, password, registration, verified, totp, pending_totp, totp_step, failures, locked`) | Add `email_verified` / verification token table for `AUTH-03` (`BE-02`); keep `verified` for clinician approval. |
| 2 | `Role` | 1. Identity & Access Governance | `users.role` (`patient` \| `doctor` \| `admin`) | Keep single-role column (no multi-role join table needed). |
| 3 | `Profile` | 1. Identity & Access Governance | `entries` (`kind='profile'`) | Add `version` for optimistic concurrency (`H22`) and authoritative weight link (`PRO-03`, `H12`). |
| 4 | `UserConsent` | 1. Identity & Access Governance | Absent (only `grants` + per-request `use_records`) | Add `entries` (`kind='consent_prefs'`) for `allow_ai_analysis`, `allow_doctor_sharing`, `data_retention_days` (`GOV-02`). |
| 5 | `Appointment` | 2. Clinical Portal & Telehealth | `appointments` table + encrypted `payload` | Keep table; preserve unique `doctor_slot` and `patient_slot` indexes. |
| 6 | `PatientAccessGrant` | 2. Clinical Portal & Telehealth | `grants` table (`id, patient, doctor, category, expires, revoked`) | Keep table; `access_token` added only if Gate A approves Option A2 (`CARE-08`). |
| 7 | `DoctorConsultation` | 2. Clinical Portal & Telehealth | `entries` (`kind='note'`) linked to `category` + `record` | Keep `note` entries; optional `chief_complaint`/`follow_up_date` metadata if needed by `BE-05`. |
| 8 | `MedicalDocument` | 3. Diagnostic OCR Lab Pipeline | `entries` (`kind='document'`) + `documents(id, body, state, lease)` | Add `sha256` column/index for owner-scoped deduplication (`DOC-04`, `H05`) and `report_type` (`DOC-11`). |
| 9 | `MedicalReport` | 3. Diagnostic OCR Lab Pipeline | Merged into `document` entry (`pages`, `warnings`, `status`) | Track durable report confirmation status (`queued`, `running`, `failed`, `needs_review`, `partially_confirmed`, `confirmed`). |
| 10 | `ReportExtractionItem` | 3. Diagnostic OCR Lab Pipeline | `document.candidates[]` (no IDs or confirmation link) | Freeze `candidate_id`, `source_page`, `detected`, `confirmed`, `user_corrected`, `status`, `linked_record_id` (`BE-03`). |
| 11 | `HealthMetric` | 4. Longitudinal Health Records | `entries` (`kind='vital' | 'fitness' | 'lab'`) | Unify weight authority (`H12`); keep distinct `vital`/`fitness`/`lab` shapes in `SCHEMA.md`. |
| 12 | `Allergy` | 4. Longitudinal Health Records | `profile.allergies: string[]` | Keep list in `profile` for PoC; exact-match limitation documented (`PRO-07`). |
| 13 | `MedicalCondition` | 4. Longitudinal Health Records | Absent (`PRO-09`) | Add `entries` (`kind='condition'`) with `name`, `diagnosed_date`, `status` (`active`/`resolved`/`remission`), `notes`. |
| 14 | `HealthTimelineEvent` | 4. Longitudinal Health Records | Derived in frontend (`patient.tsx`) | Keep derived timeline; include `condition` and `document` confirmation events (`UI-03`). |
| 15 | `Prescription` | 5. Pharmacy & Medication Adherence | `entries` (`kind='prescription'`) | Link `document` and `candidate_id` when confirmed from OCR (`BE-03`). |
| 16 | `Medication` | 5. Pharmacy & Medication Adherence | `entries` (`kind='medicine'`) | Add `status` (`active|stopped`), `stopped_at`, `dosage_quantity`, `dosage_unit` (`MED-03`, `MED-06`). |
| 17 | `MedicationSchedule` | 5. Pharmacy & Medication Adherence | `medicine.times[]`, `start`, `end` | Keep embedded in `medicine`; support history-preserving edit/stop (`H14`). |
| 18 | `MedicationLog` | 5. Pharmacy & Medication Adherence | `entries` (`kind='dose'`, `kind='dose_event'`) | Keep `dose` + append-only `dose_event`; expose queryable history endpoint (`MED-05`). |
| 19 | `Notification` | 6. AI Assistant & Notifications | Computed `reminders` + `reminder_state` | Add persisted `reminder_delivery` state if Gate C enables SMTP (`H16`). |
| 20 | `ChatSession` | 6. AI Assistant & Notifications | Implicit per-user `chat` entries | Keep single-stream history per user (`GET/DELETE /api/education/chat`) for PoC. |
| 21 | `ChatMessage` | 6. AI Assistant & Notifications | `entries` (`kind='chat'`) | Add `provider_mode`, `sources`, `flag` provenance fields (`BE-06` / `UI-04`). |

---

## 3. Activity Diagrams Reconciliation

### 3.1 Activity Diagram I — Medical Document Ingestion (`image4.png`, Slide 15)

| Slide 15 Activity Node | Current Standalone Behavior | Target Contract (`BE-03`) |
| --- | --- | --- |
| Supported formats: PDF, JPEG, PNG, WEBP | PDF, JPEG, PNG only (`backend/files.py:50`) | Add WEBP (`RIFF....WEBP`) signature & Pillow validation (`DOC-02`). |
| `POST /api/v1/documents/upload` | `POST /api/health/documents` (`202 Accepted`) | Keep `/api/health/documents` (`202`); no `/v1` prefix migration. |
| Format and size valid? -> `400` | `413` (>10 MB), `415` (bad magic bytes), `422` (corrupt/encrypted/>20 pages) | Keep specific `413`/`415`/`422` codes (richer than generic `400`). |
| Compute SHA-256 checksum -> Duplicate check | Absent; identical bytes create new document ID | Compute owner-scoped SHA-256; return `409 {"detail": "This file has already been uploaded.", "existing_id": ...}` duplicate response per `SCHEMA.md` without cross-user leakage (`DOC-04`, `H05`). |
| Store encrypted file on disk (`uploads/{user_id}/{uuid}.{ext}`) | AES-GCM encrypted blob in SQLite `documents.body` | Keep encrypted SQLite blob (`DOC-05`); equivalent security with transactional delete. |
| `PROCESSING_OCR` -> Rasterize PDF 300 DPI (`pdf2image`/Poppler) -> Tesseract | `documents.state='running'` -> PyMuPDF text first, bounded raster fallback -> Tesseract | Keep PyMuPDF + Tesseract (`DOC-07`, `DOC-08`). |
| Update status to `EXTRACTED` / `FAILED` | `document.status = 'needs_review'` or `'failed'` | Keep `needs_review` / `failed` in `SCHEMA.md`. |
| Return `201 Created` or notify via WebSocket | Returns `202` on upload; UI polls `GET /api/health/documents/{id}` | Keep `202` + polling (accepted equivalent). |

### 3.2 Activity Diagram II — Clinical Data Extraction & Verification (`image5.png`, Slide 16)

| Slide 16 Activity Node | Current Standalone Behavior | Target Contract (`BE-03` / `UI-01`) |
| --- | --- | --- |
| `infer_report_type()` (`CBC`, `LIPID_PROFILE`, `BLOOD_GLUCOSE`, `THYROID`) | Only `report` vs `prescription` upload category | Add deterministic panel-type inference with `UNKNOWN` fallback (`DOC-11`). |
| Create `MedicalReport` + `ReportExtractionItem` -> `PENDING_CONFIRMATION` | `document.candidates[]` without IDs; `status='needs_review'` | Assign stable `candidate_id`, `source_page`, `detected` values, `status='needs_review'` (`H06`). |
| Display review screen: Original scan alongside extracted candidate values | Download link only (`patient.tsx:267`) | Add inline browser-safe preview alongside candidate form (`DOC-14`, `UI-01`). |
| Edit candidate -> `confirmed_value`, `user_corrected = True` | Form submits directly to `/api/health/labs` or `/prescriptions`; edits not linked to candidate | Submit confirmation with `candidate_id` + edited values; backend records `detected`, `confirmed`, `user_corrected` (`DOC-12`, `H06`). |
| `POST /api/v1/reports/{id}/confirm` -> `CONFIRMED` + atomic metrics/timeline/audit | Independent `POST /api/health/labs` creates duplicates; document stays `needs_review` | Freeze `POST /api/health/documents/{id}/confirm` transactional, idempotent endpoint (`DOC-13`, `H04`, `H07`). |
| `evaluate_flag()` (`NORMAL`, `LOW`, `HIGH`, `CRITICAL`) | `Within range` / `Above range` / `Below range` / `No reference range available`; `reference_ranges.csv` empty | Keep current 4 statuses; `CRITICAL` deferred under Gate D (`H26`). |
