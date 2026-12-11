import json
from datetime import date
from pathlib import Path

import pytest

from backend import education, evidence, local_model
from backend.seed import SOURCES

CASES = json.loads((Path(__file__).parent / "fixtures" / "nexa_retrieval_evaluation.json").read_text())
STARTER_CATALOG = [
    dict(zip(("title", "publisher", "url", "license", "summary", "approver"), (*item, "WellNexa reviewed")))
    for item in SOURCES
]


class PublicCatalog:
    def __init__(self, docs=STARTER_CATALOG):
        self.docs = docs

    def execute(self, sql):
        assert "FROM knowledge" in sql
        return iter(self.docs)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_held_out_retrieval_and_abstention(case, monkeypatch):
    monkeypatch.delenv("WELLNEXA_OLLAMA_MODEL", raising=False)
    outcome = education.advice(PublicCatalog(), "not-a-user-secret", case["question"], False)
    assert outcome["flag"] == case.get("flag")
    if case.get("source"):
        assert outcome["provider_mode"] == "deterministic_extractive"
        assert outcome["sources"][0]["title"] == case["source"]
        snippets = {doc["title"]: doc["summary"] for doc in STARTER_CATALOG}
        snippets.update({p.title: p.summary for p in education.EXTRA_BY_TOPIC.values()})
        for idx, source in enumerate(outcome["sources"], 1):
            assert f'{snippets[source["title"]]} [{idx}]' in outcome["answer"]
    else:
        assert outcome["provider_mode"] == case["mode"]
        if outcome["flag"] not in {"crisis", "emergency"}:
            assert outcome["sources"] == []


def test_catalog_rejects_invalid_sources_and_deduplicates_sections():
    template = STARTER_CATALOG[0]
    candidates = [
        {**template, "url": "javascript:alert(1)"},
        {**template, "url": "https://source.example@other.example/"},
        {**template, "approver": ""},
        {**template, "license": ""},
        template,
        {**template, "url": template["url"] + "#section"},
    ]
    assert [doc.url for doc in evidence.catalog(candidates)] == [template["url"]]


def test_optional_model_only_receives_public_corpus_labels_and_exact_sentence_choices(monkeypatch):
    calls = []

    def spy(labels, sentence_candidates):
        calls.append((labels, sentence_candidates))
        return ([sentence_candidates[0]], "ollama:fixture:grounded-rank-v1")

    monkeypatch.setenv("WELLNEXA_OLLAMA_MODEL", "fixture")
    monkeypatch.setattr(local_model, "rank", spy)
    outcome = education.advice(PublicCatalog(), "private-owner-123",
                               "My phone is 999-1234. How does sleep help?", False)
    [(public_terms, candidates)] = calls
    assert public_terms == "sleep"
    assert "999" not in repr(candidates) and "private-owner" not in repr(candidates)
    assert outcome["answer"].startswith(candidates[0][1] + " [1]")
    assert outcome["provider_mode"] == "ollama_ranked"


def test_model_never_receives_saved_records_or_safety_outcomes(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("Model selection must not run")

    monkeypatch.setattr(local_model, "select_evidence", fail)

    def personal_rows(db, owner, kinds):
        assert owner == "private-owner"
        assert "journal" not in kinds
        return [{"id": "stored-01", "kind": "fitness", "metric": "steps", "value": 1234,
                 "day": "2026-10-01", "unit": "steps"}]

    monkeypatch.setattr(education, "entries", personal_rows)
    monkeypatch.setattr(education.nexa_records, "entries", personal_rows)
    monkeypatch.setattr(education.nexa_records, "get_profile", lambda *_args: {})
    monkeypatch.setattr(education.nexa_records, "local_day", lambda *_args: date(2026, 10, 1))
    own = education.advice(None, "private-owner", "Mere kadam dikhao", True)
    assert own["sources"] == [{"title": "Your saved Fitness logs", "record": "stored-01"}]
    safe = education.advice(None, "private-owner", "Mujhe saans nahi aa rahi", True)
    assert safe["flag"] == "emergency"


def test_model_rejects_unvalidated_text_and_never_connects_in_production(monkeypatch):
    calls = []

    class FixtureConnection:
        status = 200

        def __init__(self, host, port, timeout):
            calls.append((host, port, timeout))

        def request(self, *args):
            pass

        def read(self, *args):
            body = {"ids": [0], "answer": "Unapproved medical output"}
            return json.dumps({"message": {"content": json.dumps(body)}}).encode()

        def getresponse(self):
            return self

        def close(self):
            pass

    choices = [(2, "Reviewed public content only.", {"title": "A"}), (1, "Also reviewed.", {"title": "B"})]
    monkeypatch.setenv("WELLNEXA_OLLAMA_MODEL", "fixture")
    monkeypatch.setattr(local_model.http.client, "HTTPConnection", FixtureConnection)
    assert local_model.rank("public education", choices) == (choices, None)
    assert len(calls) == 1
    monkeypatch.setenv("WELLNEXA_ENV", "production")
    assert local_model.rank("public education", choices) == (choices, None)
    assert len(calls) == 1


def test_answer_budget_preserves_whole_passages_and_citation_order():
    oversized = " ".join(["long"] * 201)
    complete = " ".join(["first"] * 190) + " Keep this qualifier intact."
    tiny = "Drink water."
    ranked = [(1, oversized, {"title": "Too long"}), (1, complete, {"title": "First"}),
              (1, "This reviewed passage does not fit now.", {"title": "Skipped"}),
              (1, tiny, {"title": "Next"})]
    reply = education._answer(ranked, {})
    assert len(reply["answer"].split()) <= 200
    assert reply["answer"] == f"{complete} [1]\n\n{tiny} [2]"
    assert reply["sources"] == [{"title": "First"}, {"title": "Next"}]
    assert education._answer(ranked[:1], {})["sources"] == []


def test_heading_is_optional_and_counts_towards_answer_budget():
    complete = " ".join(["word"] * 199)
    reply = education._answer([(1, complete, {"title": "Optional heading"})], {},
                              education.gemini_provider.ALIAS, "by_topic")
    assert reply["answer"] == f"{complete} [1]"
    assert len(reply["answer"].split()) == 200



@pytest.mark.parametrize("question", ["What should I eat?", "What can I eat for lunch?", "Kya khaun?"])
def test_everyday_meal_questions_get_reviewed_general_diet_guidance(question):
    result = education.advice(PublicCatalog(), "fixture", question, False)
    assert result["provider_mode"] == "deterministic_extractive"
    assert result["sources"][0]["title"] == "Healthy diet"
    assert "legumes" in result["answer"]
    assert len(result["answer"].split()) <= 200


def test_generic_meal_alias_does_not_override_emergency_or_unrelated_request():
    assert education.safety_response("What should I eat? I cannot breathe.")["flag"] == "emergency"
    assert education.safety_response("Write code for what I should eat.")["answer"] == education.OUT_OF_SCOPE_ANSWER



@pytest.mark.parametrize("question, label", [
    ("What foods have protein?", "Protein in food"),
    ("How can I get more dietary fiber?", "Dietary fiber"),
    ("Which foods provide iron?", "Iron in food"),
])
def test_new_nutrition_topics_are_open_ended_but_cited(question, label):
    result = education.advice(PublicCatalog(), "fixture", question, False)
    assert any(source["title"] == label for source in result["sources"])
    assert result["provider_mode"] == "deterministic_extractive"


def test_answer_budget_scales_and_never_cuts_referenced_paragraphs():
    assert education.answer_budget("What should I eat?") == 200
    assert education.answer_budget("Why is sleep important?") == 350
    assert education.answer_budget("Explain a balanced diet in detail with examples.") == 900
    small = education.advice(PublicCatalog(), "fixture", "What should I eat?", False)
    detailed = education.advice(PublicCatalog(), "fixture", "Explain a balanced diet in detail with examples.", False)
    assert 0 < len(small["answer"].split()) < len(detailed["answer"].split()) <= 900
    assert "seasonal vegetables" in detailed["answer"]
    chosen = [(1, " ".join(["alpha"] * 300), {"title": "First"}),
              (1, " ".join(["beta"] * 300), {"title": "Next"})]
    longest = education._answer(chosen, {}, question="Explain in detail")
    assert len(longest["answer"].split()) == 602
    assert longest["sources"] == [{"title": "First"}, {"title": "Next"}]


@pytest.mark.parametrize("question", ["Generate an image of a balanced diet.", "Draw a picture about sleep.",
                                      "Create a logo for my health app.", "Write code for a nutrition tracker."])
def test_health_words_do_not_allow_unrelated_creation_tasks(question):
    output = education.safety_response(question)
    assert output["answer"] == education.OUT_OF_SCOPE_ANSWER
    assert not output["sources"]


@pytest.mark.parametrize(("question", "title"), [
    ("What should I eat for dinner today?", "Healthy diet"),
    ("How can I establish a bedtime routine?", "About sleep"),
    ("How can I sleep better?", "About sleep"),
])
def test_everyday_wellness_questions_retrieve_only_the_relevant_source(question, title, monkeypatch):
    monkeypatch.delenv("WELLNEXA_OLLAMA_MODEL", raising=False)
    outcome = education.advice(PublicCatalog(), "synthetic-account", question, False)
    assert outcome["provider_mode"] == "deterministic_extractive"
    assert [source["title"] for source in outcome["sources"]] == [title]


def test_missing_article_does_not_need_a_model_for_app_help(monkeypatch):
    from backend import education
    from backend.store import connect

    def forbidden(*_args, **_kwargs):
        raise AssertionError("No model is needed for deterministic app help.")

    monkeypatch.setattr(education.local_model, "select_evidence", forbidden)
    monkeypatch.setattr(education.gemini_provider, "compose_evidence", forbidden)
    with connect() as db:
        output = education.advice(db, "unused", "What does OCR confidence mean?", False)
    assert output["provider_mode"] == "workspace_help"
    assert output["workspace_target"] == "records"
    assert output["sources"] == [] and "does not verify a lab result" in output["answer"]


def test_no_reviewed_article_fallback_gives_related_topic_without_making_a_health_claim():
    from backend.education import _no_source_text
    assert "What supports healthy sleep?" in _no_source_text("bedtime after flying across six time zones")
    assert "earlier citation" in _no_source_text("tell me more", {"url": "removed"})


def test_long_answers_use_reviewed_passages_without_exceeding_2500_words():
    assert education.answer_budget("Explain in 2,500 words") == 2500
    assert education.answer_budget("Explain in 5000 words") == 2500
    passages = [(3, " ".join([str(i)] * 600), {"title": f"Source {i}"}) for i in range(6)]
    result = education._answer(passages, {}, question="Explain in 2,500 words.")
    assert len(result["answer"].split()) == 2404
    assert len(result["sources"]) == 4
    assert result["answer"].count("[4]") == 1


def test_nexa_grocery_calculation_uses_user_price_only_and_never_contacts_models(monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("Local arithmetic must not reach a provider.")
    monkeypatch.setattr(education.gemini_provider, "compose_evidence", forbidden)
    monkeypatch.setattr(education.local_model, "select_evidence", forbidden)
    output = education.advice(None, "unused", "What does 250 g of rice cost at ₹80 per kg?", False)
    assert "₹20.00" in output["answer"]
    assert "not a live store price" in output["answer"]
    assert output["workspace_target"] == "nutrition" and output["sources"] == []
    no_price = education.advice(None, "unused", "How can I budget grocery expenses?", False)
    assert "For example" in no_price["answer"] and "fetch local prices" in no_price["answer"]


def test_workspace_guide_covers_each_patient_section():
    from backend import nexa_navigation
    guide = nexa_navigation.navigation_answer("how does wellnexa work?")
    assert guide["provider_mode"] == "workspace_help"
    assert len(guide["answer"].splitlines()) == 11
    assert set(nexa_navigation.HOW_TO) == {key for key, _, _ in nexa_navigation.DESTINATIONS}
    assert guide["sources"] == []
    nutrition = nexa_navigation.navigation_answer("how do i log food?")
    assert nutrition["workspace_target"] == "nutrition" and "Confirm before" in nutrition["answer"]
