# OpenCode — OC-TOOLING

## Working location

Open `C:\Users\AJAY CHAUDHARI\OneDrive\Downloads\wt-opencode` as the project, not this task folder. Branch: `agent/opencode`. This tracked folder holds instructions and your handoff; application files remain at their normal paths in your separate worktree.

Read root AGENTS.md, TASKS.md, agents/README.md, agents/FEATURE_OWNERSHIP.md and docs/FEATURE_AUDIT.md. Current TASKS.md ownership overrides historical prompts and archived boards.

## Mission

Reproducible setup, test infrastructure and local orchestration. Cross-cutting infrastructure for all 100 items, not additional healthcare features.

## Owned files

- `scripts.mjs`
- `requirements.txt`
- `requirements.lock`
- `README.md`
- `package.json`
- `package-lock.json`
- `tests/launcher.test.mjs`
- `tests/test_environment.py`
- `docs/SETUP_VALIDATION.md`
- `scripts/orchestrate.ps1`
- `scripts/tests/orchestrate.Tests.ps1`
- `opencode.json`
- `.vscode/mcp.json`
- `.codex/config.toml`
- `.github/agents/planner.agent.md`
- `.github/agents/implementer.agent.md`
- `.github/agents/reviewer.agent.md`
- `docs/orchestration.md`
- `.github/workflows/verify.yml`
- `agents/opencode/HANDOFF.md`

Read access is shared. Do not edit TASK.md, root coordination or another agent's paths; request changes from Codex. Sharing a feature does not grant shared-file ownership.

## Ordered work and acceptance

1. Finish OC-SETUP/BE-01 acceptance. Python 3.11.16 exists on the host; independently install locked dependencies in this worktree's own .venv. Check ZoneInfo and preserve dependency/lock consistency.
2. Inspect current launcher edits and test explicit interpreter override, Windows/POSIX selection, paths with spaces, missing binaries, failed build/spawn, nonzero exits and signals/shutdown using stubs. Update exact startup instructions and evidence.
3. Own all root manifests and supply agreed browser/test dependencies to other agents through reviewed commits. Do not run concurrent installs/builds in their worktrees.
4. Then implement the requested safe PowerShell worktree manager, adjusted for the five actual worktrees. Never auto-delete/overwrite them. Test init/status/sync/cleanup mutations only in a disposable repository first; retain dirty/conflict/ignored-file protections.
5. Configure model/MCP clients only using verified installed schemas and available provider IDs. Each client targets its own worktree. Keep secrets out of Git. Add CI only after local tests work; report skips and environment limits honestly.

## Local run and commit

Use your own `.venv`, `node_modules` and `.state/demo`. Set `$env:PORT='8014'`, `$env:WELLNEXA_STATE='.state/demo'` and, only for synthetic demo work, `$env:WELLNEXA_DEMO='1'`. Never copy another worktree's database, key files or environment secrets.

You may commit your own changes on `agent/opencode`. Before committing inspect `git status --short`, `git diff` and staged paths. Stage explicit owned paths, never `git add .`. Use subject `[OpenCode][OC-TOOLING] Describe the change` and trailer `Agent: OpenCode`. Per-worktree Git identity is configured with an explicit AI-agent name and a non-deliverable agents.invalid address. Do not change global Git identity. Do not push or merge into main; report your commit SHA to Codex.

## Copy/paste launch prompt

> You are OpenCode. Work on OC-TOOLING in the wt-opencode worktree on agent/opencode. Read AGENTS.md, current TASKS.md and this TASK.md before edits. Follow the ordered checklist and exact owned files. Review inherited drafts; never assume they passed. Use synthetic data and isolate state. Complete one reviewable slice at a time, run relevant tests, update your HANDOFF.md and commit only your owned changes using the required agent/task subject and Agent trailer. Report the SHA, tests/skips and remaining blockers to Codex for REVIEW. Do not modify main, another agent's files, or silently decide pending product gates.
