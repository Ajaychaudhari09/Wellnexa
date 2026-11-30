# WellNexa

WellNexa is a responsive healthcare capstone with patient, doctor and administrator portals. This bundle includes the application, synthetic fixtures, dependency locks, test suite and design notes.

## Start the synthetic demo

Install Docker, then run this from the extracted project directory.

```sh
docker compose up --build
```

Open **http://localhost:3000**. Select **Patient demo**, **Doctor demo** or **Admin demo**. The account menu switches between synthetic roles. The Compose setup binds to your machine’s loopback address and persists demo changes in a named volume.

### Run from source

Use Python 3.11–3.13, Node.js 22.12+ or 24, and Tesseract 5 with English language data. Install IANA time-zone data on platforms where Python does not have it. The commands below build the frontend from source.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
npm ci
npm run build
WELLNEXA_DEMO=1 WELLNEXA_STATE=.state/demo PORT=3000 npm run dev
```

For Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`, set `$env:WELLNEXA_DEMO='1'`, `$env:WELLNEXA_STATE='.state/demo'` and `$env:PORT='3000'`, then run `npm run dev`. Without Node.js after the assets have been built, run `python -m uvicorn backend.main:app --host 127.0.0.1 --port 3000 --no-access-log`.

## Walk through the portals

1. In the patient portal, open **Care → Book appointment** and choose the verified sample clinician.
2. Switch to the doctor demo. Open **Appointments**, approve the request, and use **Issue prescription** with synthetic medicine details.
3. Switch back to the patient. Open **Medicines → Prescriptions** and select **View**. Select **Create schedule** for one item to copy the recorded directions into the patient’s medicine tracker.
4. Open **Care → Record sharing** to grant or revoke selected categories. The doctor sees those categories under **Shared patients** and can add notes to individual shared records.
5. Upload `synthetic/sample-lab.pdf` in **Health records** to try OCR review. Confirm candidates individually. Review result details to see reference information and trends.
6. Try nutrition and groceries, fitness logs and goals, wellness check-ins and journal, preventive indicators, reminders and the cited health assistant. The admin console handles verification, roles, reviewed sources and metadata audits.

## Optional local language model

The cited assistant works offline with deterministic retrieval. To let a local model rank the public sources retrieved for an education question, start Ollama on `127.0.0.1:11434`, pull a model and set `WELLNEXA_OLLAMA_MODEL` to its installed name before launching WellNexa. Responses still quote only approved summaries. Record-enabled questions remain in the deterministic service. Connection failures fall back to the offline provider.

## Accounts and deployment

Use a fresh state directory with demo disabled for real account testing. Register a patient or doctor through the UI. Before the first start, export `WELLNEXA_ADMIN_EMAIL` and `WELLNEXA_ADMIN_PASSWORD` to create an administrator. Both clinical and administrator accounts finish TOTP enrollment before accessing their portals. Administrators must verify a doctor’s registration against an authoritative registry before approving the doctor.

Local state includes the SQLite database and two auto-generated keys. Keep the state outside the web root. Use separate storage and credentials for each environment. Demo access is an explicit synthetic-data mode. Never enter real health information into that instance.

Production configuration requires an HTTPS URL and SMTP, separate 32-byte base64 JWT and data keys, and a reverse proxy that terminates TLS and preserves the configured Host. Use independent secret storage, isolated OCR execution, verified encrypted backups and restore drills before production evaluation. The development reset link is printed on the local backend console. With an SMTP host configured, the app uses SMTPS and keeps reset links out of the console.

### Back up and restore SQLite

Generate a separate 32-byte base64 key and set `WELLNEXA_BACKUP_KEY` in a trusted operator environment. The commands create new files and refuse to overwrite an existing one.

```sh
python -m backend.backup backup .state/wellnexa.db wellnexa-backup.sealed
python -m backend.backup restore wellnexa-backup.sealed restore-test/wellnexa.db
```

Create the restore directory first. Recover the original field-encryption keys through independent secret storage, then point a separate WellNexa instance at the recovered database. Backup retention and periodic recovery drills are deployment responsibilities.

## Checks

```sh
python -m pytest -q --cov=backend --cov-report=term
npm run typecheck
npm run build
npm audit
```

See `docs/DESIGN.md` for implementation decisions and `docs/REQUIREMENTS.md` for the feature map and remaining deployment and validation work.
