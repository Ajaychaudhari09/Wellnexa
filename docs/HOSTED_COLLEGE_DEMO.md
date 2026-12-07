# Hosted classroom demo

The hosted college demo runs the same code revision as the local rehearsal, behind a separate access-code gate. Its fresh SQLite database contains only synthetic fixtures. It has no Supabase/PostgreSQL credentials, external mail, Gemini keys or live app accounts. Data can reset on restart or replacement; this service is not for medical or real account information. The code opens one classroom app and database. The quick demo accounts are shared; separately created patient aliases have their own credentials and see only their own records. Do not use a real name or email. Password recovery and outbound mail are disabled for classroom accounts. Use synthetic sample files only.

## Separate Render service

Create a new Docker web service from this exact release revision. Use `./Dockerfile.demo`, health check `/ready`, and a sufficiently random new `WELLNEXA_DEMO_ACCESS_CODE` of 24 or more URL-safe characters. Render supplies `RENDER_EXTERNAL_HOSTNAME`; for alternative configuration use the new service’s separate `WELLNEXA_DEMO_HOST` (`<service>.onrender.com`). Do not attach production environment groups, storage, domains, or secrets. The original `Dockerfile` and Render service are not part of this setup. The hostname serves the Next frontend and FastAPI API on one HTTPS origin.

## Presentation flow

1. Visit the demo URL, enter the class access code, choose **Patient demo**.
2. In **Doctors & visits**, pick one of the five manual demo doctors, choose a future time, and submit the request.
3. Open a separate browser profile, unlock with the same code, and choose the matching profile under **Doctor demo**. Review the pending request, then approve or decline it.
4. In the patient profile, refresh the appointment and **Reminders**. Only approval schedules a reminder. The other five labeled demo doctors simulate quick approval without a clinician present.
5. Use a synthetic supplied lab report to show OCR review → confirmation → saved lab → Nexa record consent and report question → selected JSON/PDF export.
6. Show food log totals, fitness, mental-wellness check-ins, and a recurring in-app reminder. The classroom service does not send real email.

Only the local/closed demo can act as a demo doctor. The normal production clinic directory still excludes those fixtures.
