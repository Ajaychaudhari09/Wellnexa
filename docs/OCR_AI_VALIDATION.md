# G3-OCR-AI OCR & AI Validation Report

**Agent:** Gemini 3
**Branch:** `agent/gemini-3`
**Baseline:** `7bbd2e5`
**Verification command:** `env -u PYTHONPATH .venv/bin/python -m pytest tests/test_documents.py tests/test_education.py tests/test_workflows.py tests/test_environment.py -v`
**Observed result:** **22 passed, 0 failed, 0 skipped** (5 in `tests/test_documents.py`, 6 in `tests/test_education.py`, 10 in `tests/test_workflows.py`, 1 in `tests/test_environment.py`; Tesseract OCR binary was available in the sandbox, so `test_synthetic_scan_and_document_boundaries` and `test_tesseract_availability_note` ran and passed).

## 1. Reproduced Defects & Fixes

1. **WEBP Upload Support (`DOC-02`):**
   - *Fix:* Added `RIFF....WEBP` magic-byte detection (`image/webp`) in `backend/files.py` and `webp` inline/download extension support; Pillow validates and decodes WEBP in `ocr_worker.py`.
2. **Owner-Scoped SHA-256 Deduplication (`DOC-04`, `H05`):**
   - *Fix:* `POST /api/health/documents` computes `sha256` before insertion and checks owner-scoped `document` entries, returning `409 {"detail": "This file has already been uploaded.", "existing_id": ...}` for the same owner while allowing other users to upload identical bytes without leaking IDs.
3. **Clinical Report Type Inference & Candidate Provenance (`DOC-11`, `DOC-12`):**
   - *Fix:* `ocr_worker.py` assigns each extracted candidate a 32-char `candidate_id`, `source_page`, `kind`, `detected`, `confirmed`, `user_corrected`, `status`, `confirmed_at`, and `linked_record_id`, and infers `report_type` (`CBC`, `LIPID_PROFILE`, `BLOOD_GLUCOSE`, `THYROID`, or `UNKNOWN`) for reports.
4. **Idempotent Confirmation, Retry & Inline Preview (`DOC-13`, `DOC-14`, `H04`, `H07`):**
   - *Fix:* Added `POST /api/health/documents/{id}/confirm` (transactional, `idempotency_key` replay returning `outcome: "duplicate"`, `409` on key reuse with different payload, `confirmed`/`partially_confirmed` document status), `POST /api/health/documents/{id}/retry` (`202` for `failed`, `409` otherwise), and `?inline=1` on `/download` with `X-Content-Type-Options: nosniff`.
5. **Grounded Education Provenance (`AI-06`, `AI-07`):**
   - *Fix:* `POST /api/education/chat` now emits explicit `provider_mode` (`deterministic_extractive`, `ollama_ranked`, `safety_refusal`, `unavailable_fallback`) and enforces that `local_model.rank()` is never called when `use_records=true`.

## 2. All 25 Assigned Feature IDs

| ID | Feature | Status | Evidence / Notes |
| --- | --- | --- | --- |
| DOC-01 | PDF/JPEG/PNG upload | passed | `tests/test_workflows.py`, `tests/test_documents.py` |
| DOC-02 | WEBP upload support | passed | `tests/test_documents.py::test_webp_upload_owner_dedup_and_inline_preview` |
| DOC-03 | File size, signature, page and decoder validation | passed | `tests/test_workflows.py`, `tests/test_documents.py::test_encrypted_pdf_and_corrupted_file_rejected` |
| DOC-04 | SHA-256 deduplication policy | passed | Owner-scoped `409` + `existing_id` in `tests/test_documents.py` |
| DOC-05 | Encrypted, owner-scoped originals | passed | `tests/test_workflows.py` |
| DOC-06 | Durable queue, lease and extraction outcome | passed | `tests/test_workflows.py`, `tests/test_documents.py` |
| DOC-07 | Text extraction from digital PDFs | passed | `tests/test_workflows.py`, `tests/test_documents.py` |
| DOC-08 | Scanned image/PDF OCR | passed | Tesseract ran in `tests/test_workflows.py::test_synthetic_scan_and_document_boundaries` |
| DOC-09 | Lab name/value/unit/range extraction | partial | Rule-based regex extraction passes synthetic tests; real multi-layout lab coverage unverified |
| DOC-10 | Prescription drug/dose/frequency/duration extraction | partial | Rule-based extraction passes synthetic tests; handwritten/complex prescriptions unverified |
| DOC-11 | Clinical report type inference | passed | `infer_report_type` (`CBC`, `LIPID_PROFILE`, `BLOOD_GLUCOSE`, `THYROID`, `UNKNOWN`) in `tests/test_documents.py` |
| DOC-12 | Human correction with saved provenance | passed | `detected`, `confirmed`, `user_corrected`, `linked_record_id` in `tests/test_documents.py` |
| DOC-13 | Persisted confirmation and duplicate-safe completion | passed | `POST /api/health/documents/{id}/confirm` idempotency & replay in `tests/test_documents.py` |
| DOC-14 | Original scan alongside extracted values | passed | Backend `?inline=1` preview implemented & tested; UI side-by-side layout owned by Antigravity |
| DOC-15 | Applicable reference ranges and severity flags | partial | Printed/adult flags work; `data/reference_ranges.csv` intentionally empty pending Gate D |
| DOC-16 | Plain-language report explanation | partial | Fixed templates for individual labs pass; full-report LLM summary pending Gate B |
| DOC-17 | Previous-result comparison and trend chart | passed | Exact name/unit comparison in `tests/test_workflows.py` |
| DOC-18 | Failed extraction feedback/manual entry | passed | `POST /api/health/documents/{id}/retry` tested in `tests/test_documents.py` |
| AI-01 | Grounded public health education | passed | `tests/test_education.py`, `tests/test_workflows.py` |
| AI-02 | Source citations and source administration | passed | `tests/test_workflows.py` |
| AI-03 | LLM-powered conversation | partial | Local Ollama snippet ranking supported; generative conversation pending Gate B |
| AI-04 | RAG over authorized uploaded documents | missing | Raw-document chunking/vector RAG pending Gate B (`docs/SCOPE_DECISIONS.md`) |
| AI-05 | Opt-in questions over saved records | passed | `tests/test_education.py::test_local_model_never_receives_records_when_use_records_true` |
| AI-06 | AI labeling and limitations | passed | `provider_mode` provenance emitted and tested in `tests/test_education.py` |
| AI-07 | Clinical refusal and emergency/crisis handling | passed | `tests/fixtures/education_cases.json` (`EDU-02`, `EDU-03`, `EDU-04`) |
