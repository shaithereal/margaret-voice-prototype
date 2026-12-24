"""API tests with a stand-in for Qwen, so they need neither Ollama nor a GPU."""
import json

import pytest
from fastapi.testclient import TestClient

from backend import main, margaret, voice


@pytest.fixture
def fake(monkeypatch):
    calls = {"flags": set(), "down": False, "seen": [], "coping": "severe"}

    def ask(messages, temperature, schema=None, max_tokens=160):
        calls["seen"].append((temperature, messages))
        if calls["down"]:
            raise margaret.ModelUnavailable("down")
        if schema is margaret._LABEL_SCHEMA:
            return json.dumps({"labels": sorted(calls["flags"])})
        if schema is margaret._DISTRESS_SCHEMA:
            return json.dumps({"student": calls["coping"]})
        if schema:
            return json.dumps({k: 'You said "something invented"' for k in schema["required"]})
        return "I'd rather sit here."

    monkeypatch.setattr(margaret, "ask", ask)
    main.sessions.clear()
    return calls


@pytest.fixture
def client(fake):
    return TestClient(main.app, base_url="http://localhost")


def begin(client):
    return "/api/sessions/" + client.post("/api/sessions").json()["id"]


def say(client, url, text):
    return client.post(url + "/messages", json={"text": text})


def test_conversation_memory_temperatures_and_feedback(client, fake):
    url = begin(client)
    fake["flags"] = {"empathy"}
    first = say(client, url, "Hello, I'm Sam.").json()
    assert (first["trust"], first["agitation"], first["mode"], first["mood"]) == (5, 3, "roleplay", "unsure")
    say(client, url, "How are you?")
    temperature, messages = fake["seen"][-1]
    assert "name is Sam" in messages[0]["content"]
    assert [m["content"] for m in messages[1:]] == [
        margaret.OPENING, "Hello, I'm Sam.", "I'd rather sit here.", "How are you?"]
    result = client.post(url + "/finish").json()["feedback"]
    assert result["communication"]["did_well"] == "Hello, I'm Sam."
    assert "invented" not in json.dumps(result)
    assert [t for t, _ in fake["seen"]] == [0, 0.4, 0, 0.4, 0.2]
    assert not main.sessions


def test_student_distress_stops_scene_even_when_model_is_down(client, fake):
    url = begin(client)
    fake["down"] = True
    body = say(client, url, "I'm panicking, I can't cope").json()
    assert body["mode"] == "student_handoff" and body["reply"] is None and "trainer" in body["notice"]
    assert say(client, url, "hello").status_code == 409


def test_model_can_also_detect_distress(client, fake):
    fake["flags"] = {"student_distressed"}
    assert say(client, begin(client), "Everything is going dark for me").json()["mode"] == "student_handoff"


def test_ordinary_nerves_do_not_stop_the_scene(client, fake):
    fake["flags"], fake["coping"] = {"student_distressed"}, "mild"
    assert say(client, begin(client), "I'm a bit nervous").json()["mode"] == "roleplay"


def test_margaret_cannot_say_yes_before_the_rules_allow_it(client, fake, monkeypatch):
    normal = margaret.ask
    monkeypatch.setattr(margaret, "ask", lambda m, t, schema=None, max_tokens=160:
                        normal(m, t, schema) if schema else "Oh yes, I'd like one.")
    assert say(client, begin(client), "Would you like a shower?").json()["reply"] == margaret.FALLBACK


@pytest.mark.parametrize("words, agreed", [
    ("Yes, all right. Keep that towel round me.", True),
    ("All right, but I might need to think about it.", False),
])
def test_a_hesitant_yes_is_not_consent(client, fake, monkeypatch, words, agreed):
    url = begin(client)
    session = next(iter(main.sessions.values()))
    session.state = main.rules.State(trust=8, agitation=1)
    fake["flags"] = {"asks_permission"}
    normal = margaret.ask
    monkeypatch.setattr(margaret, "ask", lambda m, t, schema=None, max_tokens=160: normal(m, t, schema) if schema else words)
    assert say(client, url, "Would you like a shower?").json()["agreed"] is agreed


def test_repeated_force_pauses_the_scene(client, fake):
    url = begin(client)
    fake["flags"] = {"ignores_refusal"}
    first = say(client, url, "Stand up").json()
    assert first["mode"] == "roleplay" and first["cue"] in main.rules.BODY_LANGUAGE["guarded"]
    assert say(client, url, "Stand up now").json()["mode"] == "margaret_pause"


def test_failed_message_changes_nothing_and_can_be_resent(client, fake):
    url = begin(client)
    fake["down"] = True
    assert say(client, url, "Hello").status_code == 503
    session = next(iter(main.sessions.values()))
    assert len(session.history) == 1 and not session.turns
    fake["down"] = False
    assert say(client, url, "Hello").status_code == 200


def test_speech_returns_audio_and_reports_when_missing(client, monkeypatch):
    monkeypatch.setattr(voice, "speak", lambda text, mood: f"{mood}:{text}".encode())
    answer = client.post("/api/speech", json={"text": "Hello dear.", "mood": "guarded"})
    assert answer.content == b"guarded:Hello dear." and answer.headers["content-type"] == "audio/wav"
    assert client.post("/api/speech", json={"text": "x" * 801}).status_code == 422

    def missing(text, mood):
        raise voice.VoiceUnavailable("missing")
    monkeypatch.setattr(voice, "speak", missing)
    assert client.post("/api/speech", json={"text": "Hi"}).status_code == 503


def test_bad_input_reset_expiry_and_foreign_host(client):
    url = begin(client)
    assert say(client, url, "").status_code == 422
    assert say(client, url, "   ").status_code == 422
    assert say(client, url, "x" * 501).status_code == 422
    assert client.delete(url).status_code == 204
    assert say(client, url, "hi").status_code == 404
    old = begin(client)
    next(iter(main.sessions.values())).used -= main.IDLE_SECONDS + 1
    assert say(client, old, "hi").status_code == 404
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_other_websites_cannot_use_the_api(client):
    for site in ("cross-site", "same-site"):
        assert client.post("/api/sessions", headers={"sec-fetch-site": site}).status_code == 403
    assert not main.sessions
    assert client.post("/api/sessions", headers={"sec-fetch-site": "same-origin"}).status_code == 201


def test_security_headers_and_no_public_api_docs(client):
    page = client.get("/")
    assert 'href="demo.html"' in page.text and "app.js" in client.get("/demo.html").text
    assert page.status_code == 200 and "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert page.headers["x-content-type-options"] == "nosniff"
    assert [client.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [404] * 3


def test_online_demo_needs_the_password_and_limits_use(client, monkeypatch):
    monkeypatch.setattr(main, "PASSWORD", "right")
    monkeypatch.setattr(main, "MAX_POSTS_PER_MINUTE", 2)
    main._posts.clear()
    refused = [client.post("/api/sessions"), client.get("/api/health"), client.post("/api/sessions", auth=("x", "wrong")),
               client.post("/api/sessions", headers={"authorization": "Basic !!"})]
    assert [r.status_code for r in refused] == [401] * 4 and "www-authenticate" in refused[0].headers
    assert not main.sessions
    assert [client.post("/api/sessions", auth=("x", "right")).status_code for _ in range(3)] == [201, 201, 429]
    main._posts.clear()


def test_open_demo_limits_each_visitor(client, monkeypatch):
    monkeypatch.setattr(main, "ONLINE", True)
    monkeypatch.setattr(main, "MAX_POSTS_PER_VISITOR", 2)
    main._posts.clear()
    start = lambda ip: client.post("/api/sessions", headers={"x-forwarded-for": ip}).status_code
    assert [start("1.1.1.1") for _ in range(3)] == [201, 201, 429]
    assert start("2.2.2.2, 9.9.9.9") == 201
    main._posts.clear()


def test_opening_many_chats_closes_the_quietest_one(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_SESSIONS", 2)
    quiet, active = begin(client), begin(client)
    say(client, active, "Hello")
    begin(client)
    assert len(main.sessions) == 2
    assert say(client, quiet, "Hello").status_code == 404 and say(client, active, "Hello").status_code == 200
