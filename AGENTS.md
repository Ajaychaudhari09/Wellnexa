# WellNexa agent instructions

## Project scope
- This repository root contains ONLY the standalone WellNexa application.
- It was promoted from `wellnexa-standalone/` in upstream commit `9004115`.
- Do not restore the previous Next.js, Flutter, PostgreSQL/Alembic application or presentation artifacts.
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
- Codex is coordinator/reviewer; Antigravity and OpenCode implement their assigned work.
- Codex alone updates TASKS.md. Report status and requested ownership changes to Codex.
- Start each handoff with task ID, branch, baseline commit, changed paths, and test results.
- Do not edit another agent's work, globally format the project, or stage unrelated changes.
- Use separate worktrees when available. Before then, stay on disjoint owned paths and serialize Git mutations.
- Intended worker branches: `agent/antigravity`, `agent/opencode`; `agent/codex` is reserved for review tooling if needed.
- Contract changes require an agreed SCHEMA.md update before dependent parallel implementation.
- Root coordination files must be committed or explicitly supplied to each worker before it starts.
- Do not access or restore the sibling backup unless the user requests recovery.
- Do not push, reset, clean, remove worktrees, or delete branches as part of routine feature work.
- Never commit `.env`, `.state/`, generated keys, real patient records, or local databases.

## Agent and model routing
| Agent | Role | Model tier |
| --- | --- | --- |
| Antigravity | Architecture, UI/accessibility, interface contracts, configuration | High reasoning available in its account |
| OpenCode | Windows tooling, launcher fixes, orchestration verification | High reasoning for planning/debugging; fast for bounded implementation |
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
