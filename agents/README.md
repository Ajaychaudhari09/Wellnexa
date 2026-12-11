# Five-agent workspace guide

The folders in `agents/` are tracked task/handoff folders, not separate copies of the app. The five sibling **Git worktrees** contain independent full working copies and indexes while sharing repository history. Open the appropriate worktree in each external AI tool.

| Agent | Open this sibling folder | Branch | Task folder | Demo port |
| --- | --- | --- | --- | --- |
| Gemini 1 | ../wt-gemini-1 | agent/gemini-1 | [gemini-1](gemini-1/TASK.md) | 8011 |
| Gemini 2 | ../wt-gemini-2 | agent/gemini-2 | [gemini-2](gemini-2/TASK.md) | 8012 |
| Gemini 3 | ../wt-gemini-3 | agent/gemini-3 | [gemini-3](gemini-3/TASK.md) | 8013 |
| OpenCode | ../wt-opencode | agent/opencode | [opencode](opencode/TASK.md) | 8014 |
| Antigravity | ../wt-antigravity | agent/antigravity | [antigravity](antigravity/TASK.md) | 8015 |

All paths are relative to the original `Wellnexa-main` directory at `C:\Users\AJAY CHAUDHARI\OneDrive\Downloads\Wellnexa-main`. Existing unrelated worktrees are preserved.

## Launch in three steps

1. Open each sibling folder in its intended external AI session. Gemini 1/2/3 are separate sessions even if using the same client. Do not open the original main workspace for worker implementation.
2. Paste that agent's launch prompt from its TASK.md. Install dependencies separately in its own worktree using Python 3.11 and the committed lockfile. Use the assigned port and local .state directory. No secrets, keys, databases, node_modules or virtual environments were copied.
3. Work on one reviewable slice; run relevant tests; update that agent's HANDOFF.md; commit owned files and send the SHA to Codex. External sessions are not automatically launched by this setup.

## How agents commit

Per-worktree Git configuration sets a transparent AI-agent author/committer identity (for example `WellNexa Gemini 1 (AI agent)`, `gemini-1@agents.invalid`). These are local attribution identities, not GitHub accounts or email destinations. Existing main/global identity is unchanged.

Use explicit file paths, not `git add .` or `git add -A`. Example for Gemini 1:

```powershell
git status --short
git diff -- backend/health.py tests/test_logic.py
git add -- backend/health.py tests/test_logic.py agents/gemini-1/HANDOFF.md
git diff --cached --check
git diff --cached --name-only
git commit -m "[Gemini 1][G1-HEALTH] Reject invalid dose transitions" -m "Agent: Gemini 1"
git log -1 --format="%h %an <%ae> %s"
```

Stage only files actually changed and assigned to your row. Include commands/results/skips in HANDOFF.md. Its commit-SHA field may list previous implementation commits; report the final handoff commit in chat to avoid a self-referential hash.

Agent commits are permitted on their own branches. They are not approved releases. No worker pushes, merges to main, resets, cleans, removes worktrees, changes global Git identity or marks its task DONE. No commit of patient data, keys, secrets, build output or environments.

## Preventing integration breakage

- File ownership is disjoint in the current board. Feature leadership is separate from write permission: Gemini 3 requests schemas/storage from Gemini 1/2; Antigravity requests APIs from backend owners; everyone requests dependencies from OpenCode.
- Corrected SCHEMA contracts require Codex review before dependent implementation. A new worktree contains the committed baseline only; it does not include someone else's uncommitted changes.
- Notify Codex of prerequisite SHAs. Codex reviews those first, integrates in dependency order, and updates clean worker branches with approved changes. Do not cherry-pick or merge arbitrary sibling work.
- Main remains the coordinator workspace. Its pending SCHEMA.md edit must be reconciled before any conflicting integration.
- Acceptance requires relevant regression checks plus an integrated backend suite, typecheck/build and applicable browser checks after combining branches. Worktree isolation alone cannot guarantee compatibility.
- This setup adds no enforcement hooks: ownership and review gates are explicit operating rules. Codex checks diffs for violations. No claim of conflict-proof or automatically safe merges.

## Feature counts

[FEATURE_OWNERSHIP.md](FEATURE_OWNERSHIP.md) lists every one of the 100 audited acceptance items exactly once by feature lead. There are 10 original core modules; the proposed 48-module expansion is separate and not implemented scope. The historical 70 implemented / 20 partial / 10 missing counts require fresh validation as agents work.

Pending product choices (access-pass semantics, LLM/RAG scope, notification channels and validated clinical risk scoring) remain pending. Do not invent requirements or clinical cutoffs to fill those gaps.
