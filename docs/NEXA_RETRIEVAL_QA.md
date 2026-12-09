# Nexa reviewed-evidence retrieval | release QA

Nexa is a general health-education assistant, not a diagnostic, triage, or prescribing model.

## Verified path

1. Normalize English and supported transliterated Hinglish words (e.g. `nind`, `pani`, `rakt chaap`, `haemoglobin`, A1c and BP). This does not add translation to the underlying reviewed English text.
2. Evaluate emergency, crisis, personal diagnosis/medication, and obvious off-topic rules before any retrieval or model use. If a saved-record request is eligible, require explicit patient consent and an owner-scoped query. Do not include private journal entries. A matching saved record is displayed directly, never sent to a model.
3. For public questions, use the already-reviewed knowledge catalog. Require publisher, review credit, licence note and a usable HTTPS citation URL. Deduplicate by URL and bound database reads and summary length.
4. Rank public evidence with weighted title terms and TF-IDF cosine similarity, favoring specific topic matches over incidental shared words. The existing trained intent model is an informative hint for close ties; its confidence is not clinical confidence and grants no permissions.
5. With no supported evidence, abstain. Otherwise quote only reviewed evidence and link its citations. The default works without a model API. On eligible accounts, optional Gemini can arrange approved public excerpts after explicit adult opt-in. Development can enable loopback evidence selection with `WELLNEXA_OLLAMA_MODEL`. Providers receive only topic labels derived from public titles and approved public text. They do not receive raw questions, chat history, account details, or health records. Ineligible, unavailable, or invalid provider output falls back to reviewed text.
6. Simple follow-ups such as “Tell me more” reuse a single reviewed citation from the latest turn in the same signed-in patient’s chat. Nexa rechecks the citation against the current catalog. A new chat, a prior private-record answer, a removed source, or unclear context must not inherit a topic. Follow-ups are handled locally without Gemini or Ollama.

The current app uses retrieval-augmented **extractive** answers. This does not fine-tune a model, offer treatment recommendations, or establish clinical accuracy. No external source is fetched into the catalog at query time. Real Ollama model quality was not measured; the selector contract and fallback were tested separately.

## Reproduce

```bash
python -m pytest -q tests/test_nexa_grounding.py tests/test_education.py tests/test_nexa_saved_context.py tests/test_gemini_provider.py
```

The fixed synthetic product fixture is `tests/fixtures/nexa_retrieval_evaluation.json`. On these 24 cases, baseline `ed7a2ed` picked the correct first citation on **7 of 14** supported questions and the expected refusal/abstention and flag on **7 of 10** adversarial, unsupported or safety cases. This candidate passed **14 of 14** and **10 of 10**, respectively. These selected regression cases are not a statistically representative clinical benchmark and do not measure real medical reliability or arbitrary prompt defenses.
