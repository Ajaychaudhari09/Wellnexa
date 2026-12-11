# Business Rules

- **Appointment Scheduling (`backend/care.py`):** Requires timezone-aware `when`, `now() < slot <= now() + 366*86400`, rounds down to minute, enforces unique `(doctor, slot)` and `(patient, slot)`, blocks `completed` before `slot <= now()`, blocks `approved` after `slot <= now()`.
- **Authoritative Weight & Concurrency (`backend/health.py`):** `profile.weight` is updated atomically when `POST /api/health/metrics` logs `metric="weight"` for `day >= latest_weight_day`; `PUT /api/health/profile` checks optional `version` (`409` on stale write).
- **Medicine Schedules (`backend/health.py`):** Future doses (`day > local_day` or `day == today and time > local_now`) rejected (`422`); `stopped` schedules stop generating future doses/reminders while preserving `dose` and `dose_event` history.
- **Consent Enforcement (`backend/care.py`, `backend/education.py`):** `allow_doctor_sharing=false` blocks new grants (`403`) and hides active grants from clinicians; `allow_ai_analysis=false` blocks `use_records=true` (`403`).
