# G1-HEALTH Logic Validation Report

**Agent:** Gemini 1
**Branch:** `agent/gemini-1`
**Baseline:** `7bbd2e5`
**Verification command:** `env -u PYTHONPATH .venv/bin/python -m pytest -v`
**Observed result:** **21 passed, 0 failed, 0 skipped** (10 in `tests/test_logic.py`, 10 in `tests/test_workflows.py`, 1 in `tests/test_environment.py`).

## 1. Reproduced Defects & Fixes

1. **Profile / Fitness Weight Divergence (`PRO-03`, `H12`):**
   - *Reproduced:* Logging `metric="weight"` in `POST /api/health/metrics` did not update `profile.weight`, leaving `indicators().bmi` stale.
   - *Fix:* `POST /api/health/metrics` now atomically updates `profile.weight` (and increments `profile.version`) when `day >= latest_weight_day` or no prior weight log exists. `PUT /api/health/profile` also appends a synchronized `fitness` `weight` entry when `weight` changes.
2. **Profile Optimistic Concurrency (`H22`):**
   - *Reproduced:* `profile` had no `version` field; stale `PUT /api/health/profile` overwrote newer edits silently.
   - *Fix:* Added `version` (starts at `1`, incremented on each write) and `409` conflict rejection when a mismatched `version` is supplied.
3. **Structured Medical Conditions (`PRO-09`):**
   - *Reproduced:* `GET/POST/PATCH /api/health/conditions` were absent (`405`).
   - *Fix:* Added `Condition` / `ConditionUpdate` schemas and `GET/POST/PATCH /api/health/conditions` endpoints with `diagnosed_date <= local_day(profile)` validation, included `"condition"` in `HEALTH`, `SUMMARY`, and `DELETABLE`.
4. **Medicine Lifecycle, Dose Quantities & History (`MED-03`, `MED-05`, `MED-06`):**
   - *Reproduced:* `Medicine` rejected `dosage_quantity`/`dosage_unit`; `PATCH /api/health/medicines/{id}` and `GET /api/health/medicines/{id}/history` were absent.
   - *Fix:* Added `dosage_quantity`, `dosage_unit`, `status`, `stopped_at` to `Medicine`, `MedicineUpdate` schema, `PATCH /api/health/medicines/{id}` (edit/stop preserving `dose` and `dose_event` history), `GET /api/health/medicines/{id}/history`, and `dosage_quantity`-scaled stock debit/reversal in `record_dose`.
5. **Grocery List Persistence (`NUT-05`):**
   - *Reproduced:* `GET/PUT /api/health/grocery-list` were absent.
   - *Fix:* Added `GroceryItem`/`GroceryList` schemas and `GET/PUT /api/health/grocery-list` endpoints.
6. **Patient-Local Birth Date & Linked-Record Cleanup (`PRO-01`, `H08`):**
   - *Fix:* `years()` and `PUT /api/health/profile` now evaluate `birth` against the patient's local date (`local_day(profile)`); `DELETE /api/health/record/{id}` also removes linked clinical `note`s and medicine `reminder_state` entries.
7. **Date/State & Future-Dose Guards (`care.py`, `health.py`):**
   - Verified via `tests/test_logic.py`: naive/past/now/sub-minute-rounded/beyond-1-year appointment rejections, UTC-offset slot conversion, duplicate `(doctor, slot)` and `(patient, slot)` `409` rejections, expired approval (`409`), early completion (`409`), eligible-state completion at/after scheduled time (`200`), future-dose `422` guard, historical-dose `200`, and DST fallback epoch comparison (`America/New_York` 2026-11-01).

## 2. All 55 Assigned Feature IDs

| ID | Feature | Status | Evidence / Notes |
| --- | --- | --- | --- |
| PRO-01 | Date of birth and age | passed | `backend/health.py`, `tests/test_logic.py`, `tests/test_workflows.py` |
| PRO-02 | Height | passed | `backend/schemas.py`, `tests/test_workflows.py` |
| PRO-03 | Shared current weight across modules | passed | Backend sync implemented & tested in `tests/test_logic.py`; UI integration pending Antigravity |
| PRO-04 | BMI and profile-dependent estimates | passed | `tests/test_logic.py`, `tests/test_workflows.py` |
| PRO-05 | Blood-pressure readings | passed | `tests/test_logic.py` |
| PRO-06 | Blood glucose and pulse readings | passed | `tests/test_logic.py` |
| PRO-07 | Allergy list | passed | `tests/test_logic.py`, `tests/test_workflows.py` |
| PRO-08 | Lifestyle and health goals | passed | `tests/test_workflows.py` |
| PRO-09 | Medical conditions and structured medical history | passed | `GET/POST/PATCH /api/health/conditions` in `tests/test_logic.py`; UI pending Antigravity |
| PRO-10 | Chronological health timeline and filters | partial | Backend `workspace.rows` provides records; UI timeline/filters owned by Antigravity |
| MED-01 | Manual and reviewed prescription records | passed | `tests/test_workflows.py` |
| MED-02 | Clinician-authored prescriptions | passed | `tests/test_workflows.py` |
| MED-03 | Medicine schedule lifecycle | passed | `PATCH /api/health/medicines/{id}` stop/edit tested in `tests/test_logic.py`; UI pending Antigravity |
| MED-04 | Taken/skipped/missed dose logging | passed | `tests/test_logic.py`, `tests/test_workflows.py` |
| MED-05 | Medication history and adherence | passed | `GET /api/health/medicines/{id}/history` & 7/30-day adherence tested in `tests/test_logic.py` |
| MED-06 | Stock and dose quantities | passed | `dosage_quantity` debit/reversal tested in `tests/test_logic.py` |
| MED-07 | Low-stock refill detection | passed | `tests/test_workflows.py` |
| NUT-01 | Food selection, quantity, meal and date logging | passed | `tests/test_workflows.py` |
| NUT-02 | Calories and macronutrient totals | passed | `tests/test_workflows.py` |
| NUT-03 | Personal calorie target | passed | `tests/test_workflows.py` |
| NUT-04 | Personalized meal suggestions | passed | `tests/test_logic.py`, `tests/test_workflows.py` (14-item local catalog) |
| NUT-05 | Grocery planning | passed | `GET/PUT /api/health/grocery-list` tested in `tests/test_logic.py`; UI pending Antigravity |
| FIT-01 | Steps | passed | `tests/test_workflows.py` |
| FIT-02 | Exercise type and duration | passed | `backend/health.py`, `backend/schemas.py` |
| FIT-03 | Sleep tracking | passed | `tests/test_logic.py` |
| FIT-04 | Water tracking | passed | `backend/health.py`, `backend/schemas.py` |
| FIT-05 | Weight log and trend | passed | `tests/test_logic.py` |
| FIT-06 | Activity goals and progress | passed | `tests/test_workflows.py` |
| WEL-01 | Private journal and tags | passed | `tests/test_workflows.py` |
| WEL-02 | Mood check-in | passed | `tests/test_workflows.py` |
| WEL-03 | Stress check-in | passed | `tests/test_workflows.py` |
| WEL-04 | Reflective prompts | not-tested | Static UI prompts owned by Antigravity (`frontend/src/wellness.tsx`) |
| WEL-05 | Relaxation exercises | not-tested | Timed UI exercises owned by Antigravity (`frontend/src/wellness.tsx`) |
| WEL-06 | Mood/stress trends | partial | Backend stores mood/stress; 30-day chart UI owned by Antigravity |
| CARE-01 | Verified clinician directory | passed | `tests/test_workflows.py` |
| CARE-02 | Platform and external appointments | passed | `tests/test_logic.py`, `tests/test_workflows.py` |
| CARE-03 | Appointment decisions and cancellation | passed | `tests/test_logic.py` |
| CARE-04 | Scoped sharing with expiry | passed | `tests/test_workflows.py` |
| CARE-05 | Revocation and access validation | passed | `tests/test_workflows.py` |
| CARE-06 | Professional record review | passed | `tests/test_workflows.py` |
| CARE-07 | Clinical notes | passed | `tests/test_logic.py`, `tests/test_workflows.py` |
| CARE-08 | 24-hour access-pass issuance/redemption | missing | Blocked on Gate A (`docs/SCOPE_DECISIONS.md`) |
| CARE-09 | Integrated patient summary for clinician | partial | Backend scoped category reads pass; consolidated summary UI owned by Antigravity |
| REM-01 | Medicine due reminders | passed | `tests/test_workflows.py` |
| REM-02 | Appointment reminders | passed | `tests/test_workflows.py` |
| REM-03 | Checkup reminders | passed | `tests/test_logic.py`, `tests/test_workflows.py` |
| REM-04 | Lab-test reminders | passed | `tests/test_logic.py` |
| REM-05 | Vaccination reminders | passed | `tests/test_logic.py` |
| REM-06 | Refill reminders | passed | `tests/test_workflows.py` |
| REM-07 | Wellness reminders | passed | `tests/test_logic.py` |
| REM-08 | Snooze and dismiss | passed | `tests/test_logic.py`, `tests/test_workflows.py` |
| REM-09 | SMTP refill-alert dispatch | missing | Blocked on Gate C (`docs/SCOPE_DECISIONS.md`) |
| PRE-01 | Selected averages and directional trends | passed | `tests/test_logic.py` |
| PRE-02 | Reference-based flags | partial | Printed & adult ACC/AHA BP flags pass; `data/reference_ranges.csv` intentionally empty pending clinical sign-off (Gate D) |
| PRE-03 | Validated predictive risk calculations | missing | Deferred under Gate D (`docs/SCOPE_DECISIONS.md`); no clinical formulas invented |
