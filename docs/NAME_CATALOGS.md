# Medicine and lab name suggestions

- Generic ingredient names: [U.S. NLM Prescribable RxNorm API](https://www.lhncbc.nlm.nih.gov/RxNav/APIs/PrescribableAPIs.html), [terms of service](https://lhncbc.nlm.nih.gov/RxNav/TermsofService.html). The December 2026 snapshot has 5,774 searchable ingredient names. WellNexa is not endorsed by NLM. This is not an Indian brand or market-approval catalog.
- Selecting an ingredient inserts only the name. No strength, dose, product, frequency, dosage form or instruction is selected. Indian spelling "paracetamol" is searchable alongside NLM’s "acetaminophen."
- Lab names are the same common analyte names already recognized by WellNexa's OCR. The list does not use or claim to represent LOINC. Choosing a test name leaves the result, unit, date, and printed range under the user's control.
- Name lookup stays on the device after the deployed frontend loads the relevant lazy bundle chunk. No typed query or medical information goes to the data providers. Users can enter an unlisted name.
- Refresh with `python scripts/import-rxnorm-names.py`. Compare the diff, review sources and rerun the tests before release.
