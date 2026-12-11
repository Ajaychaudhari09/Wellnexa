# Feature ownership and counts

Source: docs/FEATURE_AUDIT.md, baseline b36dfea, audited 2026-11-30. This is not a new assessment of today's working drafts. Original proposal: **10 core modules**. Audit decomposition: **100 functional acceptance items: 70 implemented paths, 20 partial, 10 missing**. Implemented path does not mean production-ready or independently verified. The proposed 48-module expansion is not the count of existing implemented modules.

Also tracked separately: 32 supporting requirements, 8 non-functional categories and 11 academic deliverables. Optional/future work and unresolved product decisions do not become automatic implementation scope.

Each functional item has exactly one feature lead below; Antigravity owns its frontend and Gemini 2 reviews security without taking over other agents' files. OpenCode owns setup/test infrastructure for all items and has no extra functional count. File ownership in TASKS.md governs edits, not the lead column. Request companion changes from the file owner through Codex.

| Feature lead | Count | Coverage |
| --- | --- | --- |
| Gemini 1 | 55 | Profile, medicines, nutrition, fitness, wellness, care, reminders, prevention |
| Gemini 2 | 14 | Identity and governance |
| Gemini 3 | 25 | Documents/OCR and assistant/education |
| Antigravity | 6 | Dashboard; also UI integration across all 100 |
| OpenCode | Shared infrastructure | Setup, dependencies, tests, orchestration for all 100 |

## Complete allocation

| ID | Feature acceptance item | Audit state (I/P/M) | Feature lead |
| --- | --- | --- | --- |
| AUTH-01 | Patient registration | I | Gemini 2 |
| AUTH-02 | JWT login, logout and session refresh | I | Gemini 2 |
| AUTH-03 | Email account verification | M | Gemini 2 |
| AUTH-04 | Patient/doctor/admin role enforcement | I | Gemini 2 |
| AUTH-05 | Clinician verification and clinical MFA | I | Gemini 2 |
| AUTH-06 | Password recovery and reset | I | Gemini 2 |
| AUTH-07 | Account security controls | I | Gemini 2 |
| PRO-01 | Date of birth and age | I | Gemini 1 |
| PRO-02 | Height | I | Gemini 1 |
| PRO-03 | Shared current weight across modules | P | Gemini 1 |
| PRO-04 | BMI and profile-dependent estimates | P | Gemini 1 |
| PRO-05 | Blood-pressure readings | I | Gemini 1 |
| PRO-06 | Blood glucose and pulse readings | I | Gemini 1 |
| PRO-07 | Allergy list | I | Gemini 1 |
| PRO-08 | Lifestyle and health goals | I | Gemini 1 |
| PRO-09 | Medical conditions and structured medical history | M | Gemini 1 |
| PRO-10 | Chronological health timeline and filters | I | Gemini 1 |
| DOC-01 | PDF/JPEG/PNG upload | I | Gemini 3 |
| DOC-02 | WEBP upload support | M | Gemini 3 |
| DOC-03 | File size, signature, page and decoder validation | I | Gemini 3 |
| DOC-04 | SHA-256 deduplication policy | M | Gemini 3 |
| DOC-05 | Encrypted, owner-scoped originals | I | Gemini 3 |
| DOC-06 | Durable queue, lease and extraction outcome | I | Gemini 3 |
| DOC-07 | Text extraction from digital PDFs | I | Gemini 3 |
| DOC-08 | Scanned image/PDF OCR | P | Gemini 3 |
| DOC-09 | Lab name/value/unit/range extraction | P | Gemini 3 |
| DOC-10 | Prescription drug/dose/frequency/duration extraction | P | Gemini 3 |
| DOC-11 | Clinical report type inference | M | Gemini 3 |
| DOC-12 | Human correction with saved provenance | P | Gemini 3 |
| DOC-13 | Persisted confirmation and duplicate-safe completion | P | Gemini 3 |
| DOC-14 | Original scan alongside extracted values | M | Gemini 3 |
| DOC-15 | Applicable reference ranges and severity flags | P | Gemini 3 |
| DOC-16 | Plain-language report explanation | P | Gemini 3 |
| DOC-17 | Previous-result comparison and trend chart | I | Gemini 3 |
| DOC-18 | Failed extraction feedback/manual entry | I | Gemini 3 |
| MED-01 | Manual and reviewed prescription records | I | Gemini 1 |
| MED-02 | Clinician-authored prescriptions | I | Gemini 1 |
| MED-03 | Medicine schedule lifecycle | P | Gemini 1 |
| MED-04 | Taken/skipped/missed dose logging | I | Gemini 1 |
| MED-05 | Medication history and adherence | P | Gemini 1 |
| MED-06 | Stock and dose quantities | P | Gemini 1 |
| MED-07 | Low-stock refill detection | I | Gemini 1 |
| NUT-01 | Food selection, quantity, meal and date logging | I | Gemini 1 |
| NUT-02 | Calories and macronutrient totals | I | Gemini 1 |
| NUT-03 | Personal calorie target | I | Gemini 1 |
| NUT-04 | Personalized meal suggestions | P | Gemini 1 |
| NUT-05 | Grocery planning | P | Gemini 1 |
| FIT-01 | Steps | I | Gemini 1 |
| FIT-02 | Exercise type and duration | I | Gemini 1 |
| FIT-03 | Sleep tracking | I | Gemini 1 |
| FIT-04 | Water tracking | I | Gemini 1 |
| FIT-05 | Weight log and trend | I | Gemini 1 |
| FIT-06 | Activity goals and progress | I | Gemini 1 |
| WEL-01 | Private journal and tags | I | Gemini 1 |
| WEL-02 | Mood check-in | I | Gemini 1 |
| WEL-03 | Stress check-in | I | Gemini 1 |
| WEL-04 | Reflective prompts | I | Gemini 1 |
| WEL-05 | Relaxation exercises | I | Gemini 1 |
| WEL-06 | Mood/stress trends | I | Gemini 1 |
| CARE-01 | Verified clinician directory | I | Gemini 1 |
| CARE-02 | Platform and external appointments | I | Gemini 1 |
| CARE-03 | Appointment decisions and cancellation | I | Gemini 1 |
| CARE-04 | Scoped sharing with expiry | I | Gemini 1 |
| CARE-05 | Revocation and access validation | I | Gemini 1 |
| CARE-06 | Professional record review | I | Gemini 1 |
| CARE-07 | Clinical notes | I | Gemini 1 |
| CARE-08 | 24-hour access-pass issuance/redemption | M | Gemini 1 |
| CARE-09 | Integrated patient summary for clinician | P | Gemini 1 |
| AI-01 | Grounded public health education | I | Gemini 3 |
| AI-02 | Source citations and source administration | I | Gemini 3 |
| AI-03 | LLM-powered conversation | P | Gemini 3 |
| AI-04 | RAG over authorized uploaded documents | M | Gemini 3 |
| AI-05 | Opt-in questions over saved records | I | Gemini 3 |
| AI-06 | AI labeling and limitations | P | Gemini 3 |
| AI-07 | Clinical refusal and emergency/crisis handling | P | Gemini 3 |
| REM-01 | Medicine due reminders | I | Gemini 1 |
| REM-02 | Appointment reminders | I | Gemini 1 |
| REM-03 | Checkup reminders | I | Gemini 1 |
| REM-04 | Lab-test reminders | I | Gemini 1 |
| REM-05 | Vaccination reminders | I | Gemini 1 |
| REM-06 | Refill reminders | I | Gemini 1 |
| REM-07 | Wellness reminders | I | Gemini 1 |
| REM-08 | Snooze and dismiss | I | Gemini 1 |
| REM-09 | SMTP refill-alert dispatch | M | Gemini 1 |
| DASH-01 | Medical/vital overview | I | Antigravity |
| DASH-02 | Medication overview | I | Antigravity |
| DASH-03 | Nutrition overview | I | Antigravity |
| DASH-04 | Lifestyle/activity overview | I | Antigravity |
| DASH-05 | Wellness overview | I | Antigravity |
| DASH-06 | Appointment overview | I | Antigravity |
| PRE-01 | Selected averages and directional trends | I | Gemini 1 |
| PRE-02 | Reference-based flags | P | Gemini 1 |
| PRE-03 | Validated predictive risk calculations | M | Gemini 1 |
| GOV-01 | Patient control of sharing and AI use | I | Gemini 2 |
| GOV-02 | Persistent consent preferences and retention choice | P | Gemini 2 |
| GOV-03 | Admin account/role management | I | Gemini 2 |
| GOV-04 | Sensitive-action audit and patient access history | I | Gemini 2 |
| GOV-05 | Encrypted record/document storage | I | Gemini 2 |
| GOV-06 | JSON/PDF account export | I | Gemini 2 |
| GOV-07 | Account deletion and audit anonymization | I | Gemini 2 |

Update completion only from reviewed test evidence. Each agent reports feature IDs and unresolved gaps in its own HANDOFF.md; Codex reconciles status centrally.
