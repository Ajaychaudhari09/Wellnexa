import json

import httpx
import pytest

from backend import gemini_provider as gemini
from backend.seed import SOURCES


def reviewed_choice():
    rows = (s for s in SOURCES if s[0] in {"About sleep", "Physical activity"})
    return [(8.0, summary, {"title": title, "publisher": publisher, "url": url})
            for title, publisher, url, _, summary in rows]


def response(content, reason="STOP", extra=None):
    result = {"text": content if isinstance(content, str) else json.dumps(content)}
    result.update(extra or {})
    return {"candidates": [{"finishReason": reason, "content": {"parts": [result]}}]}


PILOT = {"id": "a" * 32, "role": "patient", "email_verified": True}


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("WELLNEXA_GEMINI_PILOT_USER_ID", PILOT["id"])
    monkeypatch.setenv("WELLNEXA_GEMINI_PILOT_ENABLED", "1")
    monkeypatch.setenv("WELLNEXA_GEMINI_ADULT_DEPLOYMENT", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-do-not-send")


def test_accepts_only_reviewed_whole_passages_and_known_topics(enabled, monkeypatch):
    def request(key, payload):
        body = json.loads(payload["contents"][0]["parts"][0]["text"])
        assert body["topics"] == ["activity", "sleep"]
        assert "synthetic-do-not-send" == key and key not in json.dumps(payload)
        return response({"confident": True, "ids": [1, 0], "layout": "by_topic"}, extra={"thoughtSignature": "fixture"})
    monkeypatch.setattr(gemini, "_post", request)
    choices = reviewed_choice()
    assert gemini.compose_evidence(["sleep", "activity", "private"], choices, user=PILOT) == (choices[::-1], gemini.ALIAS, "by_topic")


@pytest.mark.parametrize("reply", [
    response({"confident": False, "ids": [0], "layout": "overview"}),
    response({"confident": True, "ids": [0, 0], "layout": "overview"}),
    response({"confident": True, "ids": [True], "layout": "overview"}),
    response({"confident": True, "ids": [999], "layout": "overview"}),
    response({"confident": True, "ids": [0], "layout": "overview", "prose": "Do not display"}),
    response({"confident": True, "ids": [0], "layout": "overview"}, "SAFETY"),
    response({"confident": True, "ids": [0], "layout": "overview"}, extra={"functionCall": {}}),
    response('{"confident": false, "confident": true, "ids": [0], "layout": "overview"}'),
    {"promptFeedback": {"blockReason": "SAFETY"}},
    response("not JSON"),
])
def test_bad_responses_keep_local_answer(enabled, monkeypatch, reply):
    monkeypatch.setattr(gemini, "_post", lambda *_: reply)
    choices = reviewed_choice()
    assert gemini.compose_evidence(["activity"], choices, user=PILOT) == (choices, None, None)


def test_provider_timeout_keeps_local_answer(enabled, monkeypatch):
    def timeout(*_):
        raise httpx.ReadTimeout("synthetic")
    monkeypatch.setattr(gemini, "_post", timeout)
    choices = reviewed_choice()
    assert gemini.compose_evidence(["activity"], choices, user=PILOT) == (choices, None, None)


@pytest.mark.parametrize("layout", ["freeform", [], {"heading": "untrusted"}, None, "by_topic"])
def test_unknown_or_unsupported_layout_falls_back(enabled, monkeypatch, layout):
    monkeypatch.setattr(gemini, "_post", lambda *_: response({"confident": True, "ids": [0], "layout": layout}))
    choices = reviewed_choice()
    assert gemini.compose_evidence(["activity"], choices, user=PILOT) == (choices, None, None)


def test_disabled_without_adult_deployment_acknowledgement(enabled, monkeypatch):
    monkeypatch.delenv("WELLNEXA_GEMINI_ADULT_DEPLOYMENT")
    monkeypatch.setattr(gemini, "_post", lambda *_: pytest.fail("Gemini must default off"))
    choices = reviewed_choice()
    assert not gemini.enabled()
    assert gemini.compose_evidence(["activity"], choices, user=PILOT) == (choices, None, None)


def test_editorial_topics_are_locally_restricted_and_use_exact_cited_rows(enabled, monkeypatch):
    from backend import education

    choices = reviewed_choice()

    def request(key, payload):
        body = json.loads(payload["contents"][0]["parts"][0]["text"])
        assert body["topics"] == ["sleep"]
        assert body["passages"] == [{"id": 0, "text": choices[1][1]}]
        return response({"confident": True, "ids": [0], "layout": "overview"})

    monkeypatch.setattr(gemini, "_post", request)
    selected, alias, layout = gemini.compose_evidence(["sleep", "irrelevant"], choices, user=PILOT)
    assert selected == [choices[1]]
    answer = education._answer(selected, {}, alias, layout)
    assert answer["answer"] == choices[1][1] + " [1]"
    assert answer["sources"] == [choices[1][2]]


def test_editorial_layout_only_renders_trusted_source_text(enabled, monkeypatch):
    from backend import education

    monkeypatch.setattr(gemini, "_post", lambda *_: response(
        {"confident": True, "ids": [1, 0], "layout": "by_topic"}))
    choices = reviewed_choice()
    selected, alias, layout = gemini.compose_evidence(["sleep", "activity"], choices, user=PILOT)
    answer = education._answer(selected, {}, alias, layout)
    assert answer["sources"] == [choice[2] for choice in choices[::-1]]
    assert answer["answer"].split("\n\n") == [
        f"{source['title']}\n{summary} [{n}]" for n, (_, summary, source) in enumerate(choices[::-1], 1)
    ]



@pytest.mark.parametrize("config", [None, "*", "a" * 31, "a" * 32 + "," + "b" * 32])
def test_missing_or_invalid_single_pilot_id_keeps_gemini_off(enabled, monkeypatch, config):
    if config is None:
        monkeypatch.delenv("WELLNEXA_GEMINI_PILOT_USER_ID")
    else:
        monkeypatch.setenv("WELLNEXA_GEMINI_PILOT_USER_ID", config)
    assert not gemini.enabled()
    assert not gemini.allowed_for(PILOT)


def test_old_public_flag_cannot_enable_new_pilot(enabled, monkeypatch):
    monkeypatch.delenv("WELLNEXA_GEMINI_PILOT_ENABLED")
    monkeypatch.setenv("WELLNEXA_GEMINI_ENABLED", "1")
    assert not gemini.allowed_for(PILOT)



def test_adult_beta_requires_exact_invite_verified_email_patient_role_and_adult_configuration(enabled, monkeypatch):
    monkeypatch.delenv("WELLNEXA_GEMINI_PILOT_ENABLED")
    monkeypatch.setenv("WELLNEXA_GEMINI_ADULT_BETA_ENABLED", "1")
    second = "b" * 32
    monkeypatch.setenv("WELLNEXA_GEMINI_ADULT_BETA_USER_IDS", f'{PILOT["id"]}, {second}')
    assert gemini.allowed_for(PILOT)
    assert gemini.allowed_for(dict(PILOT, id=second))
    assert not gemini.allowed_for(dict(PILOT, id="c" * 32))
    assert not gemini.allowed_for(dict(PILOT, email_verified=False))
    assert not gemini.allowed_for(dict(PILOT, role="doctor"))
    monkeypatch.delenv("WELLNEXA_GEMINI_ADULT_DEPLOYMENT")
    assert not gemini.allowed_for(PILOT)


@pytest.mark.parametrize("bad", [
    "", "*", "a" * 32 + ",", "a" * 32 + "," + "a" * 32,
    ",".join(f"{i:032x}" for i in range(11)),
])
def test_adult_beta_malformed_list_denies_beta_without_disrupting_pilot(enabled, monkeypatch, bad):
    monkeypatch.setenv("WELLNEXA_GEMINI_ADULT_BETA_ENABLED", "1")
    monkeypatch.setenv("WELLNEXA_GEMINI_ADULT_BETA_USER_IDS", bad)
    assert not gemini._adult_beta_ids()
    assert gemini.allowed_for(PILOT)
    assert not gemini.allowed_for(dict(PILOT, id="b" * 32))
