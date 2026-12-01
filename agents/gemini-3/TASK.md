# Gemini 3 — G3-OCR-AI

## Next review slice — 2026-12-01

**Test confirmation edits, document types and AI consent enforcement.** The imported submission is under REVIEW, not fully accepted. Continue this slice on your updated worktree with the same owned paths.

Reproduce same candidate/new key/changed payload behavior: current files.py returns duplicate for any already-confirmed candidate, which needs explicit agreement with reviewed SCHEMA rather than silent discard. Add positive/negative replay, changed-payload, candidate-kind/document-type mismatch, foreign candidate and mixed-batch rollback tests. Request needed schema changes from Gemini 1. Enforce the agreed saved AI consent policy with Gemini 2; prove use_records cannot bypass it. Report the two Tesseract-dependent skips accurately; do not claim current Windows OCR passed.

Baseline: main import `b813e8e` plus the subsequent coordinator review-task commit. Prior HANDOFF claims of commits on agent branches do not match the local branch history: the submissions arrived through a ZIP import into main. Record the actual new commit SHA and test environment in your next handoff. Do not recreate already imported changes.

## Working location

Open `C:\Users\AJAY CHAUDHARI\OneDrive\Downloads\wt-gemini-3` as the project, not this task folder. Branch: `agent/gemini-3`. This tracked folder holds instructions and your handoff; application files remain at their normal paths in your separate worktree.

Read root AGENTS.md, TASKS.md, agents/README.md, agents/FEATURE_OWNERSHIP.md and docs/FEATURE_AUDIT.md. Current TASKS.md ownership overrides historical prompts and archived boards.

## Mission

Document OCR, confirmed records and grounded AI education. 25 feature items: documents/OCR/report review and AI assistant/education.

## Owned files

- `backend/files.py`
- `backend/ocr_worker.py`
- `backend/education.py`
- `backend/local_model.py`
- `backend/seed.py`
- `tests/test_documents.py`
- `tests/test_education.py`
- `tests/fixtures/education_cases.json`
- `docs/OCR_AI_VALIDATION.md`
- `agents/gemini-3/HANDOFF.md`

Read access is shared. Do not edit TASK.md, root coordination or another agent's paths; request changes from Codex. Sharing a feature does not grant shared-file ownership.

## Ordered work and acceptance

1. Start by reproducing upload boundaries and current duplicate/confirmation behavior with synthetic PDF/image fixtures; explicitly report whether Tesseract tests run or skip.
2. After Codex approves Antigravity's contracts, implement owner-scoped dedupe, stable extraction provenance, durable confirmation/replay behavior and safe retry. Confirmed candidate edits must not silently create duplicate clinical facts; the main SCHEMA draft is not automatically approved.
3. Coordinate confirmation schemas with Gemini 1 and transactional storage/digest/migrations with Gemini 2 before dependent edits. Build the endpoint in your owned files; request companion changes, never edit their files.
4. Test corrupted/oversize/unsupported/encrypted input, resource limits, foreign-document/candidate denial, races/retries, failed extraction and manual recovery. WEBP/preview work must be coordinated with Antigravity and content security policy owner Gemini 2.
5. Verify consent-filtered retrieval, honest deterministic versus model provenance, local model network boundary and safety refusal/evaluation cases. Do not add a cloud LLM or transmit patient records without the pending product/privacy decision. Record all 25 IDs and actual evidence in docs/OCR_AI_VALIDATION.md.

## Local run and commit

Use your own `.venv`, `node_modules` and `.state/demo`. Set `$env:PORT='8013'`, `$env:WELLNEXA_STATE='.state/demo'` and, only for synthetic demo work, `$env:WELLNEXA_DEMO='1'`. Never copy another worktree's database, key files or environment secrets.

You may commit your own changes on `agent/gemini-3`. Before committing inspect `git status --short`, `git diff` and staged paths. Stage explicit owned paths, never `git add .`. Use subject `[Gemini 3][G3-OCR-AI] Describe the change` and trailer `Agent: Gemini 3`. Per-worktree Git identity is configured with an explicit AI-agent name and a non-deliverable agents.invalid address. Do not change global Git identity. Do not push or merge into main; report your commit SHA to Codex.

## Copy/paste launch prompt

> You are Gemini 3. Work on G3-OCR-AI in the wt-gemini-3 worktree on agent/gemini-3. Read AGENTS.md, current TASKS.md and this TASK.md before edits. Follow the ordered checklist and exact owned files. Review inherited drafts; never assume they passed. Use synthetic data and isolate state. Complete one reviewable slice at a time, run relevant tests, update your HANDOFF.md and commit only your owned changes using the required agent/task subject and Agent trailer. Report the SHA, tests/skips and remaining blockers to Codex for REVIEW. Do not modify main, another agent's files, or silently decide pending product gates.
