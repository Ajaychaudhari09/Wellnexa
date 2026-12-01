# WellNexa API & Data Schema Contracts

**Baseline:** `b36dfea` (standalone root)  
**Task:** `PLAN-01`  
**Rule:** Current behavior (`[CURRENT]`) is documented separately from frozen proposed additions/changes (`[PROPOSED]`). Dependent `BE-*` and `UI-*` tasks must implement against these frozen contracts.

---

## 1. Cross-Cutting Protocol Contracts

### 1.1 Identifiers & Timestamps (`H11`)
- **IDs:** 32-character lowercase hex (`uuid4().hex`), except `audit.id` (SQLite `INTEGER PRIMARY KEY`).
- **Instants:** Unix epoch seconds (`int`) for `created`, `slot`/`when`, `expires`, `changed`, `audit.time`, and `confirmed_at`.
- **Date-Only Fields:** ISO-8601 `YYYY-MM-DD` (`day`, `birth`, `start`, `end`, `diagnosed_date`), evaluated in the patient's `profile.timezone` (IANA string, default `Asia/Kolkata`) via `zoneinfo.ZoneInfo` (requires `tzdata` on Windows, `BE-01`).
- **Schedule Times:** Local wall-clock `HH:MM:00` (`tzinfo=None`, `second=0`, `microsecond=0`).
- **Appointment Time Zones (`H11`):** `[CURRENT]` `POST /api/appointments` receives `when` as an ISO-8601 instant; `care.tsx:30` converts device-local input with `new Date(value).toISOString()` before sending, so the backend receives an epoch seconds `slot` in UTC. `care.py:78-83` compares `now()` (server UTC epoch) against `slot` directly — a correct instant comparison across display zones. No timezone bug is established without a concrete reproduction showing an instant compared against the wrong clock. `[PROPOSED]` Keep this single instant-epoch policy: store `slot` as UTC epoch, compare all past/future eligibility with `now()` on the same epoch basis, and render `slot` in `profile.timezone` for display only. Do not add a second "explicit offset or profile timezone" interpretation path.
- **Future-Time Guard (`H31`):** health.py already rejects `data.measured_at.timestamp() > now()` and `data.day > local_day(profile)` (baseline `care.py`/existing `health.py` behavior). `[PROPOSED]` `POST /api/health/medicines/{id}/dose` must additionally reject `data.day == local_day(profile)` when `data.time > local_now(profile).time()` (`422`) — this guard exists only in the interrupted SAFE-01 draft, not in baseline; request regression evidence before treating it as present. Keep instant comparison for `measured_at`; do not replace it with wall-clock-only comparison, which is ambiguous during DST fallback.

### 1.2 Input Validation & Error Responses (`H32`)
All Pydantic request models inherit `Input` (`extra="forbid"`, `allow_inf_nan=False`).

| HTTP Status | Meaning | Response Shape |
| --- | --- | --- |
| `400` | Invalid host / malformed auth or reset token | `{"detail": string}` |
| `401` | Unauthenticated, expired/revoked session, bad credentials, or MFA step needed | `{"detail": string, "mfa_required"?: boolean}` |
| `403` | CSRF/origin check failed, wrong role, unverified clinician, or missing TOTP | `{"detail": string}` |
| `404` | Resource missing or not owned/authorized | `{"detail": string}` |
| `409` | State transition conflict, duplicate slot/email/upload, or stale `profile_version` | `{"detail": string, "existing_id"?: string}` |
| `413` | Payload exceeds `65536` bytes (or `10 MiB + 65536` bytes for document upload) | `{"detail": string}` |
| `415` | Unsupported file magic bytes | `{"detail": string}` |
| `422` | Schema/domain validation failure | `{"detail": string, "fields"?: [{"field": string, "message": string}]}` |
| `429` | Rate limit or queued-document cap (`5`) exceeded | `{"detail": string}` |
| `500` / `503` | Unhandled server error / missing frontend dist build | `{"detail": string}` |

### 1.3 Authentication, CSRF & Authorization (`AUTH-02`, `AUTH-04`, `AUTH-05`)
- **Cookies:** `wn_access` (HS256 JWT, `exp=15m`, `path=/api`, `HttpOnly`, `SameSite=Strict`, `Secure` in production) and `wn_refresh` (opaque token, `7d`, `path=/api/auth`, single-use rotating; reuse revokes entire `sessions` family).
- **CSRF Gate:** All `POST`, `PUT`, `PATCH`, `DELETE` requests require header `X-WellNexa-Request: 1`, `Sec-Fetch-Site != "cross-site"`, and matching `Origin` host (`403`).
- **Role & Verification Matrix:**
  - `patient`: `role == 'patient'` (`[PROPOSED]` `AUTH-03`: unverified patients may read/manage account & resend verification; clinical/document/care writes gated if configured by `BE-02`).
  - `clinician`: `role == 'doctor'` and `totp IS NOT NULL`.
  - `doctor` (verified): `role == 'doctor'`, `verified == 1`, `totp IS NOT NULL`.
  - `admin`: `role == 'admin'` and `totp IS NOT NULL`.

---

## 2. Endpoint Contracts (Current vs. Proposed)

### 2.1 Authentication (`/api/auth`)
- `[CURRENT]` `POST /api/auth/register` (`201`): `{name, email, password, role?, registration?}` -> `{id, name, email, role, verified, mfa, needs_mfa}`.
- `[CURRENT]` `POST /api/auth/login` (`200`): `{email, password, code?}` -> user object or `401 {"mfa_required": true}`.
- `[CURRENT]` `POST /api/auth/refresh` (`200`), `POST /api/auth/logout` (`200`), `GET /api/auth/me` (`200`).
- `[CURRENT]` `POST /api/auth/totp/setup` (`200`), `POST /api/auth/totp/confirm` (`200`).
- `[CURRENT]` `POST /api/auth/forgot` (`200`), `POST /api/auth/reset` (`200`).
- `[PROPOSED]` (`BE-02`, `AUTH-03`):
  - `POST /api/auth/verify-email/request` (`200`): Authenticated patient requests/resends single-use verification token (throttled, e.g., 3/hour; fake/test SMTP transport in tests).
  - `POST /api/auth/verify-email/confirm` (`200`): `{token}` -> marks `email_verified=1` (`400` on invalid/expired/reused token).
  - `public(user)` adds `"email_verified": bool(user["email_verified"])` alongside `"verified"` (clinician approval).

### 2.2 Documents (`/api/health/documents`)
- `[CURRENT]` `POST /api/health/documents` (`202`): `multipart/form-data` (`file`, `category`: `"report" | "prescription"`) -> `{"id": string, "status": "queued"}`.
  - `[PROPOSED]` (`BE-03`, `DOC-02`, `DOC-04`): Accept `image/webp` (`RIFF....WEBP`) in addition to PDF/JPEG/PNG; compute owner-scoped `sha256` before insertion; if duplicate exists for same owner, return `409 {"detail": "This file has already been uploaded.", "existing_id": string}` (definitive duplicate response; `BE-03`/`UI-01` must handle `existing_id`).
- `[CURRENT]` `GET /api/health/documents` (`200`): Lists owner's documents (excludes `pages`, `candidates`).
- `[CURRENT]` `GET /api/health/documents/{id}` (`200`): Full document with `pages`, `candidates`, `warnings`, `status`, `[PROPOSED]` `report_type`.
- `[CURRENT]` `GET /api/health/documents/{id}/download` (`200`): Decrypted bytes (`application/octet-stream` attachment).
  - `[PROPOSED]` (`UI-01`, `DOC-14`): Support `?inline=1` returning safe content-type (`application/pdf`, `image/png`, `image/jpeg`, `image/webp`) with `Content-Disposition: inline` and `X-Content-Type-Options: nosniff` for in-modal preview.
- `[PROPOSED]` (`BE-03`, `DOC-13`, `H04`, `H07`):
  - `POST /api/health/documents/{id}/confirm` (`200`): Transactional, idempotent confirmation (contract in §3.1).
  - `POST /api/health/documents/{id}/retry` (`202`): Re-queues a `failed` document (`409` if not `failed`).

### 2.3 Patient Health (`/api/health`)
- `[CURRENT]` `GET /api/health/workspace` (`200`): Returns `{profile, today, appointments, rows, doses, adherence, reminders, indicators, preventive, nutrition}`.
- `[CURRENT]` `PUT /api/health/profile` (`200`): `[PROPOSED]` (`BE-04`, `H22`) Add optional `version: int` field; if supplied and mismatched with stored `profile.version`, return `409` to prevent stale form overwrites. Server increments `version` on every write.
- `[CURRENT]` `POST /api/health/metrics` (`201`): `{metric, value, day, measured_at?, detail?}` (`BE-04`: when `metric == "weight"`, updates authoritative weight per §3.2).
- `[CURRENT]` `POST /api/health/labs` (`201`), `POST /api/health/prescriptions` (`201`).
- `[CURRENT]` `POST /api/health/medicines` (`201`), `PATCH /api/health/medicines/{id}/stock` (`200`), `POST /api/health/medicines/{id}/dose` (`200`).
- `[PROPOSED]` (`BE-04`, `MED-03`, `MED-05`, `MED-06`):
  - `PATCH /api/health/medicines/{id}` (`200`): Edit `times`/`end`/`threshold`/`dosage_quantity` or `status: "stopped"` while preserving historical `dose` and `dose_event` records.
  - `GET /api/health/medicines/{id}/history` (`200`): Returns paginated/bounded `dose_event` entries for that medicine.
- `[PROPOSED]` (`BE-04`, `PRO-09`):
  - `GET /api/health/conditions` (`200`), `POST /api/health/conditions` (`201`), `PATCH /api/health/conditions/{id}` (`200`): `{name, diagnosed_date?, status: "active"|"resolved"|"remission", notes?}`.
- `[CURRENT]` `GET /api/health/foods` (`200`), `POST /api/health/foods` (`201`), `GET /api/health/meal-plan` (`200`).
- `[PROPOSED]` (`BE-04`, `NUT-05`): `GET /api/health/grocery-list` (`200`), `PUT /api/health/grocery-list` (`200`) to persist generated/checked items.
- `[CURRENT]` `POST /api/health/mood` (`201`), `GET /api/health/journal` (`200`), `POST /api/health/journal` (`201`).
- `[CURRENT]` `POST /api/health/reminders` (`201`), `POST /api/health/reminders/{id}` (`200`), `DELETE /api/health/record/{id}` (`200`).
- `[PROPOSED]` (`BE-05`, `GOV-02`): `GET /api/health/consent` (`200`), `PUT /api/health/consent` (`200`): `{allow_ai_analysis: bool, allow_doctor_sharing: bool, data_retention_days?: int}`.

### 2.4 Care, Sharing & Admin (`/api`)
- `[CURRENT]` `GET /api/doctors`, `GET/POST /api/appointments`, `PATCH /api/appointments/{id}`, `POST /api/appointments/{id}/prescriptions`, `GET /api/doctor/prescriptions`.
- `[CURRENT]` `POST /api/appointments` requires `now() < slot <= now() + 366 * 86400` (no past/now booking, one-year horizon) and enforces unique `(doctor, slot)` and `(patient, slot)` for non-terminal statuses; `slot` is rounded down to the hour. `[CURRENT]` `PATCH /api/appointments/{id}`: rejects `status="completed"` when `slot > now()` (cannot complete before the scheduled time), rejects `status="approved"` when `slot <= now()` (cannot approve a passed time), and enforces valid state transitions (`requested`/`approved`/`scheduled` -> `approved`/`declined`/`cancelled`/`completed` by role). Completing a visit at or after its scheduled time from an eligible state is allowed. Boundary cases: booking `slot == now()` is rejected (elapsed same-day), `slot` exactly one second after `now()` is accepted; completion at `slot <= now()` from `approved`/`scheduled` is accepted, completion at `slot > now()` is rejected. Consultation duration and doctor availability windows are deferred pending product decision.
- `[CURRENT]` `GET/POST /api/grants`, `DELETE /api/grants/{id}`, `GET /api/access`.
- `[CURRENT]` `GET /api/doctor/profile`, `GET /api/doctor/patients`, `GET /api/doctor/patients/{id}`, `POST /api/doctor/patients/{id}/notes`.
- `[CURRENT]` `GET /api/admin/users`, `POST /api/admin/users/{id}/approve`, `PATCH /api/admin/users/{id}/role`, `GET /api/admin/audit`, `GET/POST/DELETE /api/admin/knowledge`.
- `[CONDITIONAL — GATE A]` (`CARE-08`): `POST /api/grants/pass` and `POST /api/doctor/grants/redeem` are **NOT** in scope unless Gate A selects Option A2.

### 2.5 Education, Account & Demo (`/api`)
- `[CURRENT]` `POST/GET/DELETE /api/education/chat`, `GET /api/education/lab/{id}`.
- `[CURRENT]` `GET /api/status`, `GET /api/demo/source`, `POST /api/demo/{role}`, `GET /api/account/export/{format}`, `DELETE /api/account`.

---

## 3. Frozen Domain Contracts

### 3.1 Document Lifecycle, Candidate Provenance & Idempotent Confirmation (`BE-03` / `UI-01`)
1. **Document States:**
   - `queued` -> `running` -> `failed` | `needs_review` -> `partially_confirmed` | `confirmed`.
   - `report_type` (for `type="report"`): `"CBC" | "LIPID_PROFILE" | "BLOOD_GLUCOSE" | "THYROID" | "UNKNOWN"`.
2. **Candidate Shape (`document.candidates[]`):**
   ```json
   {
     "candidate_id": "32-char hex",
     "source_page": 1,
     "kind": "lab | prescription",
     "detected": { "...extracted fields..." },
     "confirmed": { "...user-confirmed fields..." },
     "user_corrected": false,
     "status": "needs_review | confirmed",
     "confirmed_at": 1732980000,
     "linked_record_id": "32-char hex | null"
   }
   ```
3. **Idempotent Confirmation (`POST /api/health/documents/{id}/confirm`):**
   - **Request:**
      ```json
      {
        "idempotency_key": "string (1..64 chars)",
        "items": [
          {
            "candidate_id": "string | null",
            "lab": { "name": "...", "value": 13.1, "unit": "g/dL", "low": 12.0, "high": 15.5, "day": "2026-11-30" }
          },
          {
            "candidate_id": null,
            "prescription": { "medicines": [...], "instructions": "..." }
          }
        ]
      }
      ```
      `items` must be nonempty and bounded (1..50 items). Each item must contain exactly one of `lab` or `prescription` (mutually exclusive — never both); `candidate_id` may be `null` only for manual-add-from-doc entries. The backend must verify owner/document/candidate matching before any write: a `candidate_id` that does not belong to this document and owner is `404`.
   - **Replay order (`H04`):**
      1. Check same-key/different-payload conflict FIRST: if `idempotency_key` is already recorded on this document with a different `items` payload, return `409 {"detail": "Idempotency key reused with a different payload."}` before any replay-success branch.
      2. If `candidate_id` is already `status == "confirmed"` (or `idempotency_key` already recorded on this document with the same payload), **do not** insert a new `lab`/`prescription` entry; return the existing `linked_record_id` and current document state (`200 OK`, outcome `duplicate`).
      3. Otherwise, compare `confirmed` payload against `detected` to compute `user_corrected: bool`, insert `lab` or `prescription` with `document: doc_id` and `candidate_id`, update candidate `status = "confirmed"`, `confirmed_at`, `linked_record_id`.
      4. Changed values submitted for an already-confirmed candidate under a **new** key return `200 OK` with outcome `confirmed` and a NEW `linked_record_id` — the edit is recorded as a separate record, never silently merged into the existing confirmed record. The original confirmed record remains unchanged.
   - Executes in a single `BEGIN IMMEDIATE` SQLite transaction.
   - **Response (`200`):**
     ```json
     {
       "document_id": "string",
       "document_status": "confirmed | partially_confirmed",
       "items": [
         {
           "candidate_id": "string | null",
           "outcome": "confirmed | duplicate",
           "linked_record_id": "32-char hex | null",
           "user_corrected": "boolean | null"
         }
       ]
     }
     ```
     Each item reports whether the candidate was newly confirmed or was already a duplicate (previously confirmed or key reused).
     - Update `document.status` to `"confirmed"` if all extracted candidates are confirmed (or at least one manual item confirmed when `candidates` is empty), else `"partially_confirmed"`.
     - Write one `audit(db, user_id, "confirmed_document", "document")` entry.
   - **Frontend Contract (`UI-01`):** The document review UI must submit candidate values through `POST /api/health/documents/{id}/confirm` (with `candidate_id` and `idempotency_key`), **not** through `POST /api/health/labs` or `POST /api/health/prescriptions` directly. Submitting directly bypasses provenance linkage, candidate status transition, and idempotency, causing duplicate records on retry/reopen (`DOC-13`, `H04`, `H07`). The UI must display the returned `outcome` per item (`confirmed` vs `duplicate`) and render `linked_record_id` as the saved record reference.
   - **Frontend Upload Contract (`UI-01`, `DOC-02`):** The upload dropzone must accept `.webp` (`image/webp`, `RIFF....WEBP`) in addition to PDF/JPEG/PNG, and the maximum-page note must reflect 20 pages for PDFs.

### 3.2 Authoritative Weight & Profile Concurrency (`BE-04` / `UI-03` / `H12` / `H22`)
- **Single Authoritative Current Weight (`H12`):**
  - `profile.weight` is the single authoritative current weight used by `indicators()` (BMI, `calorie_target`) and the Dashboard.
  - Whenever `POST /api/health/metrics` logs `metric == "weight"` with `day >= latest_weight_day` (or no prior weight log exists), the backend **atomically** updates `profile.weight` (creating/updating the `profile` entry and incrementing `profile.version`) in the same transaction.
  - Whenever `PUT /api/health/profile` updates `weight` to a new value, it also appends a `fitness` `weight` entry for `local_day(profile)` so the weight trend chart stays synchronized.
- **Optimistic Concurrency (`H22`):**
  - `profile` carries integer `version` (default `1`). `PUT /api/health/profile` accepts optional `version`; if provided and `version != current_profile.version`, return `409`. Frontend forms (`account.tsx`, `wellness.tsx`) must pass `profile.version` and never clobber fields owned by other forms.

### 3.3 Medicine Schedule, Dose Quantities & History (`BE-04` / `UI-03`)
- `Medicine` schema adds: `dosage_quantity: float = Field(1.0, gt=0, le=100)` and `dosage_unit: Text = "unit"` (defaulting safely for existing records), plus `status: Literal["active", "stopped"] = "active"` and `stopped_at: int | None = None`.
- `record_dose` decrements/reverses `quantity` by `dosage_quantity` (clamped at `>= 0`), preserving `stock_debited` and `stock_cycle` idempotency.
- `PATCH /api/health/medicines/{id}` updates schedule or sets `status="stopped"` without deleting prior `dose` or `dose_event` rows; `stopped` schedules no longer generate future `current_doses` or `reminder` items.

### 3.4 Assistant Provenance & Retrieval Boundary (`BE-06` / `UI-04`)
- `POST /api/education/chat` response and stored `chat` entry freeze:
  ```json
  {
    "id": "string",
    "question": "string",
    "use_records": false,
    "answer": "string",
    "flag": "crisis | emergency | referral | null",
    "provider_mode": "deterministic_extractive | ollama_ranked | safety_refusal | unavailable_fallback",
    "model": "wellnexa-grounded-extractive-v1 | ollama:<tag>:grounded-rank-v1",
    "sources": [ { "title": "...", "url": "...", "publisher": "...", "record"?: "..." } ],
    "disclaimer": "string"
  }
  ```
- **Privacy Boundary:** `local_model.py` (or any future local Ollama integration under Gate B) must **never** receive saved patient records when `use_records == false`, and must **never** transmit PHI to external network hosts.
- **UI Rule (`UI-04`, `AI-06`):** UI must render `provider_mode` truthfully (e.g., *"Deterministic grounded summary"* vs. *"Local model-ranked summary"*), never labeling deterministic templates as generative LLM reasoning.

### 3.5 Reminder Delivery State (`BE-07`)
- In-app `reminders` remain computed in `workspace.reminders`.
- If Gate C enables SMTP dispatch (`REM-09`), add `entries` (`kind='reminder_delivery'`) keyed by `reminder_id` + `channel` with `status: "pending" | "sent" | "failed" | "cancelled"`, `attempts`, `last_error`, and `sent_at` to guarantee idempotent, restart-safe delivery and cancellation on dismiss/revoke/delete.

### 3.6 SQLite Schema Versioning & Migration Obligations (`BE-08`, `H29`)
- Add `schema_migrations(version INTEGER PRIMARY KEY, applied_at INTEGER NOT NULL, description TEXT NOT NULL)` in `store.py`.
- Baseline schema (`b36dfea`) is `version = 1`.
- Additive SQLite changes (`documents.sha256`, `users.email_verified`, `email_verifications` table) must ship as idempotent numbered migrations (`v2`, `v3`, ...) with pre-migration backup guidance and rollback notes in `docs/OPERATIONS.md`.

---

## 4. Frontend / Backend Dependency Matrix

| Frontend Task | Depends On (Backend / Plan) | Frozen Contract Used |
| --- | --- | --- |
| `UI-01` (Report review) | `PLAN-01` (drafting), `BE-03` (final verification) | `§2.2`, `§3.1` (candidate IDs, `confirm`, `retry`, `?inline=1`) |
| `UI-02` (Identity, consent, care) | `BE-02` (`AUTH-03`), `BE-05` (`GOV-02`, Gate A) | `§2.1`, `§2.3`, `§2.4` |
| `UI-03` (Health, meds, wellness) | `BE-04` (`PRO-03/09`, `MED-03/05/06`, `NUT-05`) | `§2.3`, `§3.2`, `§3.3` |
| `UI-04` (Assistant UI) | `BE-06` (Gate B, `provider_mode`, eval) | `§2.5`, `§3.4` |
| `UI-05` (All-portal E2E & a11y) | `BE-01` (Playwright manifest), `UI-04`, `BE-08` | All contracts + `H27` |
