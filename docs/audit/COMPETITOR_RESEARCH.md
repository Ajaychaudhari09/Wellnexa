# Competitor & Reference Platform Research

| Reference Platform | Primary Domain | Observed Capabilities | Actionable WellNexa Improvements |
| --- | --- | --- | --- |
| [Aarogya Setu 2.0 (PIB / ABDM)](https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2281466&lang=2&reg=48) | Citizen PHR, Smart Reports OCR, AI biomarker trends | OCR report digitization, consent-based record linking, vitals/reminders | Implemented OCR extraction + human confirmation + consent-gated AI & doctor sharing |
| [Apollo 24/7](https://www.apollo247.com/) & [Apollo Pharmacy](https://www.apollopharmacy.in/) | Consultations, diagnostics, pharmacy | Unified patient dashboard, appointment booking, medicine ordering | Added direct pharmacy search links from active medicine schedules |
| [Practo](https://www.practo.com/) & [Practo Security](https://www.practo.com/company/security) | Doctor discovery, appointments, security | Verified clinician directory, slot exclusivity, strict access controls | Verified-MFA doctor directory + atomic `(doctor, slot)` uniqueness |
| [Tata 1mg](https://www.1mg.com/) | Medicines, prescriptions, diagnostics | Structured dosage/frequency, lab reference guidance | Implemented `dosage_quantity`, stock reversal, and lab range flags |
| [OpenEMR](https://www.open-emr.org/wiki/index.php/OpenEMR_Features) | Clinical EHR, e-prescribing, patient portal | Role-gated clinician workflow, progress notes, eRx | Implemented verified-doctor prescribing, clinical notes, and immutable audit |
| [HealthifyMe](https://www.healthifyme.com/) | Nutrition & calorie tracking | Macro breakdown, personalized calorie target, meal logging | Implemented Mifflin-St Jeor target, allergen-aware meal plan, persisted grocery list |
| [Medisafe](https://www.medisafe.com/) | Medication adherence | Schedule reminders, taken/skipped/missed logging, refill alerts | Implemented `dose_event` history, adherence %, stop/resume, and refill thresholds |
| [Ada Health](https://ada.com/) & [Function Health](https://www.functionhealth.com/) | Cautious triage & biomarker trends | Emergency escalation, longitudinal biomarker comparisons | Implemented crisis/emergency/referral gates and 30-day preventive trend flags |
