# WellNexa AI | December 11 live demo

## Before your slot

- About ten minutes before presenting, open [classroom readiness](https://wellnexa-college-demo.onrender.com/ready), then the [classroom access gate](https://wellnexa-college-demo.onrender.com/demo-access). Render Free can take about a minute to wake.
- Open the gate in two separate browser profiles. Enter the classroom access code privately in each. Choose **Patient demo** in one; leave the other ready to choose **Doctor demo**. These are two sign-ins to the same classroom system.
- Use only synthetic records. The classroom may reset on restart, so don't rely on yesterday's uploads or bookings. Keep screenshots from your rehearsal as a fallback. Don't use the normal public API for classroom sign-in.

## Show the connected workflows

1. **Request and approve a visit.** In the patient profile, open **Doctors & visits**, choose a doctor labeled **manual**, and request a future slot. Show the pending request. In the other profile, select the matching **Doctor demo** and approve it. Return to the patient profile, refresh **Doctors & visits**, then open **Reminders** to show the alert generated from the appointment time. Classroom reminders are in-app only; real email is disabled.
2. **Show a real OCR result.** Upload a supplied synthetic lab fixture, review the extracted value, correct it if needed, and confirm it. Show the saved lab and timeline entry. Don't use a real report.
3. **Show a record feeding another feature.** Log a meal and compare its calories with Overview, or enter a medicine schedule and show its next reminder.
4. **Show Nexa's evidence.** Ask “What habits can support better sleep?” and open a cited reviewed source. Separately, opt in to saved records, ask about the synthetic lab you just confirmed, and show that Nexa cites that record. The classroom does not use Gemini.
5. **Show private exports if time allows.** Download the selected JSON or PDF export and point out the structured tables.

For local rehearsal, use [the Windows/local run instructions](../docs/LOCAL_RUN.md), not the public API URL.
