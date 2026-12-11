# Medicine and lab name suggestions

- Generic ingredient names: [U.S. NLM Prescribable RxNorm API](https://www.lhncbc.nlm.nih.gov/RxNav/APIs/PrescribableAPIs.html), [terms of service](https://lhncbc.nlm.nih.gov/RxNav/TermsofService.html). The December 2026 snapshot has 5,774 searchable ingredient names. WellNexa is not endorsed by NLM. This is not an Indian brand or market-approval catalog.
- Selecting an ingredient inserts only the name. No strength, dose, product, frequency, dosage form or instruction is selected. Indian spelling "paracetamol" is searchable alongside NLM’s "acetaminophen."
- Lab names are the same common analyte names already recognized by WellNexa's OCR. The list does not use or claim to represent LOINC. Choosing a test name leaves the result, unit, date, and printed range under the user's control.
- Name lookup stays on the device after the deployed frontend loads the relevant lazy bundle chunk. No typed query or medical information goes to the data providers. Users can enter an unlisted name.
- Refresh with `python scripts/import-rxnorm-names.py`. Compare the diff, review sources and rerun the tests before release.

## India-specific snapshot

India generic names also come from the [NPPA NLEM 2022 publication](https://nppa.gov.in/en/nlem2022), Drugs (Prices Control) Amendment Order 2022, Gazette S.O. 5249(E), English table on PDF pages 59–108. [NPPA copyright policy](https://nppa.gov.in/en/copyrightpolicy). This is a conservative extract of clear names, not the complete list, a brand database, or an indication of retail availability. It excludes ambiguous wrapped entries, combinations and nonmedicine records; several word-spacing artifacts were repaired. The app bundles names only, with no indication, strength, dose, substitution, price or purchasing link. For a pinned PDF, run `python scripts/import-india-nlem-names.py /path/to/gazette.pdf`.
