# WellNexa functional review

This is a regression pass on the current capstone scope. Run the Python and JavaScript suites, the Next.js production build, and the loopback-only PostgreSQL rehearsal before publishing. Use synthetic patient and clinician data. There are no database migrations in this change.

| Module | What to verify |
| --- | --- |
| Profile | Sign up, save a profile, and reopen it. Legacy profiles with missing activity or sex should simply have no estimated calorie total. |
| Reports / OCR | Upload a synthetic image, wait for OCR, edit the extracted value, and confirm it exactly once. Reload and verify that the timeline and original file still agree. |
| Medicines | Log a scheduled dose and retry the same action; stock should decrease once. A future dose should read Upcoming rather than offer an action that would fail. |
| Nutrition | Parse food, verify portions, then save; compare logged calories and meal-plan totals. |
| Fitness | Compare the Dashboard and Health trends with a manual step entry plus a synced daily total. The synced total wins for that date. Revoked device IDs cannot be silently reused. |
| Mental wellness | Multiple check-ins on one date count as one logged day; no weekly pattern is shown before three distinct days. A journal is owner-only. |
| Doctor / appointments | Verify a synthetic clinician via the local operator, enroll MFA, request an appointment and review sharing, prescription and revocation. An external appointment is a personal log, not a confirmed booking. |
| Nexa | Ask an in-scope question and verify the citations; unrelated tasks and unconsented record access must be rejected or fall back. Gemini remains an invited, opt-in education flow. |
| Reminders | Snooze one due reminder, test after the snooze expires, then dismiss. A reminder can be snoozed once and becomes Due again when the wait ends. |
| Dashboard | A refreshed workspace must match persisted data across profile, report, food, medicines and reminders. |

## Limits not covered by local rehearsal

- Account mail must still be checked by receiving a verification or reset message in an approved production inbox.
- Android Health Connect records are covered at the API layer. The Android companion does not yet have a tested account sign-in/pairing screen; do not demonstrate physical-device sync as complete. Manual fitness logging in the web app is separate.
- The local database rehearsal does not certify the current live Supabase data, public deployment or production clinician operations.
