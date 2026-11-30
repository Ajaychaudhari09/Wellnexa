# WellNexa task board

This board replaces the archived board. All paths are relative to this root; there is no `wellnexa-standalone/` prefix.
Assignments are ready for external agent sessions. TODO does not mean a session has been launched.

| ID | Task | Assigned Agent | Model Tier | Branch | Status (TODO/IN_PROGRESS/REVIEW/DONE) | Owned Files | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ORCH-01 | Lock actual standalone interfaces and configure agent clients | Antigravity | High reasoning | agent/antigravity | TODO | SCHEMA.md; opencode.json; .vscode/mcp.json; .codex/config.toml; .github/agents/planner.agent.md; .github/agents/implementer.agent.md; .github/agents/reviewer.agent.md; docs/orchestration.md | Read AGENTS.md. Document the standalone stack only. Verify installed OpenCode format and per-client MCP configuration. |
| ORCH-02 | Implement and verify Windows worktree isolation | OpenCode | Reasoning for design/debugging; fast for routine work | agent/opencode | TODO | scripts/orchestrate.ps1; scripts/tests/orchestrate.Tests.ps1 | Implement init/status/sync/cleanup; validate mutations in a disposable repository first. |
| APP-01 | Improve reproducible accessibility and responsive defects in portal shells | Antigravity | High reasoning | agent/antigravity | TODO | frontend/src/main.tsx; frontend/src/ui.tsx; frontend/src/styles.css | After ORCH-01; verify keyboard navigation, focus, dialogs, desktop/mobile layouts and all three portal shells. |
| APP-02 | Improve Windows launcher reliability and startup instructions | OpenCode | Reasoning for diagnosis; fast for bounded fixes | agent/opencode | TODO | scripts.mjs; tests/launcher.test.mjs; README.md | After ORCH-02; verify Windows/POSIX venv selection, Python override, spawn errors, exit codes and documented ports. |
| REVIEW-01 | Review worker changes, enforce ownership and verify acceptance | Codex | Reasoning | main (coordination only) | IN_PROGRESS | AGENTS.md; TASKS.md | Do not implement worker fixes. Report corrections to the responsible agent. No automatic merge or push. |

## ORCH-01 acceptance
- SCHEMA.md must cite actual backend models/routes and frontend interfaces; distinguish current behavior from proposed changes.
- Configure explicit planning versus fast execution models with `instructions: ["AGENTS.md"]`; do not embed secrets or assume a model is available.
- Filesystem/git MCP servers must target each client's own worktree. VS Code MCP configuration alone does not configure other clients.
- Document Antigravity configuration without silently overwriting user settings. Explain explicit role-file use in Codex sessions.
- docs/orchestration.md must give three top-level launch steps, baseline prerequisites, model selection, and review handoff.

## ORCH-02 acceptance
- Support Windows PowerShell 5.1, paths containing spaces, explicit Git exit-code handling, and serialized manager mutations.
- Resolve this Git root from the script location. Create sibling wt-antigravity, wt-codex, wt-opencode on corresponding agent/* branches.
- init must be idempotent, reject conflicting directories/registrations, and copy only allowlisted ignored local config without overwrite.
- Do not copy databases, application edits, dependencies, build output or keys into other worktrees.
- status must be read-only and show branches, worktrees, dirty-file counts and this board, including before init.
- sync must merge committed local main only into clean branches, skip dirty/in-progress operations, and safely abort only conflicts it initiated. No auto-stashing or history rewriting.
- cleanup must preserve unmerged work, locked worktrees and local/ignored files; validate absolute paths and use safe branch deletion.
- Test repeat init, dirty sync refusal, conflict recovery, config preservation, unmerged cleanup refusal, and safe merged cleanup in a disposable repo.
- Then run `powershell -ExecutionPolicy Bypass -File .\scripts\orchestrate.ps1 status` here. Do not run real mutating operations while another agent is editing.

## Application acceptance and review
- APP-01: report each reproduced defect; run `npm run typecheck` and `npm run build`; record actual browser/keyboard checks.
- APP-02: use native `node:test` and run `node --test tests/launcher.test.mjs`; tests must not start real services or alter patient state.
- No backend feature rewrite is assigned. Report backend findings to Codex for explicit ownership before editing.
- Each worker reports changed paths, baseline/commit, test commands and outcomes, and unresolved issues.
- Codex checks ownership, contracts and relevant regression results before marking DONE.
- Keep TODO/IN_PROGRESS/REVIEW/DONE accurate. Model access, build success, browser validation and deployment are not assumed.
