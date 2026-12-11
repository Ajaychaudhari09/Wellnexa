# WellNexa workspace refinement

The release changes where existing tasks appear, how the UI reports their progress and which data it loads. It does not add a new module, a pharmacy or wearable integration, or a database migration.

| Existing workflow | What changed |
| --- | --- |
| Dashboard and navigation | Common tasks have direct shortcuts. Desktop sections share the same labels as an accessible mobile More menu. |
| Reports and results | The same extraction labels are used in the document list and its review. Documents load on the Reports and Timeline tabs rather than unrelated tabs. |
| Medicines | Prescriptions, prescription scanning and the existing pharmacy links sit together. Daily dosing remains on the first tab. |
| Clinicians and appointments | Distinguishes in-platform requests from personal external visit logs. Record-sharing data loads only on its tab. A date that is no longer in the future is rejected before submit. The backend validation remains unchanged. |
| Reminders | Has a dedicated screen. It no longer requests doctor directory or sharing data. |
| Nutrition | Meal entry starts with the food the person ate. Grocery data loads on the relevant tab and a failed replacement shows an error. |
| Fitness, mental wellness, and health trends | Easier to locate under Daily Wellness; existing logging, sync and summary limits are unchanged. |
| Nexa and profile | Assistant is linked directly from the dashboard. Profile and account controls remain under Profile & settings. |

## Reference patterns, not copied features

- [Practo](https://www.practo.com/health-app) foregrounds finding a clinician and requesting a visit. WellNexa retains the distinction between a real request and an external visit log.
- [Apollo 24|7 Personal Health Records](https://www.apollo247.com/guest-health-records) groups viewing and sharing around health records. WellNexa retains user-confirmed OCR and does not add external record synchronization.
- [HealthifyMe calorie tracking](https://www.healthifyme.com/smart/features.html) presents food entry and nutrient readouts as a short workflow. WellNexa uses its existing food catalog and requires portion review.
- [NHS App features](https://digital.nhs.uk/services/nhs-app/nhs-app-features) keeps prescriptions and health records as plainly named patient tasks. WellNexa does not add repeat prescription fulfilment.

For rollout, verify the exact frontend build, test with synthetic accounts first, and separately verify production email delivery and the approved clinician workflow. Local regression checks are not an end-to-end production certification.
