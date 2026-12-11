# WellNexa Scope Decisions & Conflict Resolution

**Baseline:** `b36dfea` (standalone root)  
**Task:** `PLAN-01`  
**Status:** Proposed for Codex review & product-owner sign-off  

> [!IMPORTANT]
> **Audit Completion Context:** `docs/FEATURE_AUDIT.md` counts **70 Implemented-path (`I`), 20 Partial (`P`), and 10 Missing (`M`)** items across 100 functional acceptance items. **70 `I` items is 70% implementation-path presence, NOT 70% production completion.** All 70 `I` items still require regression/browser/security acceptance evidence, and 30 `P`/`M` items plus 30 of 32 supporting requirements (`H01`–`H32`) and all 8 non-functional categories (`NF-01`–`NF-08`) remain incomplete.

---

## 1. Architecture & Stack Reconciliation

The supplied proposal (`WellNexa_AI_Project_Proposal_Updated.pdf`, p. 6) frames its technology table as *"Suggested Technology"*, whereas the enlarged diagram deck (`WellNexa_AI_Diagrams_Enlarged.pptx`, s6 and s11) depicts a specific Next.js 14 / PostgreSQL / Alembic / Poppler / OpenAI SDK / pgvector architecture. The actual standalone repository implements a **React 19 + TypeScript + Vite / FastAPI / SQLite (AES-GCM encrypted JSON payloads) / PyMuPDF + Tesseract / deterministic lexical retrieval (+ optional loopback Ollama ranking)** stack.

| Layer | Slide Deck (s6 / s11) | Current Standalone Implementation | Decision | Rationale |
| --- | --- | --- | --- | --- |
| Frontend | Next.js 14, React 18, Node.js | React 19, TypeScript, Vite (`frontend/src/`) | **Keep standalone** | Single-origin SPA served by FastAPI (`frontend/dist/`); no SSR requirement in current PoC. |
| Backend API | Python, FastAPI, Uvicorn | Python, FastAPI, Uvicorn (`backend/main.py`) | **Keep standalone** | Matches proposal and deck. |
| Database & Storage | PostgreSQL, SQLAlchemy, Alembic; disk file paths (`uploads/{user_id}/{uuid}.{ext}`) | SQLite (`wellnexa.db`) with AES-GCM encrypted JSON payloads (`entries`) and encrypted file blobs (`documents.body`) | **Keep standalone + add schema versioning** | Self-contained local deployment with transactional writes; `BE-08` (`H29`) must add explicit SQLite schema versioning and migration/rollback policy. Do not migrate to PostgreSQL merely to match slides. |
| PDF / Image Rasterization | `pdf2image` + Poppler (300 DPI) | PyMuPDF (`fitz`) bounded rasterization + Pillow + Tesseract (`backend/ocr_worker.py`) | **Keep standalone** | PyMuPDF avoids external Poppler binary dependency on Windows; still requires Tesseract 5 for scanned images/PDFs (`DOC-08`, `BE-01`). |
| AI / Retrieval | OpenAI SDK, LLM/RAG, `pgvector` | Deterministic lexical retrieval (`backend/education.py`) + optional loopback Ollama ranking (`backend/local_model.py`) | **Keep local-first boundary; product decision pending** | Preserves zero-external-PHI-leakage default. See Section 2 (Pending Product Decisions). |
| Ingestion Response | `POST /api/v1/documents/upload` → `201` / WebSocket | `POST /api/health/documents` → `202` + client polling (`GET /api/health/documents/{id}`) | **Keep `202` + polling** | Equivalent async contract; avoids WebSocket complexity on single-process SQLite. Document in `DIAGRAM_ALIGNMENT.md`. |

---

## 2. Explicit Product Decision Gates

The following product semantics cannot be silently decided by engineering. Dependent implementation tasks must wait for explicit user/coordinator sign-off or mark dependent acceptance pending.

### Gate A: Access-Pass Redemption (`CARE-08`) vs. Direct Named-Doctor Grants (`CARE-04`)
- **Source Promise:** PPT s13 (`UC-201`: Issue 24h Access Grant Pass; `UC-202`: Validate & Redeem Access Grant) and s14 (`PatientAccessGrant.access_token`) depict a 24-hour tokenized access pass issued by a patient and redeemed by a clinician.
- **Current Implementation:** `backend/care.py` (`POST /api/grants`) binds category grants directly to a verified `doctor` ID for `1–90` days (UI default 14 days). No `access_token` generation or redemption route exists.
- **Proposed Options:**
  1. **Option A1 (Recommended for PoC):** Retain direct named-doctor grants (`CARE-04`) as the primary sharing mechanism and **defer** 24-hour anonymous/token pass redemption (`CARE-08`) to post-PoC or mark as an approved scope deviation.
  2. **Option A2:** Add `POST /api/grants/pass` (24-hour random secret hashed at rest, intended-recipient or single-use redemption, revoke, audit) alongside direct grants in `BE-05` / `UI-02`.
- **Status:** **PENDING USER DECISION.** `BE-05` and `UI-02` must not implement pass issuance/redemption unless Option A2 is approved.

### Gate B: LLM / RAG & Data-Sharing Scope (`AI-03`, `AI-04`, `DOC-16`)
- **Source Promise:** PDF p. 2, 4, 6 and PPT s13 (`UC-206`, `UC-207`) describe a conversational LLM + RAG assistant grounded in approved health sources and authorized user documents.
- **Current Implementation:** `backend/education.py` performs deterministic lexical token overlap over `knowledge` (5 starter summaries + admin-approved entries) and, when `use_records=true`, matches structured `lab`, `medicine`, `vital`, and `fitness` entries in `entries`. `backend/local_model.py` optionally calls local Ollama (`127.0.0.1:11434`) **only** to re-rank public knowledge IDs when `use_records=false`. No generative LLM synthesis or raw uploaded-document chunking/RAG exists. `GET /api/education/lab/{id}` uses fixed templates (`EXPLANATIONS`).
- **Proposed Options:**
  1. **Option B1 (Recommended for PoC):** Keep deterministic extractive responses as the guaranteed baseline, optionally allow local Ollama **grounded synthesis/ranking** strictly over already-retrieved public snippets (no PHI sent externally), and limit record context to structured confirmed records under explicit per-question `use_records` opt-in. Explicitly label provider mode (`deterministic_extractive` vs `ollama_ranked`). Defer raw-document chunking/vector RAG (`AI-04`) or implement lightweight owner-scoped chunk search over `document.pages` only if approved.
  2. **Option B2:** Implement full local-only RAG over confirmed/extracted document pages + local Ollama generation (requires local Ollama availability and formal prompt-injection/hallucination evaluation in `BE-06`).
- **Status:** **PENDING USER DECISION.** No external cloud LLM API may be introduced without explicit privacy/consent approval.

### Gate C: Notification Delivery Channel (`REM-09`, `H15`, `H16`)
- **Source Promise:** PPT s12 (`UC-111` → `SMTP Alert Service <<External System>>`) depicts outbound SMTP dispatch for low-stock refill alerts.
- **Current Implementation:** `backend/health.py` computes in-app reminders (`medicine`, `refill`, `appointment`, `checkup`, `lab`, `vaccination`, `wellness`) polled while the UI is open. SMTP in `backend/auth.py` is used solely for password reset (`POST /api/auth/forgot`), with no delivery queue, retry, or reminder opt-in.
- **Proposed Options:**
  1. **Option C1 (Recommended for PoC):** Keep in-app reminders as the primary channel, add persisted delivery/acknowledgment state (`H16`) and explicit user notification preferences, and implement **optional** SMTP refill/appointment alert dispatch (`BE-07`) guarded by user opt-in and `WELLNEXA_SMTP_HOST` configuration (tested via fake transport, never sending real mail in tests).
  2. **Option C2:** Defer outbound SMTP reminder dispatch (`REM-09`) to production deployment and keep all reminders in-app only.
- **Status:** **PENDING USER DECISION.**

### Gate D: Predictive Risk Scoring & Clinical Reference Ranges (`PRE-03`, `DOC-15`, `H26`)
- **Source Promise:** PDF p. 4 lists *"Predictive Analytics: Health trend analysis and appropriate validated risk calculations"*. PPT s16 lists `NORMAL, LOW, HIGH, CRITICAL` flags.
- **Current Implementation:** `backend/health.py` implements 30-day means, a 3-point >10% directional change rule, adult BP thresholds (`130/80 mmHg`), and `Within range` / `Above range` / `Below range` / `No reference range available`. `data/reference_ranges.csv` is intentionally empty (requires `reviewer`, `review_date`, `source`). No validated clinical risk-score model exists.
- **Decision:** **DEFER `PRE-03` (Validated predictive risk calculations) and `CRITICAL` cutoff thresholds** unless a qualified clinical reviewer supplies and signs off on cited reference ranges (`data/reference_ranges.csv`) and a validated scoring protocol. Coding agents **must not** invent clinical thresholds or risk formulas (`AGENTS.md`, `H26`).
- **Status:** **PENDING USER DECISION (defer `PRE-03` and `CRITICAL` cutoff thresholds unless a qualified clinical reviewer supplies and signs off on cited reference ranges and a validated scoring protocol).** Coding agents **must not** invent clinical thresholds or risk formulas (`AGENTS.md`, `H26`) regardless of this choice.

---

## 3. Master Scope Decision Table

| Audit / Conflict ID | Source Promise | Current Implementation | Proposal (Keep / Change / Defer) | Acceptance Criterion | Owner |
| --- | --- | --- | --- | --- | --- |
| Architecture (`s6/s11`) | Next.js 14, PostgreSQL, Alembic, Poppler, OpenAI/pgvector | React 19/Vite, FastAPI, SQLite encrypted JSON, PyMuPDF/Tesseract, lexical + optional Ollama | **Keep** standalone stack; add SQLite versioning (`BE-08`) | Documented in `SCHEMA.md` & `DIAGRAM_ALIGNMENT.md`; no stack migration | `PLAN-01` / `BE-08` |
| `s12` / `s13` Diagram Swap | s12 titled AI/Clinical, s13 titled Patient/OCR | Images embedded on opposite slides | **Document** swap in `DIAGRAM_ALIGNMENT.md`; do not edit original PPTX | Mapping table traces UC-101–113 and UC-201–210 to actual images | `PLAN-01` / `ACADEMIC-01` |
| Team Identity (`PDF p10` vs `PPT s1`) | PDF p10 lists `NP` for `MCA26A10`; PPT s1 names `Ajay Chaudhari` and mentor `Namrata Panjwani` | Original PDF/PPTX untouched | **Pending user confirmation** of addendum wording before any academic doc edit | Confirmed identity recorded in `ACADEMIC-01` without altering read-only originals | `PLAN-01` / `ACADEMIC-01` |
| `AUTH-03` | Email account verification (`UC-101` + SMTP) | Not implemented | **Implement** verification token, resend, expiry, and unverified-patient restrictions | Positive/negative verification, expiry/replay/resend tests pass (`BE-02` / `UI-02`) | `BE-02` / `UI-02` |
| `DOC-02` | WEBP upload support (`s15`) | PDF, JPEG, PNG only | **Change (Implement)** WEBP signature (`RIFF....WEBP`) + Pillow decode validation | Valid WEBP accepted; spoofed/oversized rejected (`BE-03` / `UI-01`) | `BE-03` / `UI-01` |
| `DOC-04`, `H05` | SHA-256 deduplication (`s15`) | Identical bytes create new document IDs | **Change (Implement)** owner-scoped SHA-256 digest check | Duplicate upload for same owner returns `409 {"detail": "This file has already been uploaded.", "existing_id": ...}` without cross-user leak | `BE-03` |
| `DOC-11` | Clinical report type inference (`CBC`, `LIPID_PROFILE`, `BLOOD_GLUCOSE`, `THYROID`) | Only `report` vs `prescription` category | **Change (Implement)** rule-based panel inference with explicit `UNKNOWN` fallback | Supported panels inferred deterministically; unknown never guessed | `BE-03` |
| `DOC-12`, `DOC-13`, `H04`, `H06`, `H07` | Candidate IDs, detected vs confirmed provenance, `user_corrected`, atomic `CONFIRMED` state | Independent lab/rx POSTs; document stays `needs_review`; repeats duplicate | **Change (Implement)** durable candidate IDs, provenance fields, and idempotent confirmation transaction | Reopen/retry never duplicates; document moves to `confirmed`/`partially_confirmed` | `BE-03` / `UI-01` |
| `DOC-14` | Original scan alongside extracted values (`s16`) | Download link only | **Change (Implement)** inline browser-safe preview (PDF/image) + retain download | Side-by-side preview verified in browser (`UI-01`) | `UI-01` |
| `PRO-03`, `H12`, `H22` | Single shared weight across profile, BMI, fitness, dashboard | Profile weight and fitness weight diverge | **Change (Implement)** authoritative weight rule + `profile_version` optimistic lock | Logging weight updates authoritative weight per contract; stale profile PUT returns `409` | `BE-04` / `UI-03` |
| `PRO-09` | Structured `MedicalCondition` history (`s7`, `s14`) | Absent | **Change (Implement)** structured condition CRUD (`active`/`resolved`/`remission`) | Conditions persist, export, and appear in timeline/care summary | `BE-04` / `UI-03` |
| `MED-03`, `MED-05`, `MED-06`, `H13`, `H14` | History-preserving schedule edit/stop, `dosage_quantity`, per-dose history | Create/delete only; 1-unit decrement; limited history | **Change (Implement)** schedule stop/edit, `dosage_quantity`, queryable `dose_event` history | Stock math, reversals, and history verified (`BE-04` / `UI-03`) | `BE-04` / `UI-03` |
| `NUT-05` | Grocery planning (`PDF p3`) | Component-local checkboxes lost on reload | **Change (Implement)** persisted grocery list state | Checked/generated items survive reload (`BE-04` / `UI-03`) | `BE-04` / `UI-03` |
| `CARE-08` | 24h access pass (`UC-201/202`) | Direct named-doctor grants (`1–90` days) | **Pending Gate A** | Implement only if Gate A chooses Option A2; otherwise document deviation | `BE-05` / `UI-02` |
| `GOV-02` | Persistent `UserConsent` preferences & `retention_days` (`UC-104`, `s14`) | Grants + per-request `use_records` flag; fixed 180d audit retention | **Change (Implement)** persistent user privacy/retention preferences | Preferences persist, govern AI/sharing defaults, and appear in `UI-02` | `BE-05` / `UI-02` |
| `AI-03`, `AI-04`, `AI-06`, `AI-07` | Conversational LLM + RAG over authorized docs; honest AI labeling; safety | Lexical retrieval + optional Ollama ranking of public snippets; universal AI label | **Pending Gate B**; **Change** honest `provider_mode` labeling & safety eval set | No false LLM claims; owner/consent filters enforced before retrieval (`BE-06` / `UI-04`) | `BE-06` / `UI-04` |
| `REM-09`, `H15`, `H16` | Outbound SMTP refill alerts (`UC-111`) | In-app polling only | **Pending Gate C** | Fake-transport delivery/retry/cancel tests pass if enabled (`BE-07`) | `BE-07` |
| `PRE-03`, `H26` | Validated predictive risk calculations | 30-day averages & 3-point trend only | **Defer** (Gate D) | Do not invent clinical risk models or cutoffs | `PLAN-01` |
| `FUT-01`–`FUT-11` | Food CV, wearables, voice, multi-language UI, telemedicine, hospital/pharmacy/insurance, caregiver, IoT, advanced analytics | Excluded from PoC | **Defer** | Must not enter Semester-I PoC implementation | Out of scope |

---

## 4. Semester-I PoC Boundary

Per `WellNexa_AI_Project_Proposal_Updated.pdf` (p. 7–9), Semester-I delivers the problem definition, SRS, design models, UI/UX prototype, AI/OCR feasibility PoC, and testing/delivery evidence. Production clinical deployment, external EHR/hospital/pharmacy/insurance integrations, wearables, voice, and non-reviewed clinical reference thresholds (`FUT-01`–`FUT-11`, `PRE-03`) are explicitly out of scope for the current PoC.
