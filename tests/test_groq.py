"""Groq first, local model second. Both are stand-ins, so nothing is sent and no key is needed."""
import json

import httpx
import pytest

from backend import main, margaret

HELLO = [{"role": "user", "content": "Hello"}]


@pytest.fixture
def groq(monkeypatch):
    seen = {"requests": [], "answer": lambda: httpx.Response(200, json={"choices": [{"message": {"content": "from groq"}}]})}

    def handle(request):
        seen["requests"].append(request)
        return seen["answer"]()

    monkeypatch.setattr(margaret, "GROQ_KEY", "test-key")
    monkeypatch.setattr(margaret, "_groq_rests_until", 0.0)
    monkeypatch.setattr(margaret, "_groq", httpx.Client(base_url="https://groq.test/openai/v1", transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(margaret, "ask_local", lambda *args: "from laptop")
    return seen


def test_groq_answers_when_there_is_a_key(groq):
    assert margaret.ask(HELLO, 0.4) == "from groq"
    request = groq["requests"][0]
    body = json.loads(request.content)
    assert request.headers["authorization"] == "Bearer test-key"
    assert (body["model"], body["temperature"], body["reasoning_effort"]) == (margaret.GROQ_MODEL, 0.4, "none")


def test_labels_are_sent_in_the_strict_form_groq_accepts(groq):
    margaret.ask(HELLO, 0, margaret._LABEL_SCHEMA)
    sent = json.loads(groq["requests"][0].content)["response_format"]["json_schema"]
    assert sent["strict"] and sent["schema"]["additionalProperties"] is False
    assert "maxItems" not in sent["schema"]["properties"]["labels"]
    assert margaret._LABEL_SCHEMA["properties"]["labels"]["maxItems"] == 4  # the local model still gets it


def test_without_a_key_nothing_goes_online(groq, monkeypatch):
    monkeypatch.setattr(margaret, "GROQ_KEY", "")
    assert margaret.ask(HELLO, 0) == "from laptop"
    assert not groq["requests"]


@pytest.mark.parametrize("answer", [
    lambda: httpx.Response(429, headers={"retry-after": "30"}), lambda: httpx.Response(401), lambda: httpx.Response(500),
    lambda: httpx.Response(200, json={"choices": []}), lambda: httpx.Response(200, text="not json"),
    lambda: httpx.Response(200, json={"choices": [{"message": {"content": None}}]})])
def test_the_laptop_takes_over_and_groq_is_left_alone_for_a_while(groq, answer):
    groq["answer"] = answer
    assert [margaret.ask(HELLO, 0) for _ in range(3)] == ["from laptop"] * 3
    assert len(groq["requests"]) == 1


def test_a_lost_connection_uses_the_laptop_and_groq_is_tried_again_later(groq, monkeypatch, caplog):
    works = groq["answer"]

    def lost():
        raise httpx.ConnectError("no internet")

    groq["answer"] = lost
    assert margaret.ask(HELLO, 0) == "from laptop"
    assert "test-key" not in caplog.text and "Hello" not in caplog.text
    groq["answer"] = works
    monkeypatch.setattr(margaret, "_groq_rests_until", 0.0)
    assert margaret.ask(HELLO, 0) == "from groq"


def test_the_page_is_told_when_groq_is_used(groq):
    assert main.health()["groq"] and main.health()["ready"]


def test_key_is_read_from_the_private_file(monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(margaret, "__file__", str(tmp_path / "backend" / "margaret.py"))
    assert margaret._read_key() == ""
    (tmp_path / ".env").write_text('OTHER=1\nGROQ_API_KEY="abc"\n', encoding="utf-8")
    assert margaret._read_key() == "abc"
