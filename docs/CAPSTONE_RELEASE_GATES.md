# WellNexa capstone review branch: not cleared for production

The production branch, Render service and live Supabase project were not changed.
The review branch disables Vercel automatic deployment for its own branch name.

## Checks run in review

- The earlier capstone revision passed 77 Python tests and 10 launcher tests. The follow-up QA revision upgraded to Next.js 16.5.0 / React 19.3.1; npm audit reported zero known findings at the time of the check.
- Disposable PostgreSQL rehearsal covered additive reconciliation and preserved a synthetic legacy row, Alembic schema drift, SQLAlchemy/FastAPI patient registration and persisted lab record, audit retention and anonymization, and authorized private doctor review.
- Local demo and normal modes were tested in Chromium with separate disposable PostgreSQL databases. Demo sign-in and normal signup each reached the dashboard and survived reload; normal mode rejected demo sign-in.
- Local Chromium and an SMTP capture server verified pasted-address handling, verification, reset and sign-in. No hosted Resend inbox, live Storage settings, live schema, physical Android sync or deployed account counts were verified.
- PowerPoint is a review draft with editable diagrams and explicit placeholders for verified screens. It does not establish what is live.

## Block production until

1. Re-run dependency checks on the exact deployment build. The previous Next.js 14 audit blocker no longer appears after the upgrade; a dependency audit is not a security guarantee. Update the PPT version label and other environment-specific claims before presentation.
2. Rehearse migration and restore on an isolated copy of the actual schema with protected data. Database backup and private Storage backup are separate. Preserve encryption keys. Use the documented additive legacy reconciliation and confirm schema parity before stamping or upgrading. Live Supabase and hosting changes need separate approval.
3. Verify the actual host, exact browser origins, verified Resend sender, secure PostgreSQL connection, restricted DB roles, private storage, and staged normal-only startup. Rehearse sign-up, inbox verification/reset, login, OCR review/export and consent grant/revoke using only synthetic data. Provision and rehearse named doctor reviewer credentials before opening clinician onboarding.
4. Generate the final ERD, dictionary and screenshots from the verified application. Explain that session revocation is implemented; a remembered-device risk/step-up workflow is not. Nexa remains extractive reviewed-source retrieval with optional local reranking, not a validated pgvector or generative-RAG deployment.
