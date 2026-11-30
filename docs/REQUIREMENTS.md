# Proposal implementation and verification

The uploaded archive contains Markdown requirements, with no PDF or application source. The implementation follows its functional requirements and adds clinician appointment decisions and clinician-authored prescriptions as requested.

| Requirement group | Working path | Verification |
| --- | --- | --- |
| FR-AUTH | Registration, login, five-attempt lockout, rotating sessions, logout, reset links and TOTP. Clinical and administrator actions require TOTP. | Automated account workflow and cross-role checks |
| FR-PROF | Profile and allergy list, adult BMI, timestamped vital readings, timeline filters | Automated profile and measurement workflow |
| FR-REP | File validation, durable OCR queue, review before confirmation, printed or reviewed ranges, trends, explanation, transactional deletion | Clean PDF, PNG and scanned PDF fixtures, cross-user denial |
| FR-MED | Manual, OCR-reviewed and clinician-authored prescriptions, dose and stock logs, adherence, refill alerts and exact allergy matches | Patient to clinician workflow, repeat-dose stock check and refill test |
| FR-NUT | Food quantities and meals, daily totals, adult calorie estimate and manual override, diet-filtered meal plan and grocery list | Automated calorie and ingredient checks. Optional image recognition is excluded |
| FR-FIT | Steps, exercise, sleep, water and weight, goals and weekly plots | Automated record and aggregation checks |
| FR-MIND | Journal, tags, mood and stress, 30-day trends, reflection prompts, timed exercises and phrase-triggered crisis guidance | Automated journal logging and assistant safety checks |
| FR-PREV | BMI, adult blood pressure thresholds, 30-day averages, reviewed range flags and sustained directional change | Deterministic rules with reasons, integration checks for BMI and lab ranges |
| FR-DOC | Verification, category grants, grant expiry and revocation, access log, clinical notes | Separate-role integration test covering revocation and expiry |
| FR-REM | Verified and external booking, appointment decisions, in-app reminders, one 15-minute snooze and dismissal | Appointment transition, alert and snooze tests |
| FR-AI | Education from curated sources with citations, opt-in matching of own records, referral and emergency routing, history clearing | Grounding, record opt-in and referral test |
| FR-DASH | Quick actions, next appointment, medicine schedule, key vitals, nutrition, weekly activity and mood | Browser dashboard and route checks |
| FR-ADM | Verification and eligible roles, knowledge curation, metadata audit, 180-day retention | Verification, curation and immutable audit tests |
| FR-DATA | JSON with originals, readable PDF, immediate deletion and audited anonymization | JSON/PDF export, cascading removal and session revocation tests |

## Implementation choices and open validation

- The single-host implementation uses SQLite. It includes a local Compose configuration and a worker thread that delegates OCR decoding to a bounded child process. The proposed PostgreSQL, Alembic, Redis and separate worker deployment stack is absent. SQLite uses schema initialization rather than versioned migrations. The SQLite file and state keys require independent backup handling.
- The assistant defaults to deterministic lexical retrieval and extractive responses. Optional Ollama ranking at loopback can reorder approved public summaries, with output constrained to retrieved IDs. A hosted provider and embedding index are absent. The model has no tool access and receives no saved patient records. Safety checks are phrase-based and require clinical evaluation. Nutrition values use a small local catalog based on typical USDA entries. Meal plans are general wellness suggestions with ingredient-matching limitations.
- Approved clinical reference ranges start empty. A clinician must approve ranges before populating the reference file. The app supports patient-confirmed printed ranges and displays when a range is unavailable.
- OCR supports an optional installed Hindi language pack through configuration. The current interface is English. Browser push and reminder email are optional proposal features and are absent.
- Admin access to clinical contents is excluded. Account export PDF includes structured content and OCR text. JSON also carries original binary files as base64.
- Professional verification in this bundle is a manual operator decision. Any deployment for real health information requires a clinical review, an independent security assessment and operational validation. Production SMTP, TLS termination, deployment backup recovery, full WCAG conformance, load targets and the proposal’s complete clinical and AI evaluation suites have not been verified.
