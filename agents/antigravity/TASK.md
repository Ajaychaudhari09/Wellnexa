# Antigravity — AG-CONTRACT-UI

## Next review slice — 2026-12-01

**Finish browser acceptance and missing patient controls.** The imported submission is under REVIEW, not fully accepted. Continue this slice on your updated worktree with the same owned paths.

Coordinator passed typecheck and production build on imported main. Browser acceptance remains required. Add actual tests/e2e/safety.spec.ts/Playwright evidence for Mark area privacy/export, keyboard/touch, mobile, expired approvals and server errors; coordinate dependencies with OpenCode. Complete condition CRUD, medicine edit/stop/quantity/history and identity/consent UI against the integrated APIs, as listed pending in your handoff. First clarify consent and confirmation-edit semantics in SCHEMA for Gemini 1/2/3; do not assume saved preferences are enforced. Preserve pending product gates. Report exact tested flows and remaining gaps.

Baseline: main import `b813e8e` plus the subsequent coordinator review-task commit. Prior HANDOFF claims of commits on agent branches do not match the local branch history: the submissions arrived through a ZIP import into main. Record the actual new commit SHA and test environment in your next handoff. Do not recreate already imported changes.

## Working location

Open `C:\Users\AJAY CHAUDHARI\OneDrive\Downloads\wt-antigravity` as the project, not this task folder. Branch: `agent/antigravity`. This tracked folder holds instructions and your handoff; application files remain at their normal paths in your separate worktree.

Read root AGENTS.md, TASKS.md, agents/README.md, agents/FEATURE_OWNERSHIP.md and docs/FEATURE_AUDIT.md. Current TASKS.md ownership overrides historical prompts and archived boards.

## Mission

Interface contracts, all healthcare UI flows and visual feedback. 6 dashboard feature items plus frontend integration and browser acceptance for all 100 items. Counts are not added twice.

## Owned files

- `SCHEMA.md`
- `docs/SCOPE_DECISIONS.md`
- `docs/SRS.md`
- `docs/DIAGRAM_ALIGNMENT.md`
- `frontend/src/main.tsx`
- `frontend/src/care.tsx`
- `frontend/src/feedback.tsx`
- `frontend/src/feedback.css`
- `frontend/src/patient.tsx`
- `frontend/src/wellness.tsx`
- `frontend/src/account.tsx`
- `frontend/src/assistant.tsx`
- `frontend/src/ui.tsx`
- `frontend/src/styles.css`
- `tests/e2e/safety.spec.ts`
- `playwright.config.ts`
- `docs/UI_VALIDATION.md`
- `agents/antigravity/HANDOFF.md`

Read access is shared. Do not edit TASK.md, root coordination or another agent's paths; request changes from Codex. Sharing a feature does not grant shared-file ownership.

## Ordered work and acceptance

1. First finish the six PLAN-01 correction tasks retained in agents/ARCHIVED_TASKS.md. Existing main-workspace SCHEMA.md has an uncommitted follow-up: inspect it read-only at the original workspace before adopting corrections in your own worktree. It is not approved merely because it exists.
2. Correct impossible appointment completion rules, unsupported timezone/measurement claims, duplicate-response ambiguity and Gate D status. Make confirmation replay/edit semantics consistent; the draft's new-key edit must not create unintended duplicate clinical facts. Submit contracts for Codex review before dependent backend changes.
3. Complete inherited Mark area feedback: mouse/touch circling, keyboard alternative, exact preview, copy/download, clipboard failure, Escape/cancel/redraw, focus, mobile, navigation and resize/scroll. No automatic transmission or patient text/form/cookie/token capture. State clearly that JSON contains location metadata, not a screenshot.
4. Validate patient/doctor/admin workflows with synthetic data, including expired approvals, future appointment/reminder selection, server failures and historical health entries. Cover every feature's UI surface, empty/error/loading states and authorization visibility.
5. Coordinate backend changes through Gemini 1/2/3 and package dependencies through OpenCode. Run typecheck/build and actual desktop/mobile keyboard/browser tests. Report test gaps in docs/UI_VALIDATION.md; do not self-approve or merge.

## Local run and commit

Use your own `.venv`, `node_modules` and `.state/demo`. Set `$env:PORT='8015'`, `$env:WELLNEXA_STATE='.state/demo'` and, only for synthetic demo work, `$env:WELLNEXA_DEMO='1'`. Never copy another worktree's database, key files or environment secrets.

You may commit your own changes on `agent/antigravity`. Before committing inspect `git status --short`, `git diff` and staged paths. Stage explicit owned paths, never `git add .`. Use subject `[Antigravity][AG-CONTRACT-UI] Describe the change` and trailer `Agent: Antigravity`. Per-worktree Git identity is configured with an explicit AI-agent name and a non-deliverable agents.invalid address. Do not change global Git identity. Do not push or merge into main; report your commit SHA to Codex.

## Copy/paste launch prompt

> You are Antigravity. Work on AG-CONTRACT-UI in the wt-antigravity worktree on agent/antigravity. Read AGENTS.md, current TASKS.md and this TASK.md before edits. Follow the ordered checklist and exact owned files. Review inherited drafts; never assume they passed. Use synthetic data and isolate state. Complete one reviewable slice at a time, run relevant tests, update your HANDOFF.md and commit only your owned changes using the required agent/task subject and Agent trailer. Report the SHA, tests/skips and remaining blockers to Codex for REVIEW. Do not modify main, another agent's files, or silently decide pending product gates.
