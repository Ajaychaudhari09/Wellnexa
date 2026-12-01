# Gemini 1 — G1-HEALTH

## Next review slice — 2026-12-01

**Validate sharing consent and integrated health flows.** The imported submission is under REVIEW, not fully accepted. Continue this slice on your updated worktree with the same owned paths.

Coordinate with Gemini 2's reviewed consent policy; backend/care.py currently does not read consent_prefs. Reproduce whether allow_doctor_sharing=false prevents new grants and reads through existing grants, define revocation behavior in reviewed SCHEMA, then enforce the agreed policy in owned care routes. Add cross-owner/expired/revoked/disabled-sharing tests in tests/test_logic.py. Recheck new condition, medicine quantity/history and weight/version flows against Antigravity's actual requests. Report pending product-gated features separately, not as completed.

Baseline: main import `b813e8e` plus the subsequent coordinator review-task commit. Prior HANDOFF claims of commits on agent branches do not match the local branch history: the submissions arrived through a ZIP import into main. Record the actual new commit SHA and test environment in your next handoff. Do not recreate already imported changes.

## Working location

Open `C:\Users\AJAY CHAUDHARI\OneDrive\Downloads\wt-gemini-1` as the project, not this task folder. Branch: `agent/gemini-1`. This tracked folder holds instructions and your handoff; application files remain at their normal paths in your separate worktree.

Read root AGENTS.md, TASKS.md, agents/README.md, agents/FEATURE_OWNERSHIP.md and docs/FEATURE_AUDIT.md. Current TASKS.md ownership overrides historical prompts and archived boards.

## Mission

Healthcare business rules and connected patient/care data. 55 feature items: profile, medicines, nutrition, fitness, mental wellness, doctor/care, reminders and preventive analytics.

## Owned files

- `backend/health.py`
- `backend/care.py`
- `backend/schemas.py`
- `data/food.csv`
- `data/reference_ranges.csv`
- `tests/test_logic.py`
- `docs/LOGIC_VALIDATION.md`
- `agents/gemini-1/HANDOFF.md`

Read access is shared. Do not edit TASK.md, root coordination or another agent's paths; request changes from Codex. Sharing a feature does not grant shared-file ownership.

## Ordered work and acceptance

1. First reproduce date/state failures with synthetic accounts: past/now/naive booking, rounding, offset/day boundaries, duplicate slots, expired approval, early completion, invalid transitions, unauthorized operations. Completion must work after scheduled time from eligible states.
2. Review the inherited unverified future-dose guard. Test measurements and patient-local dates; retain epoch comparison for instants, including DST. Historical observations are valid; future completed observations/doses are not.
3. Complete consistent health values and profile updates, medicine schedules/stock/reversals/history, reminder lifecycle, nutrition/allergy validation and linked-record deletion only against reviewed contracts. Prioritize regressions before missing features; submit small vertical slices.
4. You own shared backend request schemas. Supply reviewed schemas needed by Gemini 2/3; do not let them edit this file concurrently. Request store/migration changes from Gemini 2 and frontend changes from Antigravity through Codex.
5. Do not invent clinical ranges/risk formulas. Notification delivery and other pending product gates remain blocked until decided. Document every assigned feature ID as passed/partial/missing/not-tested in docs/LOGIC_VALIDATION.md.

## Local run and commit

Use your own `.venv`, `node_modules` and `.state/demo`. Set `$env:PORT='8011'`, `$env:WELLNEXA_STATE='.state/demo'` and, only for synthetic demo work, `$env:WELLNEXA_DEMO='1'`. Never copy another worktree's database, key files or environment secrets.

You may commit your own changes on `agent/gemini-1`. Before committing inspect `git status --short`, `git diff` and staged paths. Stage explicit owned paths, never `git add .`. Use subject `[Gemini 1][G1-HEALTH] Describe the change` and trailer `Agent: Gemini 1`. Per-worktree Git identity is configured with an explicit AI-agent name and a non-deliverable agents.invalid address. Do not change global Git identity. Do not push or merge into main; report your commit SHA to Codex.

## Copy/paste launch prompt

> You are Gemini 1. Work on G1-HEALTH in the wt-gemini-1 worktree on agent/gemini-1. Read AGENTS.md, current TASKS.md and this TASK.md before edits. Follow the ordered checklist and exact owned files. Review inherited drafts; never assume they passed. Use synthetic data and isolate state. Complete one reviewable slice at a time, run relevant tests, update your HANDOFF.md and commit only your owned changes using the required agent/task subject and Agent trailer. Report the SHA, tests/skips and remaining blockers to Codex for REVIEW. Do not modify main, another agent's files, or silently decide pending product gates.
