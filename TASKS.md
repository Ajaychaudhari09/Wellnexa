# WellNexa task board

## Current five-agent wave — 2026-12-01

This is the only active assignment board. [Archived boards](agents/ARCHIVED_TASKS.md) preserve prior findings but confer no write ownership. Old prompts/work-package ownership is superseded. Read [workspace and commit rules](agents/README.md) and the [100-item feature allocation](agents/FEATURE_OWNERSHIP.md).

| ID | Task | Assigned Agent | Model Tier | Branch | Status (TODO/IN_PROGRESS/REVIEW/DONE) | Owned Files | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G1-HEALTH | Healthcare business rules and connected patient/care data | Gemini 1 | High reasoning; fast only for bounded edits | agent/gemini-1 | REVIEW | backend/health.py; backend/care.py; backend/schemas.py; data/food.csv; data/reference_ranges.csv; tests/test_logic.py; docs/LOGIC_VALIDATION.md; agents/gemini-1/HANDOFF.md | Imported at b813e8e; follow next review slice in your TASK.md: Validate sharing consent and integrated health flows. |
| G2-SECURITY | Identity, cryptography, privacy and data lifecycle | Gemini 2 | High reasoning; fast only for bounded edits | agent/gemini-2 | REVIEW | backend/auth.py; backend/store.py; backend/backup.py; backend/main.py; tests/test_security.py; tests/test_crypto.py; docs/SECURITY_VALIDATION.md; agents/gemini-2/HANDOFF.md | Imported at b813e8e; follow next review slice in your TASK.md: Make consent controls effective and verify migration recovery. |
| G3-OCR-AI | Document OCR, confirmed records and grounded AI education | Gemini 3 | High reasoning; fast only for bounded edits | agent/gemini-3 | REVIEW | backend/files.py; backend/ocr_worker.py; backend/education.py; backend/local_model.py; backend/seed.py; tests/test_documents.py; tests/test_education.py; tests/fixtures/education_cases.json; docs/OCR_AI_VALIDATION.md; agents/gemini-3/HANDOFF.md | Imported at b813e8e; follow next review slice in your TASK.md: Test confirmation edits, document types and AI consent enforcement. |
| OC-TOOLING | Reproducible setup, test infrastructure and local orchestration | OpenCode | High reasoning; fast only for bounded edits | agent/opencode | REVIEW | scripts.mjs; requirements.txt; requirements.lock; README.md; package.json; package-lock.json; tests/launcher.test.mjs; tests/test_environment.py; docs/SETUP_VALIDATION.md; scripts/orchestrate.ps1; scripts/tests/orchestrate.Tests.ps1; opencode.json; .vscode/mcp.json; .codex/config.toml; .github/agents/planner.agent.md; .github/agents/implementer.agent.md; .github/agents/reviewer.agent.md; docs/orchestration.md; .github/workflows/verify.yml; agents/opencode/HANDOFF.md | Imported at b813e8e; follow next review slice in your TASK.md: Finish Windows worktree manager and browser test prerequisites. |
| AG-CONTRACT-UI | Interface contracts, all healthcare UI flows and visual feedback | Antigravity | High reasoning; fast only for bounded edits | agent/antigravity | REVIEW | SCHEMA.md; docs/SCOPE_DECISIONS.md; docs/SRS.md; docs/DIAGRAM_ALIGNMENT.md; frontend/src/main.tsx; frontend/src/care.tsx; frontend/src/feedback.tsx; frontend/src/feedback.css; frontend/src/patient.tsx; frontend/src/wellness.tsx; frontend/src/account.tsx; frontend/src/assistant.tsx; frontend/src/ui.tsx; frontend/src/styles.css; tests/e2e/safety.spec.ts; playwright.config.ts; docs/UI_VALIDATION.md; agents/antigravity/HANDOFF.md | Imported at b813e8e; follow next review slice in your TASK.md: Finish browser acceptance and missing patient controls. |
| REVIEW-01 | Coordinate ownership, verify evidence and integrate reviewed commits | Codex | Reasoning | main | IN_PROGRESS | AGENTS.md; TASKS.md; docs/AGENT_PROMPTS.md; agents/README.md; agents/FEATURE_OWNERSHIP.md; agents/ARCHIVED_TASKS.md; agents/gemini-1/TASK.md; agents/gemini-2/TASK.md; agents/gemini-3/TASK.md; agents/opencode/TASK.md; agents/antigravity/TASK.md | No application implementation. Initial handoff templates were created during setup; workers own subsequent edits. |

## Gates

- Antigravity first resolves remaining PLAN-01 contract contradictions in the archived review. Gemini agents may reproduce current failures immediately; new interface-dependent implementation waits for Codex-reviewed contracts.
- Gemini 1 owns shared request schemas and health/care routes; Gemini 2 owns store/migrations/auth/app wiring; Gemini 3 owns OCR/document/AI routes; Antigravity owns UI; OpenCode owns manifests/tooling. Request cross-file changes rather than editing outside ownership.
- Every agent can make small local commits on its own branch with its agent/task name and report SHA/tests in its HANDOFF.md. No automatic merge/push or self-DONE.
- Worktrees isolate files and indexes, not contracts. Do not switch branches or edit in another worker's worktree; never run builds against shared state. Only Codex integrates to main after reviewing the combined changes and regressions.
- TODO means prepared, not launched. All inherited application drafts remain unverified unless new evidence establishes otherwise. Original PDF/PPTX are read-only.
- The uncommitted SCHEMA.md edit observed at setup stays in the original main workspace. Antigravity must reconcile it read-only before its next contract commit; do not discard or silently overwrite it.

## Coordinator review — 2026-12-01

- Actual current import: b813e8e, following cf299cf contract commit. Submissions were imported from ZIP, not present on the five local worker branches before this review. Their branch-attribution statements are unverified.
- Independently observed: backend pytest **37 passed, 2 skipped** (34.17s); typecheck passed; production build passed; launcher tests **8 passed**. These checks do not establish browser acceptance or every feature's completion.
- All five assignments remain REVIEW; specific next correction/completion slices are now at the top of each agent TASK.md. No full assignment is marked DONE.
- Consent preferences are stored in main.py but not referenced elsewhere in backend searches; enforcement needs coordinated negative tests and policy implementation. Browser acceptance, missing UI flows and orchestration remain outstanding.
- The old uncommitted SCHEMA warning is historical: cf299cf has committed the contract updates. Use current source and resolve any remaining contradictions through Antigravity/Codex.
- Coordinator changes are documentation only. Existing .tmp.driveupload/ and WellNexa-updated-repo.zip remain untouched and untracked.

