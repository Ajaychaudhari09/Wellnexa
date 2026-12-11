# WellNexa local modes

Both modes run the same Next.js and FastAPI code on loopback. Alembic updates the selected **local** PostgreSQL database before either server starts. The launcher refuses hosted mode, remote database URLs, callbacks to other hosts via PostgreSQL URL options, and database names assigned to the other mode. It does not copy or use production Supabase data, inherited credentials, or the project's root .env. Each mode uses its own storage directory and generated encryption keys.

| Mode | Website | API | Local database | Local test inbox |
| --- | --- | --- | --- | --- |
| Demo | http://127.0.0.1:3000 | http://127.0.0.1:8000 | `wellnexa_demo`, port 55432 | http://127.0.0.1:8025, SMTP 1025 |
| Normal | http://localhost:3000 | http://localhost:8000 | `wellnexa_normal`, port 55433 | http://127.0.0.1:8026, SMTP 1026 |

Use the displayed website hostname; the modes intentionally have different browser cookie hosts. Run **one website mode at a time**. Stop it with Ctrl+C before switching. Do not use real patient records on a local or public demonstration.

## Prerequisites

Python 3.11–3.13, Node 22.12+ or 24, Tesseract 5 with English data for OCR, and Docker Compose (Docker Desktop on Windows), or your own PostgreSQL and test inbox bound to loopback. Run from the repository root.

Linux/macOS:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
npm ci
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
npm ci
```

If you use a different executable, set `WELLNEXA_PYTHON` to its full path.

## Synthetic demo

```text
docker compose --profile demo up -d --wait
npm run dev:demo
```

Use **Patient demo**, **Doctor demo**, or **Admin demo** on the sign-in screen. The demo database contains only synthetic records; local mail is captured without external delivery. The bundled demo-only database password should never be used elsewhere.


### Appointment and reminder rehearsal

1. Open **Patient demo → Doctors & visits → Request appointment**. Pick **Dr. Arjun Mehta (demo, manual)** and a future time.
2. Open **Doctor demo** in a second browser profile and choose the matching manual profile. The account-menu shortcut opens Arjun by default. The portal displays an in-app pending-request notice (refreshes every 15 seconds while visible). **Approve** starts the patient's appointment reminder; **Decline** does not. Switch back to Patient demo to check **Reminders**.
3. Ten simulated doctors appear in the isolated demo. Five named manual profiles have independent approval queues. To test without switching roles, pick one of **Demo Doctor 02–06 (auto-confirm)**. These five simulated doctors confirm newly requested and rescheduled test visits automatically; they cannot receive shared records. They are seeded only in the launcher’s dedicated loopback demo database.
4. In-app urgency is based on the scheduled visit time: **Low** over 24 hours, **Moderate** up to 24 hours, **High** within one hour or due. Cancelled or declined bookings do not produce further appointment reminders.
5. To rehearse email, set `WELLNEXA_LOCAL_REMINDER_EMAIL_ENABLED=1` before starting demo mode. In **Reminders** choose **Turn on email**, then book for within 24 hours and check the local test inbox (8025). The demo patient's synthetic email is preverified. An eligible visit sends one generic email to the local inbox, not a second email when its priority becomes High.

## Normal local mode

Set a unique password in your shell before starting the container. Save it in your private password manager and reuse it for this existing local database volume; changing the variable does not change the database password. Bash:

```sh
read -rs WELLNEXA_LOCAL_NORMAL_DB_PASSWORD
export WELLNEXA_LOCAL_NORMAL_DB_PASSWORD
docker compose --profile normal up -d --wait
npm run dev:normal
```

PowerShell:

```powershell
$localDb = New-Object System.Management.Automation.PSCredential('wellnexa_normal', (Read-Host 'Local database password' -AsSecureString))
$env:WELLNEXA_LOCAL_NORMAL_DB_PASSWORD = $localDb.GetNetworkCredential().Password
Remove-Variable localDb
docker compose --profile normal up -d --wait
npm run dev:normal
```

Normal mode has no demo shortcuts or synthetic seed accounts. Register a new account; verification and recovery messages are sent to the separate normal Mailpit inbox. To bootstrap a **local** administrator, set `WELLNEXA_LOCAL_ADMIN_EMAIL` and `WELLNEXA_LOCAL_ADMIN_PASSWORD` in the same shell before launch, then enroll in MFA. This does not create an administrator on the hosted site. Keep mail, database passwords and account details out of Git or slide screenshots.

## Existing local PostgreSQL

Instead of Compose, pass an explicit URI in `WELLNEXA_LOCAL_DEMO_DB_URL` or `WELLNEXA_LOCAL_NORMAL_DB_URL`. It must identify the appropriate mode's exact database name and use literal `127.0.0.1` or `[::1]` as the host, for example `postgresql://localuser@127.0.0.1:5432/wellnexa_demo`. Create the database first with a role that can migrate that database. No cloud URL, SSH tunnel to production, or arbitrary connection parameters. The launcher uses the validated URI for that local migration only. Existing pre-Alembic data may need the migration reconciliation documented in [migrations](../migrations/README.md); never delete volumes to work around a migration error.

The old SQLite export helpers are for legacy snapshots, not for recovering either PostgreSQL database. Back up the relevant database plus its private state directory (which contains encryption keys) according to your data policy. `docker compose stop` preserves the database volumes; do not use `down -v` for a database you intend to keep.

Optional browser smoke: start the demo DB and Mailpit, stop any manually running site on ports 3000/8000, then run `npx playwright test` with `@playwright/test` and Chromium installed in your test environment. The test config launches local demo only.
