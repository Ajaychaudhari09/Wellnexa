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


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("WELLNEXA_GEMINI_ENABLED", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-do-not-send")


def test_accepts_only_reviewed_whole_passages_and_known_topics(enabled, monkeypatch):
    def request(key, payload):
        body = json.loads(payload["contents"][0]["parts"][0]["text"])
        assert body["topics"] == ["activity", "sleep"]
        assert "synthetic-do-not-send" == key and key not in json.dumps(payload)
        return response({"confident": True, "ids": [1, 0]}, extra={"thoughtSignature": "fixture"})
    monkeypatch.setattr(gemini, "_post", request)
    choices = reviewed_choice()
    assert gemini.select_evidence(["sleep", "activity", "private"], choices) == (choices[::-1], gemini.ALIAS)


@pytest.mark.parametrize("reply", [
    response({"confident": False, "ids": [0]}),
    response({"confident": True, "ids": [0, 0]}),
    response({"confident": True, "ids": [True]}),
    response({"confident": True, "ids": [999]}),
    response({"confident": True, "ids": [0], "prose": "Do not display"}),
    response({"confident": True, "ids": [0]}, "SAFETY"),
    response({"confident": True, "ids": [0]}, extra={"functionCall": {}}),
    response('{"confident": false, "confident": true, "ids": [0]}'),
    {"promptFeedback": {"blockReason": "SAFETY"}},
    response("not JSON"),
])
def test_bad_responses_keep_local_answer(enabled, monkeypatch, reply):
    monkeypatch.setattr(gemini, "_post", lambda *_: reply)
    choices = reviewed_choice()
    assert gemini.select_evidence(["activity"], choices) == (choices, None)


def test_provider_timeout_keeps_local_answer(enabled, monkeypatch):
    def timeout(*_):
        raise httpx.ReadTimeout("synthetic")
    monkeypatch.setattr(gemini, "_post", timeout)
    choices = reviewed_choice()
    assert gemini.select_evidence(["activity"], choices) == (choices, None)
