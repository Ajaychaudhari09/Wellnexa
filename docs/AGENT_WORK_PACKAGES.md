# Agent work packages

Read [FEATURE_AUDIT.md](FEATURE_AUDIT.md), [TASKS.md](../TASKS.md) and [AGENTS.md](../AGENTS.md) first. This is a written assignment, not evidence that external sessions are running.

## Responsibility split

- **Antigravity:** scope/contracts, frontend behavior, browser/accessibility evidence, client configuration, academic documentation.
- **OpenCode:** backend/data consistency, OCR, identity, AI integration, reminders, Windows/tooling, backend verification. Use high reasoning for these complex changes; the fast model is for small reviewed edits only.
- **Codex:** orchestrator/reviewer. Checks changes and evidence, returns precise corrections, controls TASKS.md. Does not write application fixes.

All file ownership is explicit in the root board. Read access is shared; write access is confined to the active row. The same agent may own a file in multiple rows, but must execute those rows sequentially. Two active tasks must never write the same file. Root dependency manifests belong to OpenCode. Frontend test dependencies needed by Antigravity are supplied through BE-01 or a coordinator-approved follow-up, not an unowned edit.

The new board supersedes APP-01/APP-02: their work is covered by UI-05 and BE-01. ORCH-01/02 remain queued, not completed. All new paths are relative to the standalone root.

## Execution waves and handoffs

1. **Start now:** Antigravity PLAN-01; OpenCode BE-01. Both can progress independently. Establish a committed, reviewed baseline containing coordination docs before creating worker worktrees; Codex does not automatically commit user changes.
2. **Isolation and first contracts:** ORCH-01 and ORCH-02. Then OpenCode BE-02 → BE-03. Antigravity may build UI-01 against frozen contracts while OpenCode implements them; real acceptance requires backend integration, not mocked success.
3. **Connected health/care:** OpenCode BE-04 → BE-05; Antigravity UI-02 → UI-03. Share reviewed API contracts before dependent changes.
4. **Assistant/reminders:** OpenCode BE-06 → BE-07; Antigravity UI-04. No model privacy change or real notification send is implicit.
5. **Completion evidence:** OpenCode BE-08; Antigravity UI-05 and ACADEMIC-01. Codex reviews every handoff. ACADEMIC-01 research/design drafting can start earlier after PLAN-01; descriptions of final behavior wait for evidence.

If a contract decision is unresolved, continue independent work and mark dependent acceptance pending. Do not silently choose a different product or broaden the task.

## PLAN-01 — Scope decisions and contracts

**Sources:** all audit source conflicts; AC-03–08; H09/H26/H30; PRE-03.

Deliver:
- A scope decision table: explicit source promise, current implementation, keep/change/defer proposal, acceptance criterion, and owner. Preserve current standalone architecture by default.
- A deduplicated SRS that cross-references all 100 audit IDs; separate the 32 supporting requirements, 8 NFR categories, 11 academic deliverables and 11 optional/future items.
- SCHEMA.md with current and proposed routes, request/response validation, error/status codes, IDs, timestamps/time zones, ownership, state transitions, versioning and migration obligations.
- Specific contracts for candidate-level OCR confirmation, authoritative weight/profile updates, dose quantities, condition history, consent/pass semantics, assistant provider/source provenance and delivery outcomes.
- DIAGRAM_ALIGNMENT.md mapping all 23 use cases, 21 class concepts and both activity diagrams. Record the s12/s13 image/title swap. Do not demand one class/table per pictured box.

**Decisions needing the user's product choice:** literal access-pass redemption versus direct grants; actual generative LLM/document RAG scope; SMTP alert channel; whether validated risk scoring is retained in the present PoC; acceptance of current stack/API/queue equivalents. Clinical ranges require qualified source review, not merely a coding-agent choice.

**Gate:** Codex reviews contracts before parallel dependent implementation. No original PDF/PPTX edits.

## BE-01 — Windows reproducibility and launcher

**Audit:** H01/H02; DOC-08 prerequisite; earlier APP-02.
- Reproduce a fresh Python 3.11 Windows install using locked dependencies. Ensure IANA time-zone data is declared/installed reliably; do not assume an OS zone database.
- Resolve interpreter precedence: explicit WELLNEXA_PYTHON, Windows .venv/Scripts/python.exe, POSIX .venv/bin/python, documented fallback.
- Handle missing interpreter/build executable, nonzero subprocess exit, termination signals and useful failure messages. Do not silently succeed when a child dies.
- Align README ports, environment variables and command examples. Distinguish demo state from ordinary account testing.
- Agree the frontend browser-test dependency/command with Antigravity before editing package manifests. Preserve lockfile consistency and avoid unrelated upgrades.
- Add focused environment/launcher regression checks; use disposable directories and stub child processes for launcher tests.

**Accept:** clean-install evidence, ZoneInfo works, typecheck/build pass, backend suite baseline restored, intentional scan skip clearly reported until Tesseract installed. Do not claim a scan test passed if it skipped.

## ORCH-01 — Client configuration

Retain the original requested model profiles, role definitions and three-step launch guide. Verify installed versions (OpenCode last observed 1.19.5). Use client-specific MCP configuration pointed at the respective worktree. Do not assume .vscode/mcp.json configures Codex or Antigravity; do not overwrite global settings. Do not invent automatic model routing or enabled providers. Document the scope of local processes versus cloud model calls.

**Accept:** parsed configs, valid client schema/model IDs where accessible, explicit setup instructions for unavailable clients, worktree-specific paths, no embedded secrets, instructions sourced from AGENTS.md.

## ORCH-02 — Worktree manager

- Windows PowerShell 5.1; positional init/status/sync/cleanup; Git root determined independently of caller cwd; quoted paths with spaces.
- Sibling wt-antigravity/wt-codex/wt-opencode and matching agent/* branches. Idempotent init; reject path/branch collisions.
- Allowlist copied local configuration; never overwrite destination config, copy patient state/keys, or duplicate uncommitted source changes.
- status is read-only; show branches, dirty counts, active worktrees and task table.
- sync merges committed local main into clean worktrees, skips dirty/in-progress operations, and aborts only conflicts it initiated; no auto-stash, force reset or rebase of shared work.
- cleanup only removes safe merged worktrees/branches, preserves ignored/untracked local content, and validates absolute paths before removal. Serialize manager mutations.
- Run all destructive cases in a disposable test repo. Then run only actual-repo status until baseline and active-agent coordination permit init/sync/cleanup.

**Accept:** repeat init; conflicting existing path; dirty sync; merge conflict recovery; ignored config preservation; unmerged branch protection; safe cleanup; exact Windows status command succeeds.

## BE-02 — Identity and access

**Audit:** AUTH-01–07; GOV-03; H32.
- Implement the retained email-verification requirement separately from clinician verification. Define one-use expiry/resend/throttle rules and what actions unverified patients can access.
- Keep current JWT cookie/refresh revocation, MFA and authorization behavior; add cross-role/cross-owner regression matrix.
- Make mail failure/retry behavior explicit; use a test transport. Verify reset flow with configured SMTP through mocks and separately report real transport validation.
- Address MFA recovery/security settings only through an agreed recovery contract; never bypass clinician/admin MFA.
- Avoid changing identity fields without a migration/data policy.

**Accept:** positive/negative verification, expiry/replay/resend, login/logout/refresh/reset, role escalation denial, doctor verification/MFA, foreign-owner denial; no secrets in logs.

## BE-03 — Document integrity and OCR

**Audit:** DOC-01–14, DOC-18; H03–07; MED-01.
- Add owner-scoped digest/deduplication with a safe duplicate response and race test.
- Support WEBP if retained; validate signature/decoded format, limits, corrupt/encrypted/oversized documents and decoder resource bounds.
- Implement durable extraction candidate IDs, detected values/source page and provenance, correction records and confirmed entity links.
- Add transactional, repeat-safe confirmation. Reloading/retrying a confirmed candidate must not create duplicate labs/prescriptions; report/document completion must be persistent.
- Preserve human confirmation; never automatically accept OCR output into health metrics.
- Add agreed report-type inference with explicit unknown/unsupported state.
- Test failure feedback, retry, stale leases, process interruption, delete-versus-worker races and transaction rollback.
- Evaluate supported PDF/image layouts against synthetic/consented fixtures and report accuracy/limitations; do not promise general handwriting recognition.

**Accept:** reproduce and close both demonstrated duplicate defects; reopen-confirm test; two-user isolation; crash/retry tests; scan tests really execute when Tesseract is available; originals remain encrypted.

## UI-01 — Report review

**Audit:** DOC-12–14, DOC-18; H17.
- Show original safely alongside candidate fields, or document a reviewed browser-safe preview design; retain download.
- Display durable queued/running/failed/needs-review/confirmed states from the contract, not only local component flags.
- Preserve corrections, show already confirmed candidates after reopening, prevent duplicate requests and provide retry/failure recovery.
- Keep empty/no-candidate/manual-entry paths usable.
- Verify resulting records, timeline and dashboard after confirmation.

**Accept:** real browser scenarios for original preview, edit/confirm/reopen, delayed extraction, errors, deleted documents and keyboard operation; final run against BE-03 rather than only mocks.

## BE-04 — Shared health data and lifecycle

**Audit:** PRO-01–10, MED-03–07, NUT-01–05, FIT-01–06, WEL-02/03/06, PRE-01/02; H08/H11–14/H22/H31.
- Define the authoritative current weight rule and ensure profile, latest log, BMI, calories and dashboard follow it. Preserve historical measurement dates.
- Add structured conditions/history only after contract review. Preserve allergies/lifestyle/goals.
- Implement history-preserving medicine edit/stop, quantity per dose with agreed units, refill/stock-change behavior and duplicate-safe dose logs.
- Provide queryable dose history; test date/time, future dose policy and DST edge cases.
- Persist meal plans/grocery lists if the accepted requirement expects reopening/cross-session continuity. Keep sources, allergens and limits explicit.
- Add profile update version/conflict handling; do not overwrite unrelated settings with stale form data.
- Define deletion behavior for linked records and make it transactional.
- Keep reviewed ranges empty rather than fabricate values; support approved metadata/normalization without guessing clinical cutoffs. Risk-model decisions remain under PLAN-01.

**Accept:** demonstrated 60→80 kg case follows the approved rule; units/dates/history stable; stock reversals and edits preserve audit/history; no cross-user records; data survives reload; meaningful regression checks for each changed path.

## BE-05 — Care and consent

**Audit:** CARE-01–09, GOV-01/02; H09/H10.
- Preserve appointment role/state checks and exact-slot conflicts; clarify duration/overlap if interval scheduling is required.
- Implement agreed privacy preferences and consent granularity, explicitly stating whether grants include future records.
- If access passes are retained, implement random secret storage/hashing, intended-recipient checks, 24-hour expiry, redemption/replay policy, revoke and audit. Otherwise record approved scope deviation; do not label direct grants as pass redemption.
- Ensure revocation applies to new reads, notes and any queued retrieval; define browser invalidation behavior.
- Keep admin clinical-content access excluded. Notes must target authorized existing records.

**Accept:** grant/deny/expiry/revoke/redeem/replay matrix as applicable; unauthorized note/read/appointment checks; data exposure tests; frontend contract supports clear status.

## UI-02 — Account, sharing and care

**Audit:** AUTH-03, CARE-08/09, GOV-02; H10/H11/H17.
- Build agreed email verification/resend/error states.
- Present consent scope, recipient, expiration and revoke behavior accurately. Implement pass UI only after the pass decision.
- Clear/refetch stale professional views when permissions change and handle forbidden/expired states clearly.
- Preserve MFA/admin/doctor flows and clear timezone hints.

**Accept:** patient/doctor/admin browser cases, expired/revoked access, verification failure/retry, authenticated session expiration, keyboard navigation; no backend edits.

## UI-03 — Integrated health experience

**Audit:** PRO/MED/NUT/FIT/WEL/DASH/PRE and CARE-09.
- Connect authoritative weight/conditions/history and explain data origin without misleading health claims.
- Expose medicine editing/stopping and dose history once supported; reflect stock quantities/units and adherence correctly.
- Preserve meal-plan/grocery state per contract; provide loading/empty/error states.
- Verify trend grouping by comparable name/unit and chronological measurement time.
- Test all 10 proposal module journeys, dashboard navigation and clinician summaries. Keep advanced personalization/future features out of scope.

**Accept:** typed build plus real user-flow evidence; reload persistence; date/unit accuracy; zero false success notifications when an API rejects a write.

## BE-06 — Assistant and safety

**Audit:** DOC-16, AI-01–07, WEL-01, H23–25.
- Distinguish deterministic extraction, model ranking and actual generated responses in the API.
- Implement only the agreed LLM/RAG scope. If authorized-document retrieval is retained, handle owner/consent filters before retrieval, document/candidate provenance, deletion/revocation, and untrusted document instructions.
- Keep personal data out of external providers unless the agreed consent/privacy contract permits it. Do not broaden the current public-only ranking boundary silently.
- Provide citations to actual supporting sources/records; abstain when unsupported; label fallback and model availability.
- Define conversation history/session semantics without treating unrelated previous messages as consent.
- Add a synthetic evaluation set covering grounding, unsupported questions, diagnosis/treatment refusal, prompt injection, sensitive-record leakage, emergency phrases, language/negation limitations and provider failure.
- Record source versions/review dates and deprecation policy.

**Accept:** deterministic tests plus separately labeled live provider checks; measured evaluation report; no invented clinical advice or proof of clinical safety from a few regex tests.

## UI-04 — Assistant presentation

**Audit:** AI-06/07, DOC-16.
- Display actual provider mode, evidence/citations and unavailable/fallback states.
- Explain per-question record use and show source-record links where authorized.
- Distinguish saved-history content from current permissions; clear history correctly.
- Present safety/referral states accessibly, with locale-sensitive content reviewed separately.

**Accept:** no blanket claim that a deterministic template is an LLM answer; source links work; error/retry/history/consent/safety rendering verified in browser.

## BE-07 — Reminders and notifications

**Audit:** REM-01–09; H14–16.
- Keep current in-app reminder behavior while implementing the agreed durable delivery channel.
- Use persisted delivery identity/outcomes and retries; prevent duplicate sends after restart; honor cancellation, record deletion, snooze, changed schedule and user preferences.
- Cover medicine, refill, appointment, checkup, lab, vaccination and wellness categories.
- Clarify missed/late reminders, local time/DST and stopped medicines. Decide whether off-app delivery is mandatory for each category.
- Isolate tests with a fake transport. Never send real email from automated tests or use real patient data.

**Accept:** application closed/reopened, restart, transient provider failure, repeated worker processing, cancel/revoke/delete races, correct due times and exactly-once user-visible outcome within the documented delivery model.

## BE-08 — Data, operations and verification

**Audit:** GOV-04–07; H08/H18–21/H29; NF-01/02/04–07.
- Add explicit schema versions/migration strategy with rollback/recovery planning before new state shapes ship.
- Define bounded reads/pagination/export limits and benchmark agreed dataset/concurrency thresholds.
- Verify deletion/reference cleanup, export correctness, audit minimization/retention, backup policy and anonymization.
- Test full database restoration with original encryption keys, key rotation and corrupted/wrong-key backup cases.
- Add CI for locked dependency setup, backend tests, typecheck/build, browser tests when available and Windows launcher/orchestration checks.
- Document actual deploy prerequisites and limitations. Do not call Docker/SMTP/TLS/Ollama deployment verified without exercising it.

**Accept:** reproducible CI output, migration/restore evidence, measured limits, no private data in logs, explicit operational gaps.

## UI-05 — Browser and accessibility acceptance

**Audit:** H17/H27; NF-03 and all UI-present I rows.
- Test all role portals using synthetic accounts, ordinary auth flows and separate demo mode.
- Include keyboard traversal, modal focus/escape/return, mobile navigation, account menus, chart text alternatives, contrast and clear validation errors.
- Cover upload→review→confirm→trend→share→revoke, prescription→schedule→dose→refill, nutrition/fitness/wellness→dashboard, reminders and assistant consent/history.
- Use isolated state and ports. Keep screenshots/traces in ignored output; document exact browser/version/viewport and failures.
- Coordinate root test dependencies through OpenCode; do not edit its manifests.

**Accept:** observed browser results, not a build-only claim; focused regression tests; unresolved accessibility findings remain open.

## ACADEMIC-01 — Academic evidence

Produce a current SRS, architecture/diagram alignment, ER model, DFD, wireframe/prototype evidence index, structured literature comparison, AI/OCR feasibility measurements and timeline/testing plan. Cross-reference all AC-01–11 items and mark unverified claims. Do not replace original supplied files or invent market/clinical citations. Research current external claims with primary sources. Confirm the team identity discrepancy with the user before proposing corrected names.

## Required handoff format for every task

1. Task ID, agent, model tier, baseline and branch/commit.
2. Owned paths changed; explicit confirmation that no unowned files were edited.
3. Requirement IDs satisfied, partial or blocked; contract changes and migrations.
4. Commands executed, exit status, test counts/skips, browser/live-service evidence.
5. Reproduction and regression proof for each fixed defect.
6. Remaining limitations and next dependency.
7. Request REVIEW from Codex. Do not mark DONE yourself, merge or push automatically.

Codex checks actual diffs and test evidence, returns corrections to the same owner, and updates the board. No future/optional feature enters implementation merely because it appears in the proposal.
