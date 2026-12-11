# WellNexa capstone rehearsal

Use the same source release for the local and the separate hosted college demo. Do not sign up with real personal details or upload a real report to either demo. The hosted demo has a separate synthetic database and can reset after a restart; it is not the public patient service.

## Five-minute presentation

1. Open the classroom URL. Choose **Patient demo** for prefilled sample data, or **Create demo patient** for your own synthetic alias and a clean account. Either patient can request a visit in this same workspace. To keep both roles visibly open, sign in as **Doctor demo** in a second browser profile. Open **Profile & settings** and the dashboard to show that saved information drives the workspace.
2. In **Health records**, upload the included synthetic lab image. Review and edit the prefilled values before confirming. Show the timeline and ask Nexa “What was in my scanned lab reports?” with **Use saved records** on after allowing private summaries. Nexa reads confirmed lab values locally, not raw OCR through an external model.
3. In **Doctors & visits**, choose one of the five manual demo doctors and request a future time. Open the matching profile under **Doctor demo** in a second browser profile, open **Review requests**, and approve. Return to Patient demo and open **Reminders**. A pending or declined visit does not create an appointment reminder. No actual clinic is contacted.
4. In **Food & nutrition**, log a reviewed serving from the synthetic package label. In **Fitness & lifestyle**, log steps or exercise; in **Mental wellness**, try a private check-in. Each of these screens points to **Reminders**, where you pick the time and recurrence. The same saved data updates the dashboard. After opting in, Nexa can summarize your saved results, nutrition, activity, vitals, mood/stress, medicine history, appointments, and reminders without using identity details or reading journal text.
5. In **Profile & settings → Data & privacy**, save the PDF and JSON summaries. Show the PDF tables and JSON counterpart. The files intentionally omit internal IDs, raw scans and chats, journal text, and account details. Downloads are not encrypted; store them privately and share only if necessary.

Also show **Medicines** with a saved schedule and **Dashboard** with saved records. Use the included local test inbox if you want to demonstrate email without sending an external message. The hosted synthetic demo does not send real email.

Fitness and mental-wellness interaction references: [Google Health/Fitbit goal tracking](https://support.google.com/googlehealth/answer/14236914?hl=en-GB) and [Headspace’s short check-in](https://www.headspace.com/content/meditation/midday-check-in/4728). WellNexa’s content and UI are independently written.
