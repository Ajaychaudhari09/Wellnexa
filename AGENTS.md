# WellNexa agent instructions

## Project scope
- This repository root contains ONLY the standalone WellNexa application.
- It was promoted from `wellnexa-standalone/` in upstream commit `9004115`.
- Do not restore the previous Next.js, Flutter, PostgreSQL/Alembic application or generated clutter.
- The supplied proposal PDF and diagram PPTX are read-only requirements inputs; preserve them.
- Frontend: React 19, TypeScript, Vite; sources in `frontend/src/`.
- Backend: FastAPI, SQLite, local state, OCR processing; sources in `backend/`.
- Local coordination does not require cloud orchestration. Model APIs may still require network access.

## Setup and checks (run from this root)
- Python 3.11-3.13; Node 22.12+ or 24; Tesseract 5 for OCR.
- `python -m venv .venv`
- `.\.venv\Scripts\python.exe -m pip install -r requirements.lock`
- `npm ci`
- `npm run typecheck`
- `npm run build`
- `.\.venv\Scripts\python.exe -m pytest -q`
- Activate the venv before `npm run dev`, or set `WELLNEXA_PYTHON` to its interpreter.
- For the synthetic demo, set `WELLNEXA_DEMO=1`, `WELLNEXA_STATE=.state/demo`, and `PORT=3000` in the process environment.
- `docker compose up --build` is an alternative; see README.md.
- Test results must be observed, not copied from documentation or assumed.

## Ownership and coordination
- Read TASKS.md before any work. Edit only the explicit paths in your assigned row.
- Read docs/FEATURE_AUDIT.md, docs/AGENT_WORK_PACKAGES.md and docs/AGENT_PROMPTS.md for evidence and acceptance.
- Use the five-agent board in TASKS.md and agents/<agent>/TASK.md; archived rows are inactive.
- Implemented source paths are not verified completion. Do not mark DONE without acceptance evidence.
- Codex is coordinator/reviewer only; Gemini 1, Gemini 2, Gemini 3, Antigravity and OpenCode implement assigned work.
- Codex alone updates TASKS.md. Report status and requested ownership changes to Codex.
- Start each handoff with task ID, branch, baseline commit, changed paths, and test results.
- Do not edit another agent's work, globally format the project, or stage unrelated changes.
- Use separate worktrees when available. Before then, stay on disjoint owned paths and serialize Git mutations.
- Worker branches: `agent/gemini-1`, `agent/gemini-2`, `agent/gemini-3`, `agent/antigravity`, `agent/opencode`.
- Open the matching sibling wt-<agent> worktree; agents/ folders contain tracked task instructions only.
- Commit owned files on your own branch with [Agent][Task] in the subject and an Agent trailer; see agents/README.md.
- Update only your own HANDOFF.md; Codex reviews commits and integrates to main. Never commit from another worktree.
- Contract changes require an agreed SCHEMA.md update before dependent parallel implementation.
- Root coordination files must be committed or explicitly supplied to each worker before it starts.
- Do not access or restore the sibling backup unless the user requests recovery.
- Do not push, reset, clean, remove worktrees, or delete branches as part of routine feature work.
- Never commit `.env`, `.state/`, generated keys, real patient records, or local databases.

## Agent and model routing
| Agent | Role | Model tier |
| --- | --- | --- |
| Antigravity | Architecture, UI/accessibility, interface contracts, configuration | High reasoning available in its account |
| Gemini 1 | Healthcare business rules and backend regression tests | High reasoning available in its account |
| Gemini 2 | Authentication, cryptography and privacy regression tests | High reasoning available in its account |
| Gemini 3 | Document processing, OCR and grounded AI education | High reasoning available in its account |
| OpenCode | Python/Node setup, launcher, dependencies and test tooling | High reasoning for diagnosis; fast for bounded edits |
| Codex | Ownership checks, correctness review, independent verification | Reasoning; no implementation unless the user changes this role |
- Verify provider/model identifiers against installed clients and account access.
- OpenCode was last observed at 1.19.5; validate its version before configuring profiles.
- A model profile is explicit selection, not proof of automatic complexity-based switching.

## Conventions
- Follow existing TypeScript/React and Python patterns; avoid new dependencies for routine tooling.
- Preserve endpoint paths, payloads, role/access checks, and synthetic-demo boundaries.
- Keep state directories, ports, and build output isolated when running worktrees concurrently.
- Keep health guidance educational; do not invent clinical claims or reference ranges.
- Fix reproducible defects and run relevant checks; report environment limitations separately.
