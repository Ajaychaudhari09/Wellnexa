# Archived task boards — historical only

No rows in this file authorize concurrent edits. Use root TASKS.md. Review findings remain relevant until verified fixed.

# WellNexa task board

## Current four-agent wave — 2026-12-01

This wave supersedes the start order and ownership of ALL earlier rows below. Earlier PLAN/BE/UI/SAFE/ORCH rows are historical backlog, not concurrent write authorization. Only these four worker assignments and Codex coordination are active. TODO means assigned, not launched. No earlier acceptance or safety requirement is waived.

| ID | Task | Assigned Agent | Model Tier | Branch | Status (TODO/IN_PROGRESS/REVIEW/DONE) | Owned Files | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G1-LOGIC | Validate healthcare dates, state transitions and data consistency | Gemini 1 | High reasoning | agent/gemini-1 | TODO | backend/health.py; backend/care.py; backend/schemas.py; tests/test_logic.py; docs/LOGIC_VALIDATION.md | Reproduce before fixing. Preserve valid historical health records. Coordinate contracts with Antigravity. |
| G2-SECURITY | Verify and harden authentication, encryption and privacy | Gemini 2 | High reasoning | agent/gemini-2 | TODO | backend/auth.py; backend/store.py; backend/backup.py; backend/main.py; backend/files.py; backend/ocr_worker.py; backend/education.py; backend/local_model.py; tests/test_security.py; tests/test_crypto.py; docs/SECURITY_VALIDATION.md | No patient data/key rotation. Preserve existing ciphertext and API compatibility. |
| OC-SETUP | Complete reproducible Python 3.11 setup and launcher verification | OpenCode | Reasoning; fast for bounded edits | agent/opencode | TODO | scripts.mjs; requirements.txt; requirements.lock; README.md; package.json; package-lock.json; tests/launcher.test.mjs; tests/test_environment.py; docs/SETUP_VALIDATION.md | Owns all dependency manifests. Supply agreed browser tooling to Antigravity. |
| AG-UI | Correct contracts and finish circled-area feedback and UI validation | Antigravity | High reasoning | agent/antigravity | TODO | SCHEMA.md; docs/SCOPE_DECISIONS.md; docs/SRS.md; docs/DIAGRAM_ALIGNMENT.md; frontend/src/main.tsx; frontend/src/care.tsx; frontend/src/feedback.tsx; frontend/src/feedback.css; frontend/src/patient.tsx; frontend/src/wellness.tsx; frontend/src/account.tsx; frontend/src/assistant.tsx; frontend/src/ui.tsx; tests/e2e/safety.spec.ts; playwright.config.ts; docs/UI_VALIDATION.md | First resolve six PLAN-01 review corrections below. Then complete SAFE-UI checklist. No backend/manifest writes. |

Codex owns AGENTS.md, TASKS.md and docs/AGENT_PROMPTS.md for coordination only. This checkpoint also ignores the local .venv311 environment; it must never be committed. No application coding is assigned to Codex.

### Handoff and integration

- Use the four priority prompts in docs/AGENT_PROMPTS.md. Each agent reads all context but writes only its current row.
- Start from the coordinator checkpoint commit. Separate worktrees are preferred; when sharing this directory do not switch branches, commit or run competing builds. Codex serializes integration.
- Gemini 1/2 can inspect and test current behavior immediately. Proposed interface changes wait for Antigravity's corrected contract and Codex review; existing defensive checks need no speculative rewrite.
- Read-only access across ownership is allowed. Request any cross-file fix through Codex; do not edit another agent's files. Shared backend changes need an integrated regression run before acceptance.
- Submit ID, branch/baseline, owned paths changed, reproduced defects, exact commands/results/skips, remaining gaps and request REVIEW. No self-DONE, automatic merge or push. A checkpoint commit does not certify unfinished drafts.
- All four tasks are independent assignments; external sessions have not been launched by writing this board.

All paths are relative to this standalone repository root. These are written assignments for external sessions; TODO does not mean an agent has been launched.

Read [feature audit](docs/FEATURE_AUDIT.md), [work packages and acceptance checks](docs/AGENT_WORK_PACKAGES.md), and [copy/paste prompts](docs/AGENT_PROMPTS.md).
The earlier APP-01/APP-02 rows are superseded by UI-05/BE-01. ORCH-01/02 are still pending.

| ID | Task | Assigned Agent | Model Tier | Branch | Status (TODO/IN_PROGRESS/REVIEW/DONE) | Owned Files | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PLAN-01 | Reconcile proposal/deck with standalone scope; freeze interfaces | Antigravity | High reasoning | agent/antigravity | REVIEW | SCHEMA.md; docs/SCOPE_DECISIONS.md; docs/SRS.md; docs/DIAGRAM_ALIGNMENT.md | Review 2026-12-01: draft delivered; correct inconsistent contracts before approval. See correction notes below. |
| BE-01 | Reproducible Windows setup, launcher and test prerequisites | OpenCode | High reasoning; fast only for bounded edits | agent/opencode | REVIEW | requirements.txt; requirements.lock; scripts.mjs; README.md; package.json; package-lock.json; tests/launcher.test.mjs; tests/test_environment.py | Review 2026-12-01: partial delivery; 4 launcher-selection tests pass, lifecycle tests and clean-install evidence pending. |
| ORCH-01 | Client model/MCP configuration and role prompts | Antigravity | High reasoning | agent/antigravity | TODO | opencode.json; .vscode/mcp.json; .codex/config.toml; .github/agents/planner.agent.md; .github/agents/implementer.agent.md; .github/agents/reviewer.agent.md; docs/orchestration.md | After PLAN-01; retain previous safety/client requirements. |
| ORCH-02 | Safe PowerShell worktree manager and tests | OpenCode | High reasoning | agent/opencode | TODO | scripts/orchestrate.ps1; scripts/tests/orchestrate.Tests.ps1 | After BE-01; test mutations in a disposable repository first. |
| BE-02 | Identity lifecycle, email verification and access regression checks | OpenCode | High reasoning | agent/opencode | TODO | backend/auth.py; backend/schemas.py; backend/store.py; backend/main.py; tests/test_auth.py | After PLAN-01 and BE-01; serialized backend work. |
| BE-03 | Durable document extraction and duplicate-safe confirmation | OpenCode | High reasoning | agent/opencode | TODO | backend/files.py; backend/ocr_worker.py; backend/health.py; backend/schemas.py; backend/store.py; tests/test_documents.py | After BE-02; highest-priority application integrity fixes. |
| UI-01 | Document review, preview, saved confirmation and recovery UI | Antigravity | High reasoning | agent/antigravity | TODO | frontend/src/patient.tsx; frontend/src/ui.tsx; frontend/src/main.tsx; tests/e2e/documents.spec.ts | Contract-gated; final verification after BE-03. No backend edits. |
| BE-04 | Consistent health values, conditions, medicines and wellness data | OpenCode | High reasoning | agent/opencode | TODO | backend/health.py; backend/schemas.py; backend/store.py; data/food.csv; data/reference_ranges.csv; tests/test_health_data.py | After BE-03; reviewed clinical data only; no invented ranges or models. |
| UI-02 | Identity, consent and care access UI | Antigravity | High reasoning | agent/antigravity | TODO | frontend/src/account.tsx; frontend/src/care.tsx; frontend/src/main.tsx; tests/e2e/access.spec.ts | After UI-01; agreed contracts first; final acceptance after BE-02 and BE-05. |
| BE-05 | Care grants, optional pass decision and privacy controls | OpenCode | High reasoning | agent/opencode | TODO | backend/care.py; backend/schemas.py; backend/store.py; tests/test_care.py | After BE-04; implement pass only if PLAN-01 retains that requirement. |
| UI-03 | Integrated health timeline, medicine history and wellness flows | Antigravity | High reasoning | agent/antigravity | TODO | frontend/src/patient.tsx; frontend/src/wellness.tsx; frontend/src/care.tsx; frontend/src/account.tsx; tests/e2e/health.spec.ts | After UI-02; final acceptance after BE-04 and BE-05. |
| BE-06 | Honest assistant modes, authorized retrieval and safety evaluation | OpenCode | High reasoning | agent/opencode | TODO | backend/education.py; backend/local_model.py; backend/seed.py; backend/schemas.py; backend/store.py; tests/test_education.py; tests/fixtures/education_cases.json | After BE-05; scope/model/privacy decision required first. |
| UI-04 | Assistant provenance, record consent and safe response presentation | Antigravity | High reasoning | agent/antigravity | TODO | frontend/src/assistant.tsx; frontend/src/ui.tsx; tests/e2e/assistant.spec.ts | After UI-03; final acceptance after BE-06. |
| BE-07 | Reliable reminder lifecycle and agreed delivery channel | OpenCode | High reasoning | agent/opencode | TODO | backend/notifications.py; backend/main.py; backend/health.py; backend/schemas.py; backend/store.py; .env.example; tests/test_reminders.py | After BE-06; SMTP requirement/scope decision first. No real mail sends in tests. |
| BE-08 | Data lifecycle, recovery, scale limits and CI verification | OpenCode | High reasoning | agent/opencode | TODO | backend/backup.py; backend/store.py; backend/main.py; tests/test_privacy.py; tests/test_recovery.py; tests/test_performance.py; .github/workflows/verify.yml; docs/OPERATIONS.md | After BE-07; include migration, deletion and key-recovery policies. |
| UI-05 | All-portal browser and accessibility acceptance | Antigravity | High reasoning | agent/antigravity | TODO | frontend/src/main.tsx; frontend/src/ui.tsx; frontend/src/styles.css; playwright.config.ts; tests/e2e/portals.spec.ts; docs/UI_QA.md | After UI-04; OpenCode owns root package manifests and installs agreed test dependencies. |
| ACADEMIC-01 | Finish Semester-I evidence and current design documentation | Antigravity | High reasoning | agent/antigravity | TODO | docs/SRS.md; docs/DIAGRAM_ALIGNMENT.md; docs/ACADEMIC_DELIVERABLES.md; docs/LITERATURE_REVIEW.md; docs/ER_MODEL.md; docs/DATA_FLOW.md; docs/FEASIBILITY.md; docs/DELIVERY_PLAN.md | After PLAN-01; final update after tested implementation. Source PDF/PPTX remain read-only. |
| REVIEW-01 | Independent review, acceptance evidence and task coordination | Codex | Reasoning | main (coordination only) | IN_PROGRESS | AGENTS.md; TASKS.md; docs/FEATURE_AUDIT.md; docs/AGENT_WORK_PACKAGES.md; docs/AGENT_PROMPTS.md | No implementation fixes; no automatic merge/push; no false DONE from source presence. |

## Execution rules

- Latest user instruction 2026-12-01: Codex is orchestration/review only. SAFE-01 implementation was interrupted and is superseded by SAFE-UI and SAFE-BE below; it is NOT complete. Preserve the existing uncommitted drafts and review them before continuing. Finish PLAN-01/BE-01 corrections first, then prioritize these safety tasks before ORCH-01/02. Other queued rows sharing these files must remain inactive during this work.

| ID | Task | Assigned Agent | Model Tier | Branch | Status (TODO/IN_PROGRESS/REVIEW/DONE) | Owned Files | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SAFE-UI | Complete local circled-area feedback and healthcare UI validation | Antigravity | High reasoning | agent/antigravity | TODO | frontend/src/main.tsx; frontend/src/care.tsx; frontend/src/feedback.tsx; frontend/src/feedback.css; frontend/src/patient.tsx; frontend/src/wellness.tsx; frontend/src/account.tsx; frontend/src/assistant.tsx; frontend/src/ui.tsx; tests/e2e/safety.spec.ts; playwright.config.ts; docs/UI_VALIDATION.md | After PLAN-01 corrections; adopt unverified drafts. Copy/download only; no automatic AI transmission. |
| SAFE-BE | Complete Python setup evidence, module logic/security tests and cryptography hardening | OpenCode | High reasoning | agent/opencode | TODO | backend/health.py; backend/store.py; backend/care.py; backend/schemas.py; backend/auth.py; backend/files.py; backend/ocr_worker.py; backend/education.py; backend/local_model.py; backend/main.py; backend/backup.py; tests/test_safety.py; tests/test_crypto.py; docs/VALIDATION.md; requirements.txt; requirements.lock; package.json; package-lock.json | After BE-01 corrections; adopt unverified drafts. Preserve data/key compatibility and enforce all rules server-side. |

- Start Antigravity PLAN-01 and OpenCode BE-01. Follow the dependency waves in AGENT_WORK_PACKAGES.md.
- Edit only paths in your active assigned row. Reading other files is allowed.
- Repeated ownership by the same agent requires sequential tasks; never run overlapping edits in parallel.
- Codex alone updates this board and reviews acceptance evidence. Workers request REVIEW; source presence does not mean DONE.
- Contract-dependent implementation waits for agreed SCHEMA.md contracts. Pending product choices must be recorded, not guessed.
- Root package manifests belong to OpenCode. Antigravity requests test dependencies through the coordinator.
- Preserve both supplied PDF/PPTX files as read-only requirements inputs.
- Use isolated worktrees/state/ports when available. Until then, use disjoint paths and serialize Git mutations.
- Supply these coordination documents to each worktree before work begins; no automatic commit, merge, push, reset or cleanup.
- Handoffs include task ID, branch/baseline, changed owned files, requirement IDs, exact checks/results and unresolved limitations.

## Review corrections — 2026-12-01

Both first tasks have delivered changes, but neither is accepted as DONE. Next tasks remain queued; finish these corrections within existing ownership.

- **Antigravity / PLAN-01:** Reconcile `confirmed_record_id` in DIAGRAM_ALIGNMENT.md with `linked_record_id` in SCHEMA.md; reconcile medicine `completed` state with the schema's active/stopped enum. Choose one duplicate-upload response instead of freezing “409 or 200”. Specify the confirmation response schema, mutually exclusive lab/prescription inputs, and rejection of an idempotency key reused with a different payload. Label unresolved product choices and affected contracts as pending rather than frozen. Correct SRS's reference to nonexistent SCHEMA section 2.6. Return the corrected four documents for review; no application edits. ORCH-01 remains next after acceptance.
- **OpenCode / BE-01:** The added tzdata declarations and Windows interpreter selection are present. Independently ran `node --test tests/launcher.test.mjs`: **4 passed**. These test selection only, not launcher execution. Add the assigned stub-process checks for missing executable/spawn error, failed build, nonzero child exit, signal termination/shutdown and paths containing spaces. Supply fresh locked-install, ZoneInfo, backend pytest (including skips), typecheck and build evidence. README is unchanged; verify/update interpreter override, fallback and Windows startup instructions as required. Return evidence for review. ORCH-02 remains next after acceptance.

This review changed only TASKS.md. It did not implement worker corrections or certify full application behavior.

## Interrupted SAFE-01 handoff — not verified

- Python 3.11.16 was installed through uv; `.venv/Scripts/python.exe --version` independently confirms 3.11.16. The environment already existed when creation was attempted; fresh-install acceptance is still pending.
- Backend drafts: health.py rejects a dose scheduled later today; store.py validates rotation-key IDs/key sizes and prevents signing/data key reuse. Neither change has completed regression verification.
- Frontend drafts: care.tsx adds future-time input minimums and disables expired approvals; main.tsx mounts feedback.tsx/feedback.css for drawing an area and copying/downloading a JSON request. No completed typecheck, build or browser result is claimed for these drafts. No screenshot is captured.
- The interrupted verification command may have partially run; its results were not received. Re-run relevant checks and report actual outcomes.

## SAFE-UI acceptance and correction checklist

### PLAN-01 re-review — 2026-12-01 (corrections required)

PLAN-01 remains REVIEW. The naming/enum fixes, SRS section reference, primary duplicate-upload response and confirmation response additions are present. Antigravity must fix these remaining contract issues in its four existing owned documents before SAFE-UI starts:

1. **Blocking — SCHEMA.md §2.4:** The new rule rejects completion when `slot > now()` AND when `slot <= now()`, making completion impossible. Reject approval when `slot <= now()`; allow completion when `slot <= now()` only from an authorized eligible state. Keep rejection of early completion. Include before/equal/after boundary cases.
2. **Incorrect defect claim — SCHEMA.md §1.1:** Current care.tsx converts device-local input with `new Date(value).toISOString()`; care.py uses aware `timestamp()` and epoch `now()`. Different display zones do not establish an incorrect instant comparison. Document existing device-zone input conversion as CURRENT; require a concrete reproduction for any claimed timezone bug. Specify one input-zone policy rather than “explicit offset or profile timezone”.
3. **Incorrect baseline — H31:** health.py already rejects future `measured_at.timestamp()` and mismatched profile-local dates. Keep instant comparison; do not replace it with wall-clock-only comparison, which is ambiguous during DST fallback. The dose guard exists in the interrupted, unverified draft; distinguish baseline absence from draft presence and request regression evidence.
4. **Remaining ambiguity — DIAGRAM_ALIGNMENT.md activity diagram I:** Duplicate response still says `200`/`409`; reconcile to the chosen `409` contract.
5. **Gate D mismatch:** SCOPE_DECISIONS.md and SRS still call it a deferral/decision, while the handoff claims PENDING USER DECISION. Mark the product scope choice pending consistently; retain the prohibition on invented clinical thresholds regardless of that choice.
6. **Confirmation example and replay order — SCHEMA.md §3.1:** The example item still contains both lab and prescription despite the XOR rule. Supply valid separate examples, require nonempty bounded items and owner/document/candidate matching, and check same-key/different-payload conflict BEFORE the replay-success branch. Explicitly define the response for changed values submitted for an already-confirmed candidate under a new key so edits cannot silently appear saved.

Acceptance: return corrected document locations and a small contract boundary/replay table. No application code changes. Codex will re-review; do not freeze these contradictory rules for OpenCode.

1. Review the inherited code before extending it. Circle with mouse/touch; provide a keyboard section-selection alternative; Cancel/Escape, redraw, scrolling/resizing and navigation must leave no stuck overlay or stale selection.
2. Export action (edit/remove/change/upgrade/validate/verify), instructions, page/role and structural area coordinates/selector. Show the exact payload before copy/download. Never silently include DOM text, form values, patient IDs, cookies, tokens or screenshots. Clearly say the packet contains location metadata, not a page image; never claim direct agent delivery.
3. Verify downloaded JSON and clipboard success/failure, review consent resets after changes, focus restoration, mobile overflow, and route/account changes. Use only synthetic data. Include browser evidence at desktop/mobile sizes.
4. Verify appointment/reminder future-time controls and stale approval buttons, while showing server errors if time passes between opening and submitting. Cover timezone/day boundaries and required/invalid values across profile, records, medicines, nutrition, fitness, wellness, assistant, sharing and admin screens. Do not prohibit valid historical health records.
5. Run typecheck/build and focused browser tests. Record a module-by-module pass/fail/not-tested matrix in docs/UI_VALIDATION.md. Coordinate root test dependencies with OpenCode. Return REVIEW, not DONE.

## SAFE-BE acceptance and correction checklist

1. Complete BE-01 evidence using Python 3.11, locked dependencies and isolated synthetic state. Preserve other agents' launcher/dependency changes; report Tesseract and any skipped tests accurately.
2. Test existing appointment guards: past/now booking, naive timestamp, year limit, rounding, timezone offsets, duplicate slot, expired approval, premature completion, invalid transition and foreign-owner mutation. Appointment expiry checks already exist: reproduce before rewriting.
3. Across every existing module test required fields, bounds/nonfinite values, date/time rules, ownership/roles, retry/double-submit behavior and deletion/reference consistency. Historical lab/health logs are valid; future completed observations/doses are not. Verify profile timezone, nutrition/allergies, medicine stock/reversals, reminder snooze/dismiss, OCR limits, sharing expiry/revocation and assistant consent boundaries. Fix reproducible defects; list unresolved requirements explicitly.
4. Review AES-GCM encryption already present: randomized nonces, authenticated owner/record context, tamper/wrong-key rejection, old-key decryption, rotation configuration, independent signing keys, encrypted originals and authenticated backup/restore. Test the inherited validation change against existing key configurations before accepting it. Never rotate/delete actual user keys or patient data. Do not invent cryptographic algorithms.
5. Test authentication/MFA/session revocation, CSRF, cross-role/owner denial, upload validation, unsafe model destinations, API no-store and sensitive-output handling. Document plaintext metadata, Windows filesystem/key protection and HTTPS deployment prerequisites. Passing tests does not certify clinical safety, cybersecurity immunity or regulatory compliance.
6. Write docs/VALIDATION.md: each module/rule, test evidence, result and remaining gap. Include exact commands/results, dependency/security checks and limitations. Use current authoritative sources for security recommendations. Return REVIEW with a small, attributable diff; do not merge or push.

The attached 48-module proposal is an expansion, not evidence of existing features. Audit current modules first; do not rebuild the product into four applications or delete purported generic features without finding them in this repository and obtaining a scoped assignment.
