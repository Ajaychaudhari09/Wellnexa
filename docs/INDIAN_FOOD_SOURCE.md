# India-specific recipe references

Data: [Katori Indian food nutrition dataset](https://getkatori.com/data), Shivam Verma, version 2026.11.17 ([DOI](https://doi.org/10.5281/zenodo.24542655)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Pinned GitHub CSV](https://github.com/Vshivam01/indian-food-nutrition-dataset/blob/d00c7693291c2e93d62e2002f8b05c0c07e990ea/katori-indian-food-dataset.csv).

Adaptations: transformed the 128 published preparation rows for 63 dishes into WellNexa's JSON schema; kept the published per-100-g macros and each row's listed serving mass. Added source-qualified display labels, searchable aliases, and stable identifiers. Omitted the per-serving rounded macros, ingredient references, estimated confidence, and all volume figures from the app snapshot. No unlisted micronutrients, allergens, diet flags, katori weights, or gram-to-millilitre conversions are inferred. Home, restaurant and dhaba recipes remain separate.

Search uses the local indexed snapshot. Choosing a row only opens a draft; the user confirms the actual portion before the entry affects nutrition totals. Estimates reflect a reference recipe, not a measurement of the user's plate or a manufacturer label. This does not replace the existing USDA catalog or send any food queries to Katori.

[Anuvaad Indian Nutrient Databank: Khaman (dhokla)](https://www.anuvaad.org.in/nutrition-fact/khaman-dhokla/) provides a separate **prepared recipe** reference. The lookup uses the published 100 g column, with sodium converted from mg to grams internally. It does not use the dry-mix label or guess the weight of a piece. The entry is an estimate for this reference recipe, not for every khaman or dhokla.
