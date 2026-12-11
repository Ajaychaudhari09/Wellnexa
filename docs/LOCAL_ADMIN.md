# WellNexa local administrator

The Admin Console is available only in the loopback local launcher. Neither the public patient deployment nor the hosted classroom has an admin sign-in or usable admin API. The local console manages only the selected local database, never production Supabase.

- **Demo:** Start PostgreSQL and the demo with `docker compose --profile demo up -d --wait` and `npm run dev:demo`. Open `http://127.0.0.1:3000/workspace`, then choose **Admin demo**. This uses seeded, synthetic records.
- **Normal local:** Follow [Local modes](LOCAL_RUN.md#normal-local-mode), set a unique local admin email/password in the launcher environment, and enroll the account in authenticator MFA. Never place credentials in Git or slides.

## What the administrator can do

- Search and filter accounts, review verification, refresh current and recent usage, and review the local operational dashboard and audit trail.
- Sign out a user's sessions, deactivate the account, or reactivate it. Use **Delete account** only for an eligible, deactivated account, after checking its identity and typing `DELETE ACCOUNT`. Demo fixtures and the configured bootstrap operator are protected; clinicians with care history remain deactivated rather than being erased.
- Set a patient-specific Nexa limit of 1–20 requests per five minutes, or restore the default. This limit does not change patient access to their health records and is not a general limit for all features.
- Manage local doctor verification and reviewed knowledge sources. Admin does not impersonate a patient or gain access to private reports, journals, prescriptions or chat content.

**Dashboard design reference:** [Tabler's admin dashboard](https://tabler.io/admin-template) for the account table, operational metric cards, and navigation layout. The console uses WellNexa's own components and contains no remotely loaded dashboard scripts.

## Live site scope

The public website uses a separate production database. This console cannot list or change its patients, and local account deactivation and Nexa limits do not apply to production. Do not point the local launcher at hosted Supabase. The public doctors marked **Simulation only** are virtual booking profiles, not sign-in accounts. The local demo's seeded doctor accounts are separate and are only for rehearsal.
