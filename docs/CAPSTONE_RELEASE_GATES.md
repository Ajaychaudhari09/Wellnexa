# WellNexa capstone review branch: not cleared for production

The production branch, Render service and live Supabase project were not changed.
The review branch disables Vercel automatic deployment for its own branch name.

## Checks run in review

- 77 Python tests, 10 Node launcher tests, TypeScript and Next.js production build passed.
- Disposable PostgreSQL rehearsal covered additive reconciliation and preserved a synthetic legacy row, Alembic schema drift, SQLAlchemy/FastAPI patient registration and persisted lab record, audit retention and anonymization, and authorized private doctor review.
- Local demo and normal modes responded over HTTP from separate databases; demo had synthetic accounts, normal did not, and normal rejected the demo shortcut.
- Email validation used a local loopback mail sink and mocks. No hosted Resend inbox, private Storage settings, live schema, browser visual flows, Android device sync or deployed account counts were verified.
- PowerPoint is a review draft with editable diagrams and explicit placeholders for verified screens. It does not establish what is live.

## Block production until

1. Resolve the frontend dependency audit. On this branch, `npm audit --omit=dev` reported one critical Next.js and one high PostCSS finding and proposed an upgrade to Next.js 16.5.0. The review branch retains the existing Next.js 14 line; do not merge or deploy it until a supported version and browser regression checks are approved and verified.
2. Rehearse migration and restore on an isolated copy of the actual schema with protected data. Database backup and private Storage backup are separate. Preserve encryption keys. Use the documented additive legacy reconciliation and confirm schema parity before stamping or upgrading. Live Supabase and hosting changes need separate approval.
3. Verify the actual host, exact browser origins, verified Resend sender, secure PostgreSQL connection, restricted DB roles, private storage, and staged normal-only startup. Rehearse sign-up, inbox verification/reset, login, OCR review/export and consent grant/revoke using only synthetic data. Provision and rehearse named doctor reviewer credentials before opening clinician onboarding.
4. Generate the final ERD, dictionary and screenshots from the verified application. Explain that session revocation is implemented; a remembered-device risk/step-up workflow is not. Nexa remains extractive reviewed-source retrieval with optional local reranking, not a validated pgvector or generative-RAG deployment.
