# WellNexa design

The supplied ZIP contains a Markdown project bible. The requirements in that bible describe the product. This project also implements the requested doctor approval and doctor-authored prescribing workflows.

## Workflow

| Patient | Doctor | Administrator |
| --- | --- | --- |
| View today’s care, log doses, and track health | Complete TOTP and wait for verification | Complete TOTP and review registrations |
| Book a verified clinician or log an external visit | Approve, decline or complete appointments | Manage eligible roles, review audit metadata and curate education sources |
| Share selected record categories and revoke access | Review expressly shared categories and write notes | |
| Receive a signed-in clinician’s prescription and copy its directions into a medicine schedule | Issue prescriptions linked to an approved or completed visit | |

A patient owns their clinical content. An appointment assignment permits scheduling and clinician issuance against that visit. It confers no record-sharing permissions. A consent is an independent, category-scoped and expiring grant. Journal contents, AI chats and credentials cannot be included in a grant.

## Implementation order

1. Define persistent entities, validation, ownership boundaries, sessions, encryption and audit events.
2. Implement the appointment, consent, notes and prescription workflows across all three roles.
3. Add patient records and OCR review, adherence and reminders, nutrition, fitness, wellness and prevention.
4. Connect the dashboard and grounded education assistant. Test the full workflow and denial cases with synthetic accounts.

## Design decisions

A responsive React workspace shares one visual system across the portals. A single-origin FastAPI server serves the built app and JSON API. SQLite gives a self-contained local deployment with transactional writes. Request paths use prepared statements. Medical payloads and uploads are encrypted before insertion, which keeps file deletion and account deletion transactional. Authentication uses Argon2id, short-lived access JWTs, server-bound rotating refresh tokens and TOTP. Clinical access checks are evaluated on each operation.

OCR runs in a bounded child process, with durable pending jobs and patient confirmation. Education uses a grounded, deterministic extractive provider by default. The lab reference table starts empty until a clinical reviewer approves entries. A patient's own printed range is preserved separately. The app does not generate prescriptions or suggest medication changes.
