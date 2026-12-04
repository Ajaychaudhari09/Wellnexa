# WellNexa: what changed and what is live

## Start here

- Source snapshot: `c52185116b1ab20abdce812ea00236be8dc01c0c`, branch `review/wellnexa-capstone-hardening`. The included code is the review candidate, not a production database backup or the version currently live.
- `WELLNEXA_CONVERSATION.md`: the visible project conversation in this Dot chat, including earlier decisions and status updates. Private copy; remove it before sharing.
- `docs/capstone-v2/WellNexa_Presentation_2_Review.pptx`: use this review deck, not older decks in the repo. Candidate diagrams and dictionary are not verified against the live schema. Replace planned GUI illustrations with screenshots from a verified build.
- Build and run: start with `README.md`; for hosting read `RENDER_SETUP.md` and `migrations/README.md`. Real secret values, local state, dependency folders and patient records from the live service were not collected for this ZIP.

## Production recheck, December 4, 2026

The public Vercel page is serving its older frontend bundle and the Render backend it uses reports `demo: true`. Render lists `670aa36999b4ea0df9139864e1cd7869d33d00ea` as live. None of the commits below are present in that live backend. That rules out this branch's code as the cause of the current live login problem, but does not establish the cause. Demo mode alone does not explain an invalid-email or sign-in message. The live auth code can reject a malformed address, a duplicate address, a missing doctor registration number, or invalid sign-in details separately. An email looking right does not prove account creation completed or that a verification email was sent. No production account was created, used, or changed for this check.

## Change log

- `33a092b`: PostgreSQL/SQLAlchemy/Alembic release path, separate local PostgreSQL demo and normal modes, no demo or public admin in production, private doctor reviewer workflow, admin-only account and sign-in totals in local mode, Resend/Mailpit split and revised PPT/dictionary.
- `ed7a2ed`: fixed pasted email whitespace and verification ownership; typed medicine time inputs instead of incomplete free text; authenticated PDF preview and download; dashboard numeric handling; corrected PostgreSQL query parameter handling and updated Next.js.
- `c521851`: same-origin auth on Vercel and safer refresh/logout; database readiness and read-only production preflight; fixed OCR confirmation token length and retry behavior; corrected medicine stock and dose reversal; source-labeled per-100g nutrition and grocery replacement; corrected fitness aggregation and import deduplication; protected feedback and consent. Nexa uses lightweight local ranked retrieval over reviewed healthcare sources, with citations and safer abstention. A loopback Ollama option is disabled on the host. The synthetic QA set is not clinical validation.
- Verified on the candidate: 138 Python and 13 Node tests, TypeScript and production build, zero findings reported by npm audit at test time, disposable PostgreSQL migration rehearsal, and local browser auth and module checks. Live registration, mail, login, storage and migration were not verified.

## Safe path to normal mode online

1. Identify the same live Supabase database and private Storage bucket that contain existing accounts and uploads. Back up both separately, securely preserve decryption keys, and prove restoration in isolation. Do not stamp or reset the existing database or overwrite keys.
2. Rehearse the forward Alembic migration on the restore; validate least-privilege database roles and private file access. Check the Resend verified sender and production and local settings in the runbook.
3. Deploy the exact reviewed Render and Vercel revisions, normal-only, and verify readiness and revision before claiming success. Test a controlled signup, copied/typed email, email verification, reset, login after refresh, logout, and private OCR upload with synthetic data. Never use patient records to test a demo.
4. If the error is still reported, record the exact screen and message (Signup, Login, Verify Email, or after login); hide addresses, passwords, and codes before sharing a screenshot. Do not repeatedly register the same address or clear live account data as a workaround.
