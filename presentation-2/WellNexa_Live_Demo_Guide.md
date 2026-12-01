# WellNexa AI — December 11 Live Demonstration Script

1. **Landing & Synthetic Demo Login:** Open the public Render HTTPS URL (`https://wellnexa.onrender.com`) or local `http://127.0.0.1:8000` and click **Patient** demo sign-in.
2. **Unified Health Profile & Indicators:** Show auto-calculated BMI, calorie target, and optimistic `version` concurrency in Settings.
3. **Tesseract OCR Report Upload:** Upload `dummy-medical-report.png` (or `.pdf`), show `queued` -> `needs_review`, click **Preview original**, confirm extracted `Hemoglobin` via idempotent `POST /confirm`, and verify `confirmed` status.
4. **Medicines & Pharmacies:** Log a dose (`taken`), show adherence %, and demonstrate **Buy · Netmeds / Truemeds / Apollo Pharmacy** links.
5. **Nutrition & NLP Logging:** Test `POST /api/health/foods/parse` (`"I ate two rotis, one bowl of dal and 100 grams of paneer"`), generate allergen-safe meal plan, and check persisted grocery list.
6. **Appointment Safety & Doctor Portal:** Attempt to book a past slot (`422` rejected), book a future slot, switch to **Doctor** demo account, review consented patient records, and add a clinical note.
7. **AI Health Assistant (Nexa):** Ask a general sleep question (grounded citation), ask a dosage question (`referral` safety refusal), and show consent-gated `use_records` toggle.
