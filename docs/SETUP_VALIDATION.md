# OC-TOOLING Setup & Environment Validation Report

**Agent:** OpenCode
**Baseline:** `7bbd2e5` (integrated onto `main`)

## 1. Checks & Observed Results

| Check | Command | Result | Notes |
| --- | --- | --- | --- |
| Python environment | `.venv/bin/pip install -r requirements.lock` | Passed | Python `3.11.2`, `tzdata` installed |
| ZoneInfo check | `env -u PYTHONPATH .venv/bin/python -m pytest tests/test_environment.py -v` | Passed | `Asia/Kolkata` resolved cleanly |
| Launcher tests | `node --test tests/launcher.test.mjs` | **8 passed, 0 failed** | Covers `WELLNEXA_PYTHON`, Windows/POSIX `.venv` paths, missing executable, failed build exit code, nonzero child exit, and signal termination |
| TypeScript check | `npm run typecheck` | Passed | 0 errors |
| Vite production build | `npm run build` | Blocked (env) | Sandbox runs Node.js `v18.20.4`; Vite 8 (`rolldown`) requires Node `22.12+` per `AGENTS.md` |

## 2. Startup Instructions

1. Create venv & install locked Python dependencies: `python -m venv .venv` and install `-r requirements.lock`.
2. Install Node dependencies (Node `22.12+` or `24`): `npm ci`.
3. Run checks: `npm run typecheck`, `npm run build`, `node --test tests/launcher.test.mjs`, and `python -m pytest -q`.
4. Start locally in synthetic demo mode: `WELLNEXA_DEMO=1 WELLNEXA_STATE=.state/demo PORT=8000 npm run dev`.
