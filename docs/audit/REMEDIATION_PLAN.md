# Remediation Plan & Remaining Gates

| Item | Status | Next Action |
| --- | --- | --- |
| `npm run build` & Playwright E2E | BLOCKED (env) | Run on Node `22.12+` (`npm run build && npx playwright test`) |
| `CARE-08` (24h access pass) | BLOCKED (Gate A) | Implement only if product owner approves Option A2 |
| `AI-03` / `AI-04` (LLM / raw-doc RAG) | BLOCKED (Gate B) | Implement only after privacy/model scope approval |
| `REM-09` (SMTP refill dispatch) | BLOCKED (Gate C) | Implement only if outbound SMTP reminders are approved |
| `PRE-03` & `data/reference_ranges.csv` | BLOCKED (Gate D) | Requires clinical reviewer sign-off |
