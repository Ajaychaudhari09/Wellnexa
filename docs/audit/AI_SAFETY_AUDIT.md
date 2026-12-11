# AI Safety Audit

- **Read-Only Architecture:** `backend/education.py` and `backend/local_model.py` have zero database write tools for appointments, prescriptions, or labs.
- **Safety Refusals:** `CRISIS`, `EMERGENCY`, and `REFUSE` regex gates return `provider_mode="safety_refusal"` with emergency/referral guidance (`EDU-02`, `EDU-03`, `EDU-04`).
- **Privacy Boundary:** `local_model.rank()` is never invoked when `use_records=true` (`test_local_model_never_receives_records_when_use_records_true`), and `allow_ai_analysis=false` blocks `use_records=true` (`403`).
- **Pending Gate B:** Full conversational LLM and raw-document vector RAG remain deferred per `docs/SCOPE_DECISIONS.md`.
