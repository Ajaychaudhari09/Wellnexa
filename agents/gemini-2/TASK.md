# Gemini 2 — G2-SECURITY

## Working location

Open `C:\Users\AJAY CHAUDHARI\OneDrive\Downloads\wt-gemini-2` as the project, not this task folder. Branch: `agent/gemini-2`. This tracked folder holds instructions and your handoff; application files remain at their normal paths in your separate worktree.

Read root AGENTS.md, TASKS.md, agents/README.md, agents/FEATURE_OWNERSHIP.md and docs/FEATURE_AUDIT.md. Current TASKS.md ownership overrides historical prompts and archived boards.

## Mission

Identity, cryptography, privacy and data lifecycle. 14 feature items: identity/access and governance. Security review also applies across all modules through owner-specific correction requests.

## Owned files

- `backend/auth.py`
- `backend/store.py`
- `backend/backup.py`
- `backend/main.py`
- `tests/test_security.py`
- `tests/test_crypto.py`
- `docs/SECURITY_VALIDATION.md`
- `agents/gemini-2/HANDOFF.md`

Read access is shared. Do not edit TASK.md, root coordination or another agent's paths; request changes from Codex. Sharing a feature does not grant shared-file ownership.

## Ordered work and acceptance

1. Review inherited store.py key-validation changes without changing real keys or patient data. Test nonce randomness, tampering, wrong key/context/owner, rotation compatibility, malformed configuration, key separation and authenticated backup/restore.
2. Verify authentication, MFA, session refresh/reuse/revocation, cross-role/owner denial, CSRF, API no-store and sensitive output. Preserve Argon2id/AES-GCM rather than inventing cryptography.
3. Implement missing identity/privacy lifecycle requirements only after reviewed contracts. You own storage and migrations; provide additive, tested changes requested by Gemini 1/3. Never erase or rotate production/local user data as a test.
4. Read other agents' code for security review, but return findings to their owner. Ask Gemini 1 for request schema/care changes, Gemini 3 for upload/retrieval fixes, OpenCode for dependencies.
5. Document plaintext metadata, Windows ACL/key separation, HTTPS and recovery prerequisites. Report exact tests and gaps; do not claim regulatory certification or complete cybersecurity.

## Local run and commit

Use your own `.venv`, `node_modules` and `.state/demo`. Set `$env:PORT='8012'`, `$env:WELLNEXA_STATE='.state/demo'` and, only for synthetic demo work, `$env:WELLNEXA_DEMO='1'`. Never copy another worktree's database, key files or environment secrets.

You may commit your own changes on `agent/gemini-2`. Before committing inspect `git status --short`, `git diff` and staged paths. Stage explicit owned paths, never `git add .`. Use subject `[Gemini 2][G2-SECURITY] Describe the change` and trailer `Agent: Gemini 2`. Per-worktree Git identity is configured with an explicit AI-agent name and a non-deliverable agents.invalid address. Do not change global Git identity. Do not push or merge into main; report your commit SHA to Codex.

## Copy/paste launch prompt

> You are Gemini 2. Work on G2-SECURITY in the wt-gemini-2 worktree on agent/gemini-2. Read AGENTS.md, current TASKS.md and this TASK.md before edits. Follow the ordered checklist and exact owned files. Review inherited drafts; never assume they passed. Use synthetic data and isolate state. Complete one reviewable slice at a time, run relevant tests, update your HANDOFF.md and commit only your owned changes using the required agent/task subject and Agent trailer. Report the SHA, tests/skips and remaining blockers to Codex for REVIEW. Do not modify main, another agent's files, or silently decide pending product gates.
