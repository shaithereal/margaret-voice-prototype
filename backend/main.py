"""Web server. Conversations live only in this process's memory and are never written to disk."""
import base64
import os
import secrets
import threading
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import margaret, rules, voice

IDLE_SECONDS = 30 * 60
MAX_SESSIONS = 50
ONLINE = bool(os.getenv("MARGARET_ONLINE"))  # set by go-online.bat: turns on the limits below
PASSWORD = os.getenv("MARGARET_PASSWORD", "")  # optional: set it to lock the online demo
MAX_POSTS_PER_MINUTE = 120  # shared by all visitors: one laptop answers everyone
MAX_POSTS_PER_VISITOR = 40  # about 8 spoken replies a minute
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; media-src blob:; object-src 'none'; "
                               "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
}


@dataclass
class Session:
    state: rules.State = field(default_factory=rules.State)
    history: list[dict] = field(default_factory=lambda: [{"role": "assistant", "content": margaret.OPENING}])
    turns: list[tuple[str, set[str]]] = field(default_factory=list)
    mode: str = "roleplay"
    used: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)


sessions: dict[str, Session] = {}
_posts: deque[tuple[float, str]] = deque()  # (time, visitor), kept for one minute
_warm = threading.Event()


def _warm_up():
    try:
        margaret.ask_local([{"role": "user", "content": "Hello"}], 0, max_tokens=1)  # keeps the backup ready too
        _warm.set()
    except margaret.ModelUnavailable:
        pass  # /api/health reports it, and the first message tries again


def _warm_voice():
    try:
        voice.speak("Hello.")
    except voice.VoiceUnavailable:
        pass  # the page falls back to the browser's voice


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=_warm_up, daemon=True).start()
    threading.Thread(target=_warm_voice, daemon=True).start()
    yield
    sessions.clear()


app = FastAPI(title="Margaret voice prototype", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def _password_ok(header: str) -> bool:
    try:
        given = base64.b64decode(header.removeprefix("Basic "), validate=True).partition(b":")[2]
    except ValueError:
        return False
    return secrets.compare_digest(given, PASSWORD.encode())


def _too_busy(request: Request) -> bool:
    # shortcut: this header can be faked by going round Vercel; the shared limit still holds then.
    visitor = request.headers.get("x-forwarded-for", "").partition(",")[0].strip()
    now = time.monotonic()
    while _posts and _posts[0][0] < now - 60:
        _posts.popleft()
    if len(_posts) >= MAX_POSTS_PER_MINUTE or sum(v == visitor for _, v in _posts) >= MAX_POSTS_PER_VISITOR:
        return True
    _posts.append((now, visitor))
    return False


@app.middleware("http")
async def protect(request: Request, call_next):
    # Browsers say where a request came from. Without this, any website open in another tab could use the API.
    foreign = request.headers.get("sec-fetch-site", "none") not in ("same-origin", "none")
    if foreign and request.method not in ("GET", "HEAD"):
        response = JSONResponse({"detail": "Requests from other websites are not allowed."}, 403)
    elif PASSWORD and request.url.path.startswith("/api") and not _password_ok(request.headers.get("authorization", "")):
        response = JSONResponse({"detail": "Please reload the page and enter the demo password."}, 401,
                                {"WWW-Authenticate": 'Basic realm="Margaret demo"'})
    elif (ONLINE or PASSWORD) and request.method == "POST" and _too_busy(request):
        response = JSONResponse({"detail": "Margaret is busy. Please wait a minute and try again."}, 429)
    else:
        response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=800)
    mood: Literal["guarded", "unsure", "warming", "trainer"] = "unsure"


def _drop_idle():
    cutoff = time.monotonic() - IDLE_SECONDS
    for key in [k for k, s in list(sessions.items()) if s.used < cutoff]:
        sessions.pop(key, None)


def _find(session_id: str) -> Session:
    _drop_idle()
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(404, "This session has ended. Please start again.")
    session.used = time.monotonic()
    return session


def _view(session: Session, reply: str | None = None, notice: str | None = None, cue: str | None = None) -> dict:
    s = session.state
    return {"mode": session.mode, "reply": reply, "notice": notice, "cue": cue,
            "mood": rules.mood(s), "trust": s.trust, "agitation": s.agitation, "agreed": s.agreed}


@app.get("/api/health")
def health():
    installed = margaret.model_ready()
    return {"model": margaret.MODEL, "installed": installed, "ready": bool(margaret.GROQ_KEY) or (installed and _warm.is_set()),
            "groq": bool(margaret.GROQ_KEY), "voice": voice.available()}


@app.post("/api/sessions", status_code=201)
def start():
    _drop_idle()
    if len(sessions) >= MAX_SESSIONS:
        # Close the quietest chat, so nobody can block the demo by opening many.
        sessions.pop(min(sessions, key=lambda k: sessions[k].used), None)
    session_id = uuid.uuid4().hex
    sessions[session_id] = Session()
    return {"id": session_id, **_view(sessions[session_id], margaret.OPENING)}


@app.post("/api/sessions/{session_id}/messages")
def send(session_id: str, message: Message):
    session = _find(session_id)
    text = rules.normalise(message.text)
    if not text:
        raise HTTPException(422, "Please say or type something.")
    with session.lock:
        if session.mode != "roleplay":
            raise HTTPException(409, "This scene has ended. See your feedback or start again.")
        # The keyword check runs first, so the safety stop works even if the model is down.
        if rules.student_in_distress(text):
            session.mode = "student_handoff"
            return _view(session, notice=rules.STUDENT_HANDOFF)
        try:
            labels, distressed = margaret.label(text, session.state.agreed)
            if distressed:
                session.mode = "student_handoff"
                return _view(session, notice=rules.STUDENT_HANDOFF)
            state = rules.next_state(session.state, text, labels)
            just_agreed = state.agreed and not session.state.agreed
            reply = margaret.reply(session.history, text, state, just_agreed, "ignores_refusal" in labels)
            if just_agreed and margaret.sounds_unsure(reply):
                state = replace(state, agreed=False)  # a hesitant yes is not consent
        except margaret.ModelUnavailable:
            raise HTTPException(503, "Margaret can't answer right now. Check that Ollama is running, then send it again.")
        _warm.set()
        # Saved only after both model calls worked, so a failed message can be sent again safely.
        cue = rules.body_language(session.state, state, len(session.turns) + 1)
        session.state = state
        session.turns.append((text, labels))
        session.history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        if state.agitation >= rules.PAUSE_AT_AGITATION:
            session.mode = "margaret_pause"
            return _view(session, reply, rules.MARGARET_PAUSE, cue)
        return _view(session, reply, cue=cue)


@app.post("/api/sessions/{session_id}/finish")
def finish(session_id: str):
    session = _find(session_id)
    with session.lock:
        feedback = margaret.word_feedback(rules.score(session.turns))
        sessions.pop(session_id, None)
        return {"mode": session.mode, "feedback": feedback}


@app.delete("/api/sessions/{session_id}", status_code=204)
def reset(session_id: str):
    sessions.pop(session_id, None)


@app.post("/api/speech")
def speech(line: Speech):
    try:
        return Response(voice.speak(line.text, line.mood), media_type="audio/wav", headers={"Cache-Control": "no-store"})
    except voice.VoiceUnavailable:
        raise HTTPException(503, "The built-in voice is not available.")


app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "frontend", html=True))
