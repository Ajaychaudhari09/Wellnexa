# WellNexa hosted release | Vercel, Render, Supabase

One Next.js/FastAPI application. The production web app has patient and doctor sign-in only. Demo data, demo shortcuts and the administrator console are local-only. Do not approve live doctors by editing Supabase tables manually; provision the private reviewer workflow below before enabling live doctor onboarding.

## Before changing anything

1. Identify the current Render backend URL, Vercel frontend, Supabase database and bucket. Do not assume that a green /health verifies the database, email, privacy, or accounts.
2. Back up PostgreSQL and private Storage objects separately. Save the existing data-key mapping securely. Prove restoration on an isolated environment. A Supabase database backup alone omits original Storage files.
3. Rehearse reviewed, forward-only schema changes against an isolated restore before applying them. Run the release cutover only with explicit approval. Do not recreate existing databases, delete tables, rotate keys blindly, or copy local accounts/secrets to production.
4. Run reviewed Alembic migrations separately. The review branch verifies the database revision at startup and does not apply PostgreSQL DDL. The runtime DB role should have only the documented application permissions, including SELECT on public.alembic_version.

## Which service owns the connection

- Vercel's `NEXT_PUBLIC_API_URL` and the actual public site point to **`https://wellnexa.onrender.com`**. Render's **`wellnexa`** service is the backend for this site. The previous Blueprint and root example named the separate `wellnexa-api` service. Do not duplicate the backend or re-sync an existing Blueprint to rename resources.
- FastAPI handles signup, login, and session cookies. Next.js forwards the small `/api/auth/*` requests to FastAPI, while the other API routes and uploads use the API origin. Next.js does not need a Supabase client, API key, or database connection.
- Render injects runtime settings into the Docker process. The .env files are intentionally excluded from the image. A setting in a Windows .env, in Vercel, on `wellnexa-api`, or in an unlinked Render environment group cannot configure `wellnexa`.
- Canonical key: `DATABASE_URL`. For existing setups the server also recognizes `SUPABASE_DB_URL` and `POSTGRES_URL` in production. Conflicting values stop startup. The DSN must identify the same Supabase project as the standard `SUPABASE_URL` project URL and use verified TLS. Error messages never include the URI.

## Production-only settings

Use placeholders below as guidance. Put actual values into the hosting dashboards, never Git or chat.

```env
ENVIRONMENT=production
WELLNEXA_ENV=production
WELLNEXA_DEMO=0
WELLNEXA_PUBLIC_URL=https://wellnexa.onrender.com
FRONTEND_URL=https://wellnexa-health.vercel.app
ALLOWED_ORIGINS=https://wellnexa-health.vercel.app
DATABASE_URL=<production-runtime-postgresql-url-with-sslmode-verify-full>
SUPABASE_URL=https://<production-project-ref>.supabase.co
SUPABASE_BUCKET_NAME=wellnexa-documents
SUPABASE_SERVICE_ROLE_KEY=<backend-only-storage-credential>
WELLNEXA_JWT_KEY=<existing-production-signing-key-or-new-key-for-empty-environment>
WELLNEXA_DATA_KEY=<existing-production-encryption-key>
WELLNEXA_KEY_ID=<current-production-key-id>
WELLNEXA_OLD_KEYS=<existing-production-key-map-if-applicable>
EMAIL_PROVIDER=resend
RESEND_API_KEY=<production-transactional-mail-credential>
RESEND_FROM=WellNexa <verified-sender@example.org>
```

Keep the bucket private. Keep database URLs, signing/encryption keys and storage credentials on the backend. Set Vercel's `NEXT_PUBLIC_API_URL` to the actual Render API origin, not a placeholder or the frontend URL. Vercel builds proxy only `/api/auth/*` through the frontend origin so session cookies are first-party; direct data and document requests still use the Render origin and must be on its explicit CORS allowlist. Verify tenant hostnames before cutover rather than guessing from service names. Explicitly list each trusted preview origin if one is needed; never allow arbitrary preview domains.

## Private encrypted report storage without a broad project key

For the WellNexa capstone deployment set `WELLNEXA_DOCUMENT_STORAGE=postgres`
on Render. Leave `SUPABASE_SERVICE_ROLE_KEY` **unset**. Original reports are
encrypted with the app data key and stored in the existing private PostgreSQL
`documents.body` column, using the restricted runtime login. Browsers download
through the owner-checked FastAPI endpoint; shared care records still require
explicit consent. No public bucket, signed bypass URL, or Supabase Storage API
credential is used. The existing empty private bucket is unchanged.

Startup checks the database version, audit triggers, runtime grants, and
browser-role access; it refuses to start if existing reports still refer to
Storage objects. Hosted uploads require a verified email. Upload limits:
10 MiB per report, 24 MiB per account, and 96 MiB of ciphertext for the app.
These are application limits, not a guarantee that the database cannot fill.
Back up PostgreSQL and retain the encryption keys separately; for this mode
the report originals are part of the database backup. Rehearse a private restore
before admitting real patient records. Do not treat the capstone deployment as
a production health-record system without a retention and recovery plan.

## Google SMTP through Vercel (no Resend or Render upgrade)

Render Free cannot connect to Gmail SMTP. Set the Vercel Node.js function to send
through Gmail on port 465; the Render API continues to own account and password
reset logic and calls the Vercel mail route over HTTPS. The function accepts
only short-lived authenticated requests and fixed verification or reset
templates. There is no public send-mail form.

In the **Vercel Production** environment, set `GMAIL_USER`,
`GMAIL_APP_PASSWORD` (a Google app password from an account with 2-Step
Verification, not the Google account password), `WELLNEXA_MAIL_FRONTEND_URL`
(the exact public HTTPS frontend origin with no slash), and
`WELLNEXA_MAIL_SHARED_KEY` (a dedicated random 32-byte secret encoded as 64
lowercase hex characters). Keep all four server-only. Do not share them in
chat, commit them, put them in a Next.js public variable, or log signed
requests, reset codes or message content. For a public demo prefer a
dedicated Google mailbox, not a personal primary mailbox.

On **Render**, use `EMAIL_PROVIDER=gmail_vercel`,
`WELLNEXA_MAIL_BRIDGE_URL=https://wellnexa-health.vercel.app/api/internal/account-mail`
and the same `WELLNEXA_MAIL_SHARED_KEY`. This URL must match the configured
frontend origin, and requests do not follow redirects. Do **not** enter the
Gmail password on Render. Remove the unused Resend settings only once the
replacement is verified. Local synthetic demo stays on Mailpit. The
signature's 45-second window limits reuse; the existing FastAPI account and
IP rate limits apply before requests are signed.

First deploy the Vercel mail endpoint with production secrets, confirm it
rejects unauthenticated requests, then switch the matched Render build after
database and private Storage preflight. Use a consenting synthetic test
account to verify actual inbox delivery and password reset before declaring
the cutover complete. HTTP acceptance by Gmail does not prove inbox receipt.

## Private clinical operations

Use [the migration runbook](migrations/README.md) with a separately scoped `WELLNEXA_MIGRATION_URL` on the operator workstation. Do not set that privileged URL in Render. Use the provider's CA and certificate verification for remote PostgreSQL connections.

The public app does not expose an admin login or administration API. For doctor onboarding, provision individual PostgreSQL reviewer logins in the dedicated NOLOGIN reviewer group, separate from runtime and migration users. Give them only the function execution and schema access described in the runbook. Run `python -m backend.operator_doctors approve <application-reference>` from a trusted workstation after the doctor has verified email and enrolled in MFA. Match their council credential and separately verify the applicant. The command records the named database operator and evidence; do not approve by directly updating the users table. Review earlier clinician approvals separately rather than labeling them as newly checked.

Existing password-reset OTPs issued before this version may become invalid when the HMAC verifier is introduced. Test with a newly requested code after rollout.

## When Render reports missing PostgreSQL

On the Render service actually called by the Vercel site, set **Environment → DATABASE_URL** to the PostgreSQL connection URI from the existing Supabase project's Connect dialog. The HTTPS Supabase project URL, an API key, and a dashboard URL are not PostgreSQL URIs. Use the session pooler on port 5432 when IPv6 direct connectivity is unavailable. Set `sslmode=verify-full`; use the verified CA from Supabase (a Render runtime secret file can be referenced with `sslrootcert=/etc/secrets/supabase-ca.crt`). Keep TLS verification on. Adding a variable to the repository Blueprint does not backfill a secret on an existing service. Confirm the database and private bucket, and rehearse backup restoration and the migration before selecting Save and deploy. Never display the URI or put it in Vercel's public environment.

Local demo never connects to remote Supabase. For local testing against Supabase, use a separate **development** project, development DB and private bucket, and development keys and mail inbox. Keep the API and frontend bound to loopback. Run the migration/preflight against development separately, not via the loopback-only launchers and never with the production URI.

## Local frontend with the same accounts as the deployed app

Use the deployed FastAPI service rather than installing its database or encryption credentials on your laptop. This optional mode starts **only Next.js on localhost** and uses the same Supabase database indirectly through Render. The existing local normal and demo commands are unchanged and use their isolated local PostgreSQL databases.

1. After production passes the release checks, add exactly `http://localhost:3000` to the active Render service's existing `ALLOWED_ORIGINS`. Do not use a wildcard or replace the existing public frontend origin. Enable this only while needed and remove it when you're done.
2. Export `NEXT_PUBLIC_API_URL` with the active HTTPS Render origin (no path) in your terminal; run `npm run dev:shared`; open **http://localhost:3000**. The launcher requires an explicitly ready, normal API and checks the exact CORS response before launching.
3. This uses live accounts and records. For synthetic testing use `npm run dev:demo`. Never put database credentials, Supabase service keys or signing keys in Next.js.

Render defaults to production when its own `RENDER` flag is present, even if an explicit mode is missing. Set `WELLNEXA_ENV=production` and `WELLNEXA_DEMO=0` on the **active** service. A conflicting development or demo setting is rejected rather than starting against the wrong database. Use `/ready` as the Render health-check path once the new build serves it; `/api/status` alone does not verify PostgreSQL.

## Local email

Run a loopback-only Mailpit inbox or a private local Compose Mailpit service. Set `EMAIL_PROVIDER=mailpit`, `MAILPIT_HOST=127.0.0.1` (or `mailpit` inside the private network), `MAILPIT_PORT=1025`, and `FRONTEND_URL` to the local Next.js origin. Use separate local PostgreSQL databases for demo and normal modes; the synthetic inbox must not forward to real recipients. Do not carry local secrets or demo users into production.

## Release checks

From an ordinary browser, verify a synthetic signup, inbox delivery for verification and reset, successful login and logout, a private OCR upload and confirmed timeline result, and access rejection for another role or owner. Verify normal-only status and that local administrator routes are absent. Check the application’s user counts through restricted operations access, not Supabase Auth. After cutover, verify `/ready` can reach PostgreSQL and `/api/status` reports normal-only mode and the intended Render commit. Verify website registration, reload, and logout with third-party cookies disabled. Record the actual app and schema revisions. The readiness endpoint does not check mail or Storage, which need independent smoke tests. Render Free blocks standard outbound SMTP ports, so verify Resend delivery rather than falling back to Gmail SMTP.

## Cutover order

Do not merge or redeploy the old public service merely to test its configuration. Establish database and bucket ownership and a successful restore first with the [migration runbook](migrations/README.md). Use a non-production restore that is not publicly exposed. Then verify the runtime-role and private-bucket preflight, mail sender, database revision and health. Only cut over the Render hostname the Vercel build uses. Do not redeploy the duplicate API service. Confirm the exact Render and Vercel revisions after rollout. If a step fails, keep the old traffic route and investigate the failed gate; a code rollback does not roll back database or object changes.

### Optional single-account Gemini pilot
Keep Gemini off by default. For general wellness education only, confirm the invited tester is an adult in a supported region and review the [Gemini API Additional Terms](https://aistudio.google.com/docs/terms). Do not use this for clinical work or medical advice.

On the FastAPI Render service only, set `GEMINI_API_KEY` as a secret, `WELLNEXA_GEMINI_PILOT_ENABLED=1`, `WELLNEXA_GEMINI_ADULT_DEPLOYMENT=1`, and `WELLNEXA_GEMINI_PILOT_USER_ID` to exactly one existing email-verified WellNexa patient ID from `public.users` (32 lowercase hexadecimal characters). Do not publish the ID, commit either value, or put the key in a frontend variable. Keep the legacy `WELLNEXA_GEMINI_ENABLED` flag off even if rolling back to an older build. All other accounts get regular reviewed-source answers. No database migration is required. After deploying, confirm the invited account can get a Gemini-attributed answer to “How does sleep support health?” with saved-record access off. Removing the enable flag or the pilot ID disables outbound Gemini calls on the next deploy.

### Invite-only adult capstone beta
The beta is off by default and separate from the single-account pilot. Use only for an invited capstone cohort in an eligible region. Confirm each person is 18+, controls the WellNexa account, and opts in before enrolling them. Email verification and self-entered profile dates are not age verification. Do not collect ID documents or dates of birth in the Gemini workflow. If you cannot establish adult eligibility, keep the beta off for that person. Do not enable this in circumstances excluded by Google's age, region, or medical-use terms.

In the FastAPI Render service, set `WELLNEXA_GEMINI_ADULT_BETA_USER_IDS` to a comma-separated list of up to ten distinct email-verified WellNexa patient account IDs, and set `WELLNEXA_GEMINI_ADULT_BETA_ENABLED=1` only when ready. The existing key and `WELLNEXA_GEMINI_ADULT_DEPLOYMENT=1` are also required. A malformed list denies all beta access. An uninvited, unverified or non-patient account is denied. No signup flow can add someone to the list. Remove an ID to revoke that invite on redeploy; set the beta enable flag to `0` to disable all beta access. Disable the separate pilot flag too if stopping all Gemini traffic. Keep the roster private and remove the beta settings after the capstone.

The assistant asks eligible users to opt in before the first unsaved-record question in each open chat. The API also requires the current consent version; choosing regular Nexa or using saved records never invokes Google. Deploy the matching frontend to show the linked Nexa terms and consent dialog. Older frontends continue to get reviewed-source answers.

Gemini Flash-Lite may select only from compiled, reviewed summaries for sleep, hydration, activity and diet. Requests contain fixed topic labels and those summaries only, not the original question, history, user identifiers or any personal records. Replies are assembled locally from allowlisted passages, not Gemini-written text. Local ML still identifies the question topic. Authorization, report handling, and health safety responses do not use Gemini. Provider calls are capped at 5 per hour per verified account and 50 per day per deployment; configure provider-side quotas separately before enabling paid usage.
