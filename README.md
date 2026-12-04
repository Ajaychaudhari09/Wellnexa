# WellNexa

WellNexa is a responsive healthcare capstone with patient, doctor and administrator portals. This bundle includes the application, synthetic fixtures, dependency locks, test suite and design notes.

## Start the synthetic demo

Run the same Next.js + FastAPI app locally with either synthetic demo data or normal accounts. Follow the [local setup guide](docs/LOCAL_RUN.md) for Python, Node, PostgreSQL, Mailpit, Windows commands, and state isolation.

```text
docker compose --profile demo up -d --wait
npm run dev:demo
```

Open **http://127.0.0.1:3000/** with demo mode. For normal mode, use `npm run dev:normal` after starting the separate normal database and inbox as documented. Use only synthetic data in the demo.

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

For local account testing without synthetic seeds, start normal mode. See the [local setup guide](docs/LOCAL_RUN.md) to bootstrap a local administrator and use the separate recovery inbox. Administrators and doctors enroll in MFA; a professional account must be reviewed against an authoritative credential source before clinical access.

The public release runs without demo login shortcuts or a public administrator console. See the [hosting guide](RENDER_SETUP.md) for PostgreSQL, HTTPS, private storage and transactional email. Back up PostgreSQL and private storage separately before considering a live migration. Never share keys or patient records in Git.

### Back up and restore legacy SQLite snapshots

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
