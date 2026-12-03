# WellNexa Presentation 2 review deck

The 13-slide [PowerPoint review draft](WellNexa_Presentation_2_Review.pptx) uses editable PowerPoint text, boxes and connectors. It tells the story of a synthetic patient who uploads a report, confirms a result, then grants and revokes a verified doctor's access. It replaces the historical stack claims in the earlier slides with the repository's review candidate and clearly separates verified behavior from hosted release work.

- [Diagrams](diagrams.puml) contains editable PlantUML for the use-case, class, sequence, activity and representative ER views. The PowerPoint uses simplified versions of those diagrams with large labels.
- [Data dictionary](data-dictionary.md) documents the candidate metadata, not the uninspected live Supabase schema. It covers the 14 public application tables in the SQLAlchemy baseline. The review branch also has the private `wellnexa_ops.doctor_reviews` table and Alembic’s version ledger, neither represented as patient-facing data on the baseline ERD. Compare the dictionary against the exact migrated schema before marking the deck ready.
- [Deck source](build-deck.mjs) rebuilds the editable PPTX with the Codex presentation runtime. Use the local presentation skill's writable staging directory and runtime module symlink. Copy the builder into that directory, then run `"$CODEX_PRIMARY_RUNTIME_NODE" builder.mjs candidate.pptx preview-directory`. Validate and compare the exported deck at presentation size before replacing this file.

## Before presenting

Rehearse the full flow with synthetic data in a tested environment. Grab your own verified sign-in, OCR review, timeline and consent screenshots. The GUI slide is a shot list, not a claim that those screenshots already exist. Preserve the distinction between local synthetic mode and hosted normal mode. If getting production evidence is blocked, label the affected slide and use the local rehearsal rather than presenting the deployment as verified.

No clinical diagnosis, external EHR synchronization, market superiority or default generative RAG is claimed. The original proposal and previous deck remain unchanged.

Follow-up QA uses Next.js 16.5.0 and React 19.3.1. Verify the stack label and replace the GUI shot list with real screenshots from the release candidate before submission. Do not promote this historic review deck to production evidence.
