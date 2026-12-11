# AG-CONTRACT-UI Validation Report

**Agent:** Antigravity
**Branch:** `agent/antigravity`
**Baseline:** `7bbd2e5`

## 1. Checks & Observed Results

| Check | Result | Notes |
| --- | --- | --- |
| `npm ci --ignore-scripts --no-audit --no-fund` | Passed | Installed frontend dependencies from `package-lock.json` |
| `npm run typecheck` (`tsc -p tsconfig.json`) | Passed | 0 TypeScript errors after all UI updates |
| `npm run build` (`vite build frontend`) | Failed (environment) | Sandbox runs Node.js `v18.20.4`; `rolldown` requires Node `22.12+` (`styleText` in `node:util`) per `AGENTS.md` |
| Live browser / Playwright E2E | Not run | No browser binary / Node 22+ runtime in sandbox |

## 2. Frontend Integration Changes

1. **Document Upload & Idempotent Review (`frontend/src/patient.tsx` — `UI-01`, `DOC-02`, `DOC-13`, `DOC-14`, `DOC-18`):**
   - Added `.webp` / `image/webp` support to `UploadDialog` file input and helper text (`PDF, JPG, PNG or WEBP · 10 MB and 20 pages maximum`).
   - Updated `DocumentReview` to display `report_type` pill, inline **Preview original** (`?inline=1` in `iframe`/`img`), **Retry extraction** (`POST /api/health/documents/{id}/retry`) for `failed` documents, and idempotent candidate confirmation via `POST /api/health/documents/{id}/confirm` with `idempotency_key` and `outcome` / `linked_record_id` display.
2. **Assistant Provenance (`frontend/src/assistant.tsx` — `UI-04`, `AI-06`):**
   - Replaced static `"AI-generated"` badge with truthful `provider_mode` labels (`Deterministic grounded summary`, `Local model-ranked summary`, `Safety guidance`, `No approved source match`).
3. **Profile Optimistic Concurrency (`frontend/src/account.tsx` — `H22`):**
   - `PatientSettings` now includes `profile.version` when submitting `PUT /api/health/profile`.
4. **Grocery List Persistence (`frontend/src/wellness.tsx` — `NUT-05`):**
   - `Nutrition` loads saved groceries from `GET /api/health/grocery-list` and persists generated items and checkbox toggles via `PUT /api/health/grocery-list`.
5. **Area Feedback (`frontend/src/feedback.tsx`):**
   - Inspected existing implementation: mouse/touch drawing, keyboard section selector (`Choose section` / `Use section`), SVG viewport preview, clipboard/download, Escape/resize/scroll cancel, and privacy notice (`No screenshot, page text, form values, patient records, cookies or tokens were collected.`) are present; browser verification pending.

## 3. Assigned Dashboard Items (`DASH-01`–`DASH-06`)

| ID | Feature | Status | Evidence / Notes |
| --- | --- | --- | --- |
| DASH-01 | Medical/vital overview | partial | Implemented in `frontend/src/patient.tsx`, typecheck passed; browser E2E not run |
| DASH-02 | Medication overview | partial | Implemented in `frontend/src/patient.tsx`, typecheck passed; browser E2E not run |
| DASH-03 | Nutrition overview | partial | Implemented in `frontend/src/patient.tsx` & `wellness.tsx`, typecheck passed; browser E2E not run |
| DASH-04 | Lifestyle/activity overview | partial | Implemented in `frontend/src/patient.tsx`, typecheck passed; browser E2E not run |
| DASH-05 | Wellness overview | partial | Implemented in `frontend/src/patient.tsx`, typecheck passed; browser E2E not run |
| DASH-06 | Appointment overview | partial | Implemented in `frontend/src/patient.tsx`, typecheck passed; browser E2E not run |
