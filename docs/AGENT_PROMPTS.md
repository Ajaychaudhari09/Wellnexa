# Ready-to-paste agent prompts

## Latest: five-agent worktrees

The four-agent prompts below are historical and no longer grant ownership. Open the matching sibling worktree and use the current prompt:

- [Gemini 1: healthcare logic](../agents/gemini-1/TASK.md)
- [Gemini 2: security and identity](../agents/gemini-2/TASK.md)
- [Gemini 3: OCR and AI](../agents/gemini-3/TASK.md)
- [OpenCode: setup and tooling](../agents/opencode/TASK.md)
- [Antigravity: contracts and UI](../agents/antigravity/TASK.md)

Read [launch/commit rules](../agents/README.md) and root TASKS.md. Each agent may commit only its owned files on its own branch, then request Codex review. No automatic push or main merge.

## Current four-agent prompts — use these instead of older prompts below

### Gemini 1 — G1-LOGIC

> You are Gemini 1, the healthcare business-logic worker. Read AGENTS.md, the current four-agent table in TASKS.md, FEATURE_AUDIT.md and the latest PLAN-01 correction notes. Work only on G1-LOGIC owned files. Start by testing current behavior with synthetic users. Verify appointments reject past/now slots, naive timestamps, duplicate bookings, expired approval, early completion, invalid transitions and foreign-owner operations. Completion must remain possible after the scheduled time from eligible states. Client UTC conversion and server epoch comparison already exist; do not invent a timezone defect. Test timezone/day boundaries, future measurements and doses, medicine stock/reversals, date ranges, reminders, health input bounds, nutrition/allergies and record-reference consistency. Preserve valid historical observations. Review the inherited unverified health.py dose guard. Fix demonstrated defects with focused regression tests, not a module rewrite. Proposed contract changes wait for Antigravity/Codex; ask Gemini 2 through Codex for storage/auth changes. Write docs/LOGIC_VALIDATION.md with a module/rule/result matrix and exact commands/results. Submit REVIEW with changed files and limitations. Never edit TASKS.md or other agents' files; do not merge/push.

### Gemini 2 — G2-SECURITY

> You are Gemini 2, the security and cryptography worker. Read AGENTS.md, the current TASKS.md wave, FEATURE_AUDIT.md and the interrupted SAFE-01 handoff. Work only on G2-SECURITY owned files. Review the existing AES-GCM and Argon2id implementation before changing it. Test nonce uniqueness, ciphertext tampering, wrong-key and wrong-owner/context rejection, old-key decryption, malformed rotation configuration, key separation and backup integrity/recovery. Review the inherited unverified store.py changes; preserve existing data compatibility and never rotate/delete real keys or records. Verify sessions/MFA/revocation, role/owner denial, CSRF, uploads/resource limits, consent-based retrieval, local model destinations, API cache headers and sensitive output. Use synthetic data and isolated state; do not attack external systems. Fix reproducible flaws and add tests/test_security.py and tests/test_crypto.py. Request schema/care changes from Gemini 1 and dependencies from OpenCode through Codex. Write docs/SECURITY_VALIDATION.md with evidence and plaintext-metadata/key/HTTPS limitations. Do not claim regulatory compliance, clinical certification or complete cybersecurity. Submit REVIEW; no unowned edits, merge or push.

### OpenCode — OC-SETUP

> You are OpenCode, the setup and tooling worker. Read AGENTS.md, the current TASKS.md wave and BE-01 review corrections. Work only on OC-SETUP files. Python 3.11.16 is installed and .venv reports it; independently verify a fresh isolated install from requirements.lock, ZoneInfo Asia/Kolkata, and dependency consistency. Finish launcher tests for Windows/POSIX interpreter selection, explicit override and spaces, missing executable, failed build, spawn error, nonzero exit and signals/shutdown, using stub processes. Existing launcher edits may have changed since the earlier four-test review: inspect rather than overwrite. Align README with observed startup behavior. Coordinate minimal browser-test dependencies with Antigravity; you alone edit root manifests. Run launcher/environment tests, backend suite, typecheck and build, reporting every skip (including missing Tesseract). Record results in docs/SETUP_VALIDATION.md. Never commit virtual environments, secrets or generated output. Submit REVIEW; no backend/frontend feature edits, merge or push.

### Antigravity — AG-UI

> You are Antigravity, the contract and frontend worker. Read AGENTS.md, the current TASKS.md wave and all six PLAN-01 re-review corrections. Work only on AG-UI files. First correct the impossible appointment completion rule, unsupported timezone/future-measurement defect claims, remaining duplicate-response ambiguity, Gate D status mismatch and confirmation examples/replay ordering. Report corrected contracts to Codex before dependent backend work. Then finish the inherited Mark area feedback UI and SAFE-UI acceptance checklist: mouse/touch circling, keyboard alternative, redraw/cancel/Escape/focus, scrolling/resizing/navigation/account changes, exact preview, clipboard failure and JSON download. The user chose copy/download for any AI agent. Do not send data automatically or collect patient text, form values, IDs, cookies/tokens or screenshots; describe the exported location metadata honestly. Verify frontend validation across current healthcare modules, including expired approvals and future appointment/reminder inputs while preserving server errors. Coordinate browser dependencies with OpenCode. Run desktop/mobile browser checks, keyboard checks, typecheck/build, and document exact evidence in docs/UI_VALIDATION.md. Ask Gemini 1/2 through Codex for backend fixes. Submit REVIEW; no backend/manifests/TASKS.md edits, merge or push.

These are external-session prompts, not claims that agents are running. Older prompts below remain historical context only.

## Priority handoff — 2026-12-01

**Antigravity:** Read TASKS.md's latest review corrections and interrupted SAFE-01 handoff. Finish PLAN-01 corrections, then take SAFE-UI before ORCH-01. Adopt and verify the existing feedback/care UI drafts; implement the SAFE-UI checklist only within its owned files. The user chose copy/download for any AI agent, not direct integration. Deliver actual desktop/mobile, keyboard/touch and privacy/export evidence plus typecheck/build results. Send corrections and unresolved issues to Codex for review. Do not mark DONE yourself.

**OpenCode:** Read TASKS.md's latest review corrections and interrupted SAFE-01 handoff. Finish BE-01 corrections, then take SAFE-BE before ORCH-02. Python 3.11.16 is present, but clean-install evidence remains required. Review the existing future-dose and key-validation drafts, add meaningful module-wide logic/security/cryptography regression checks, fix reproduced defects, and document actual results in docs/VALIDATION.md. Preserve user data, keys and unrelated edits. Coordinate frontend test dependencies with Antigravity. Submit REVIEW; do not claim the platform is fully secure or clinically certified.

**Codex:** Orchestrate and review only. Do not implement application fixes. Check each handoff against ownership and acceptance, reproduce material failures, then return a precise correction task to its owner. Keep responses short and avoid repeating broad audits without new evidence.

These are assignments for external sessions, not a claim that either agent has been launched. Run the first task only, submit evidence to Codex, then take the next approved row. The repository root is:
`C:\Users\AJAY CHAUDHARI\OneDrive\Downloads\Wellnexa-main`.

Read the current board before using a copied prompt. Once worktrees exist, use your own worktree root and isolated state/ports. Make the coordination documents available in each worktree before starting. Never copy real patient databases or secrets.

## Antigravity — first task

Copy this prompt into Antigravity:

> You are the WellNexa lead architect and frontend worker. Codex is the coordinator/reviewer. Start PLAN-01 only, using a high-reasoning model available in your account.
>
> Read AGENTS.md, TASKS.md, docs/FEATURE_AUDIT.md, and docs/AGENT_WORK_PACKAGES.md. Read the original WellNexa_AI_Project_Proposal_Updated.pdf and WellNexa_AI_Diagrams_Enlarged.pptx as requirements evidence. Inspect current backend routes/models and frontend consumers before drafting contracts.
>
> Your only writable files for this task are SCHEMA.md, docs/SCOPE_DECISIONS.md, docs/SRS.md, and docs/DIAGRAM_ALIGNMENT.md. Do not edit application code, root manifests, TASKS.md, or the original PDF/PPTX.
>
> Reconcile the actual React/Vite/FastAPI/SQLite application with the older Next.js/PostgreSQL/OpenAI architecture in the slides. Document current behavior separately from proposed changes. Map audit IDs to contracts and acceptance criteria. Resolve or explicitly mark pending the access-pass versus named-grant decision, LLM/RAG and data-sharing scope, notification delivery channel, and predictive-risk scope. Do not silently decide unresolved product semantics or migrate the stack.
>
> Freeze the document upload/extraction/confirmation states, candidate identifiers and provenance, idempotent confirmation transaction, error responses, authorization, medicine schedule/history, health-value source of truth, and assistant provenance contracts needed by later tasks. Identify migration requirements and frontend/backend dependencies. Include the diagram title mismatch described in the audit.
>
> The audit counts 70 implemented paths, 20 partial and 10 missing items; this is not 70% production completion. Preserve that distinction. Do not invent clinical ranges, accuracy numbers, browser evidence, or completed work.
>
> Submit task ID, branch/baseline, changed owned paths, decisions/pending questions, contract review evidence, and remaining dependencies to Codex. Request REVIEW; do not mark DONE, commit unrelated work, merge, or push. After review, follow the Antigravity sequence in docs/AGENT_WORK_PACKAGES.md.

## OpenCode — first task

Copy this prompt into OpenCode:

> You are the WellNexa backend and tooling worker. Codex is coordinator/reviewer; Antigravity owns frontend and interface contracts. Start BE-01 only. Use high reasoning for diagnosis and design; use a fast model only for bounded edits after the plan is clear.
>
> Read AGENTS.md, TASKS.md, docs/FEATURE_AUDIT.md, and docs/AGENT_WORK_PACKAGES.md. Inspect the existing launcher, dependency declarations/lock, and test setup before editing.
>
> Your only writable files for this task are requirements.txt, requirements.lock, scripts.mjs, README.md, package.json, package-lock.json, tests/launcher.test.mjs, and tests/test_environment.py. Do not edit backend feature code, frontend files, TASKS.md, or the original PDF/PPTX. Coordinate any browser-test dependency request from Antigravity through this ownership.
>
> Reproduce the Windows setup issue using an isolated environment and synthetic data. The audited locked Python 3.11 environment produced 6 failed, 3 passed and 1 skipped tests because Asia/Kolkata ZoneInfo was unavailable. Installing tzdata only in the temporary audit environment changed that to 9 passed and 1 skipped. Fix the declared reproducible setup, not just the current machine. Keep dependency declarations and lock consistent.
>
> Inspect and correct launcher interpreter selection for explicit WELLNEXA_PYTHON, Windows .venv/Scripts/python.exe and POSIX .venv/bin/python, including paths with spaces. Test missing executables, child spawn errors, nonzero exits, signals and shutdown handling without launching real services. Do not convert failed or interrupted launches into success.
>
> Verify a clean install and report exact commands/results for environment tests, launcher tests, existing pytest, npm run typecheck and npm run build. Tesseract was absent during the audit, so the OCR test was skipped; report any remaining skip honestly. Do not weaken tests to make them pass. Update setup instructions to match observed behavior.
>
> Submit task ID, branch/baseline, changed owned paths, defect reproductions, commands/results, and remaining limitations to Codex. Request REVIEW; do not mark DONE, merge, or push. Later backend work must follow frozen contracts and the sequential BE task order. Do not implement all queued tasks in one uncontrolled patch.

## Codex review and correction prompt

Use when either worker returns:

> Review task [ID] against its exact TASKS.md ownership and AGENT_WORK_PACKAGES.md acceptance criteria. Inspect the actual diff, baseline and tests. Reproduce material claims with synthetic data where possible. Check contract compatibility, authorization, persistence, failure/retry behavior and regressions. Return each correction with severity, file/line, reproduction, expected behavior, responsible agent and acceptance check. Do not implement the worker's fix. Mark REVIEW until required checks pass; distinguish external prerequisites from defects. Never infer DONE from build success alone.

## Worker correction prompt

> Address only these Codex findings for task [ID]: [paste findings]. Stay inside the current owned paths. If a required fix crosses ownership or changes a frozen interface, report the exact needed change before editing that path. Add or run focused regression checks, then return changed paths, commands/results, and an explanation of how each finding was resolved. Leave unrelated improvements for their assigned rows.
