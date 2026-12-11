# Health intake and Nexa: exam walkthrough

The Health intake panel in Health records routes medical reports, prescriptions, and food labels. It is one entry point, not a single catch-all database field. Each workflow shows the edit-and-confirm step before it creates a health record.

| Start here | What is prefilled | Destination after review |
|---|---|---|
| Numeric lab report | Recognized test name, value, unit, date, and ranges when explicit | Lab results and Timeline; linked to the original |
| Eye, imaging, echo, pathology/biopsy, discharge, mixed or unclassified report | Source-page findings or text where readable | Private report note and Timeline; no fabricated lab values |
| Prescription scan | Written medicine directions and explicit timings, when readable | Medicines → Prescriptions; a separate editable reminder schedule |
| Barcode → printed nutrition label | Available matched product name, then fields read from the label | Food log and Overview after confirming the amount and unit |
| Food image | An editable food suggestion; estimates are not label data | Food log only after confirmation |

## Demonstrate the links

1. Upload a synthetic echo, eye or X-ray report. Check the source excerpt, save the private note, and reopen it from Timeline. Verify that it is marked reviewed and no lab row appeared.
2. Scan a synthetic prescription with explicit times. Confirm the prescription, review its suggested schedule and choose the start date. Save and show it in Medicines and Reminders.
3. Scan a food label and check the reference amount, measurement unit, and portion. Confirm it, then show the same total in Food log and Overview.
4. In Nexa, ask “Where can I upload a report?” Open the Health records shortcut. Saved-record mode is off until the patient opts in. With permission, ask “Show my health overview” for linked food, fitness, wellness, medicines, appointments and reminders. Ask about a reviewed echo to show its review status without quoting the private note.
5. Regular Nexa does not open a Gemini or age prompt. Invited users may explicitly set up optional Gemini; that provider does not receive private health data.

The design uses the **scan → editable draft → confirm** pattern from the earlier Reminder project. [Cronometer’s food diary](https://support.cronometer.com/hc/en-us/articles/360018193011-Add-a-Food) is a reference for barcode-based food entry. [OpenEMR’s patient portal](https://www.open-emr.org/wiki/index.php/HOWTO%3A_Send_Files_To_A_Patient_Portal_Account) is a reference for keeping documents patient-scoped. These projects are design references, not external dependencies.

Use only synthetic files and accounts in the exam. Choosing a scan does not prescribe treatment, create a confirmed visit, send an email, or write a medication schedule without review. Physical cameras, external inbox delivery and live hosting were not part of the local capstone checks.
