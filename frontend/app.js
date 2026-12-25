"use strict";
const $ = (id) => document.getElementById(id);
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const canSpeak = "speechSynthesis" in window;
const READY = Recognition ? "Press Speak and talk, or type." : "This browser can't take voice input. Please type, or use Chrome or Edge.";

let session = null;   // session id from the server
let busy = false;
let recogniser = null;
let startTrust = 0;
let handoff = false;  // the student was distressed, so the scene stopped for them
let round = 0;        // ignores answers that arrive after "Start again"

function setStatus(text, error = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", error);
}

const SCENES = { waiting: "", listening: "Listening to you", thinking: "Thinking", speaking: "Speaking" };

function setScene(name) {   // the label on Margaret's picture; #status is what screen readers hear
  document.body.dataset.scene = name;
  if (SCENES[name]) $("scene-text").textContent = SCENES[name];   // when waiting, the old words fade out
}

function setTalking(on) {
  if (!busy) setScene(on ? "speaking" : "waiting");   // an old line must not hide "Thinking"
}

function refresh(ended = false) {
  const off = busy || !session || ended;
  $("send").disabled = off;
  $("text").disabled = !session || ended;
  $("mic").disabled = off || !Recognition;
  $("finish").disabled = busy || !session || !document.querySelector(".student");
}

async function api(path, method = "POST", body) {
  let response;
  try {
    response = await fetch("/api" + path, {
      method, body: body && JSON.stringify(body),
      // the second header skips the tunnel's own warning page
      headers: { ...(body && { "Content-Type": "application/json" }), "ngrok-skip-browser-warning": "1" },
    });
  } catch {
    throw new Error("Can't reach the server. Check that it is still running, then try again.");
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === "string" ? data.detail : "Margaret is offline right now. Please try again later.");
  return data;
}

function addMessage(who, text, cue) {
  const item = document.createElement("li");
  const name = document.createElement("b");
  item.className = who;
  name.textContent = who === "student" ? "You" : "Margaret";
  item.append(name);
  if (cue) item.append(line("em", cue));   // seen, never spoken aloud
  item.append(text);   // text only, never HTML
  $("log").append(item);
  $("log").scrollTop = $("log").scrollHeight;
  return item;
}

const MOODS = {
  guarded: "Guarded: she feels pushed.",
  unsure: "Unsure: she is weighing you up.",
  warming: "Warming: she feels safe with you.",
};

function showMood({ trust, agitation, mood }, first = false) {
  $("mood").textContent = MOODS[mood] || "";
  for (const [id, value] of Object.entries({ trust, agitation })) {
    const change = value - $(id).value;
    const meter = $(id).parentElement;
    $(id).value = value;
    $(id + "-text").textContent = `${value} of 10`;
    meter.style.setProperty("--value", value);   // rolls the visible number
    // A new element each time, so the pop plays again. It stays until the next reply, in case it was missed.
    meter.querySelector(".delta").replaceChildren(...(change && !first ? [line("b", (change > 0 ? "+" : "−") + Math.abs(change))] : []));
  }
}

// --- Margaret's voice: made by the server; the browser's own voice is only a backup ---

let player = null;
let localVoice = true;
let speaking = 0;       // a new line or Stop makes older audio give up

const FEMALE = /female|hazel|susan|sonia|libby|zira|aria|jenny|samantha/i;

function stopSpeaking() {
  speaking++;
  if (document.body.dataset.scene === "speaking") setScene("waiting");
  player?.pause();
  if (canSpeak) speechSynthesis.cancel();
}

function pickBrowserVoice() {
  const voices = canSpeak ? speechSynthesis.getVoices() : [];
  const wanted = voices.filter((v) => v.lang.replace("_", "-") === "en-GB");
  const installed = wanted.filter((v) => v.localService);
  const female = (list) => list.find((v) => FEMALE.test(v.name));
  const match = female(installed) || female(wanted) || installed[0] || wanted[0];
  const english = voices.filter((v) => v.localService && v.lang.startsWith("en"));
  return { voice: match || female(english) || english[0] || null, matched: Boolean(match) };
}

function describeVoice() {
  const { voice, matched } = pickBrowserVoice();
  $("voice-note").textContent = localVoice || !$("voice").checked ? ""
    : !matched ? "The built-in voice isn't set up, and this browser has no British voice, so she will sound different. See the README."
    : voice.localService ? "" : "The built-in voice isn't set up. This online British voice sends Margaret's words to the browser maker.";
}

function speakWithBrowser(sentences) {
  if (!canSpeak) return;
  const { voice } = pickBrowserVoice();
  const mine = speaking;
  for (const sentence of sentences) {
    const line = new SpeechSynthesisUtterance(sentence);
    line.voice = voice;
    line.lang = voice?.lang || "en-GB";
    line.rate = 0.88;
    line.onstart = () => { if (mine === speaking) setTalking(true); };
    line.onend = line.onerror = () => { if (mine === speaking) setTalking(false); };
    speechSynthesis.speak(line);
  }
}

async function fetchSpeech(text, mood) {
  const response = await fetch("/api/speech", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, mood }),
  });
  if (!response.ok) throw new Error("no voice");
  return response.blob();
}

function play(blob) {
  return new Promise((done) => {
    const url = URL.createObjectURL(blob);
    const finish = () => { URL.revokeObjectURL(url); done(); };
    player = new Audio(url);   // a fresh one each time, so late events can't cut off the next sentence
    player.onplaying = () => setTalking(true);
    player.onended = player.onerror = player.onpause = finish;
    player.play().catch(finish);   // browsers block sound until the first click
  });
}

async function speak(text, mood) {
  stopSpeaking();
  if (!$("voice").checked) return;
  const mine = speaking;
  // One sentence at a time, so she starts talking sooner. The next one is made while this one plays.
  const sentences = text.split(/(?<=[.!?…])\s+(?=["'A-Z])/);
  let next = fetchSpeech(sentences[0], mood);
  for (let i = 0; i < sentences.length; i++) {
    let blob;
    try {
      blob = await next;
    } catch {
      if (mine === speaking) { setTalking(false); localVoice = false; describeVoice(); speakWithBrowser(sentences.slice(i)); }
      return;
    }
    if (mine !== speaking) return;
    if (i + 1 < sentences.length) { next = fetchSpeech(sentences[i + 1], mood); next.catch(() => {}); }
    await play(blob);
    if (mine !== speaking) return;
  }
  setTalking(false);
}

function stopListening() {
  recogniser?.abort();
  recogniser = null;
  $("mic-text").textContent = "Speak";
  $("mic").setAttribute("aria-pressed", "false");
  if (document.body.dataset.scene === "listening") setScene("waiting");
}

function finishListening(rec) {   // Done was pressed
  if (rec.done) return;
  rec.done = true;
  $("mic-text").textContent = "Sending…";
  $("mic").setAttribute("aria-pressed", "false");
  setStatus("Sending what you said…");
  // Phones may confirm the stop late or never, which left the button stuck on. The words are already in hand.
  setTimeout(() => { if (recogniser === rec) rec.finish(); }, 1500);
  rec.stop();
}

function listen() {
  if (recogniser) { finishListening(recogniser); return; }
  stopSpeaking();                                  // so the mic doesn't hear Margaret
  const rec = new Recognition();
  let earlier = "", heard = "", problem = "";
  recogniser = rec;
  rec.lang = navigator.language.startsWith("en") ? navigator.language : "en-GB";
  rec.interimResults = true;
  rec.continuous = !/Android/i.test(navigator.userAgent);   // Android repeats words in this mode; the restart below covers it
  rec.onresult = (event) => {
    if (recogniser !== rec) return;   // words that arrive after sending
    const words = [earlier, ...Array.from(event.results, (r) => r[0].transcript)].join(" ").replace(/\s+/g, " ").trim();
    heard = words.slice(0, 500);
    $("text").value = heard;
    if (words.length > 500) setStatus("That's as long as a message can be. Press Done to send it.");
  };
  rec.onerror = (event) => {
    if (event.error === "no-speech") return;   // a pause is fine: only Done ends the turn
    problem = {
      "not-allowed": "Microphone access is blocked. Allow it in the browser's address bar, or type instead.",
      "audio-capture": "No microphone was found. Please type instead.",
      "network": "Voice input needs an internet connection. Please type instead.",
    }[event.error] || "Voice input stopped working. Try again, or type instead.";
  };
  rec.onend = () => {
    if (recogniser !== rec) return;   // already sent, or cancelled by Start again or Finish
    if (!rec.done && !problem) {   // the browser gave up during a pause, so carry on listening
      earlier = heard;
      try { rec.start(); return; } catch { problem = "Voice input stopped working. Try again, or type instead."; }
    }
    rec.finish();
  };
  rec.finish = () => {
    stopListening();
    if (heard && !problem) send(heard);
    else setStatus(problem || "I didn't hear anything. Press Speak and try again.", Boolean(problem));
  };
  try { rec.start(); } catch { stopListening(); setStatus("Voice input could not start. Please type instead.", true); return; }
  $("mic-text").textContent = "Done";
  $("mic").setAttribute("aria-pressed", "true");
  setScene("listening");
  setStatus("Listening. Take your time, then press Done to send.");
}

async function send(text) {
  text = text.trim();
  if (!text || busy || !session) return;
  const mine = round;
  stopListening();
  busy = true;
  setScene("thinking");
  const item = addMessage("student", text);
  $("text").value = "";
  setStatus("Margaret is thinking…");
  refresh();
  let ended = false;
  try {
    const data = await api(`/sessions/${session}/messages`, "POST", { text });
    if (mine !== round) return;
    setScene("waiting");
    showMood(data);
    if (data.reply) addMessage("margaret", data.reply, data.cue);
    ended = data.mode !== "roleplay";
    handoff = data.mode === "student_handoff";
    if (ended) {
      $("notice").textContent = data.notice;
      $("notice").hidden = false;
      $("log").scrollTop = $("log").scrollHeight;   // the notice makes the list shorter
      setStatus("The scene has stopped.");
      if (data.mode === "student_handoff") speak(data.notice, "trainer");   // a clean voice: this is not Margaret
      else speak(data.reply, data.mood);
    } else {
      setStatus(READY);
      speak(data.reply, data.mood);
    }
  } catch (error) {
    if (mine !== round) return;
    setScene("waiting");
    item.remove();
    $("text").value = text;   // nothing the student said is lost
    setStatus(error.message, true);
  }
  busy = false;
  refresh(ended);
  if (ended) $("notice").focus(); else $("text").focus();
}

function line(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function quote(kind, title, words) {
  const box = document.createElement("div");
  box.className = "quote " + kind;
  box.append(line("p", title), line("blockquote", words));
  return box;
}

function showFeedback({ mode, feedback }) {
  const cards = Object.entries(feedback).map(([name, item]) => {
    const card = document.createElement("article");
    const title = line("h3", name[0].toUpperCase() + name.slice(1));
    title.append(line("span", item.score ? `${item.score} out of 5` : "Not assessed"));
    card.append(title);
    if (item.score) {
      const bar = document.createElement("progress");
      bar.max = 5;
      bar.value = item.score;
      bar.setAttribute("aria-hidden", "true");   // the heading already says the score
      card.append(bar);
    }
    card.append(line("p", item.comment));
    if (item.did_well) card.append(quote("well", "This worked well", item.did_well));
    if (item.to_improve) card.append(quote("improve", "Look again at", item.to_improve));
    card.append(quote("try", "Something to try", item.next_try));
    return card;
  });
  $("cards").replaceChildren(...$("cards").querySelectorAll(".mine"), ...cards);   // they may have reflected already
  $("cards").removeAttribute("aria-busy");
  $("again").hidden = false;
  $("journey").textContent = mode === "student_handoff" ? ""
    : `Margaret's trust in you started at ${startTrust} out of 10 and ended at ${$("trust").value}.`;
  $("feedback-intro").textContent = mode === "student_handoff"
    ? "Please speak to your trainer first. This feedback can wait, and you can go through it together."
    : "This is about how you spoke with Margaret, not whether she had a shower. The quotes are your own words.";
}

function showWriting() {   // they reflect while the feedback is written; empty cards show if they are quicker
  $("feedback-intro").textContent = "Writing your feedback…";
  $("journey").textContent = "";
  $("again").hidden = true;
  $("cards").setAttribute("aria-busy", "true");
  $("cards").replaceChildren(...Array.from({ length: 3 }, () => {
    const card = document.createElement("article");
    card.className = "skeleton";
    return card;
  }));
  $("chat").hidden = true;
  $("feedback").hidden = false;
  // Think first, then read the feedback. A distressed student is never asked to.
  showStep(handoff ? "results" : "reflect");
}

function showStep(step) {
  $("reflect").hidden = step !== "reflect";
  $("results").hidden = step !== "results";
  $("feedback-title").textContent = step === "reflect" ? "Before your feedback" : "Your feedback";
  document.querySelector("main").scrollTop = 0;
  $("feedback-title").focus();
}

function showResults(event) {
  event.preventDefault();
  const words = $("reflection").value.trim();   // stays on this page, never sent
  if (words) {
    const card = document.createElement("article");
    card.className = "mine";
    card.append(line("h3", "Your reflection"), line("p", words));
    $("cards").prepend(card);
  }
  showStep("results");
}

async function finish() {
  if (busy || !session) return;
  const mine = round;
  const ended = !$("notice").hidden;
  stopListening();
  stopSpeaking();
  busy = true;
  refresh(ended);
  showWriting();
  try {
    const data = await api(`/sessions/${session}/finish`);
    if (mine !== round) return;
    session = null;
    showFeedback(data);
  } catch (error) {
    if (mine !== round) return;
    $("feedback").hidden = true;   // back to the conversation, so they can try again
    $("chat").hidden = false;
    setStatus(error.message, true);
  }
  busy = false;
  refresh(ended);
  if (session) $("finish").focus();
}

async function start() {
  const mine = ++round;
  stopListening();
  stopSpeaking();
  if (session) api(`/sessions/${session}`, "DELETE").catch(() => {});
  session = null;
  handoff = false;
  busy = false;
  setScene("waiting");
  $("log").replaceChildren();
  $("text").value = $("reflection").value = "";
  $("notice").hidden = $("feedback").hidden = true;
  $("chat").hidden = false;
  refresh();
  setStatus("Starting…");
  try {
    const data = await api("/sessions");
    if (mine !== round) return;
    session = data.id;
    startTrust = data.trust;
    showMood(data, true);
    addMessage("margaret", data.reply);
    speak(data.reply, data.mood);
    refresh();
    await waitForModel(mine);
  } catch (error) {
    if (mine === round) setStatus(error.message, true);
  }
}

async function waitForModel(mine) {
  while (mine === round && !busy) {
    const health = await api("/health", "GET");
    localVoice = health.voice;
    describeVoice();
    if (mine !== round || busy) return;
    if (health.ready) return setStatus(READY);
    if (!health.installed) setStatus(`Margaret isn't available. Start Ollama and check that ${health.model} is installed.`, true);
    else setStatus("Margaret is waking up. The first start can take up to a minute.");
    await new Promise((done) => setTimeout(done, 2000));
  }
}

$("form").addEventListener("submit", (event) => { event.preventDefault(); send($("text").value); });
$("mic").addEventListener("click", listen);
$("finish").addEventListener("click", finish);
$("reset").addEventListener("click", start);
$("reflect").addEventListener("submit", showResults);
$("again").addEventListener("click", start);
$("voice").addEventListener("change", () => { if (!$("voice").checked) stopSpeaking(); describeVoice(); });
if (canSpeak) speechSynthesis.addEventListener("voiceschanged", describeVoice);   // browsers load voices late
describeVoice();
if (["localhost", "127.0.0.1"].includes(location.hostname)) $("where").textContent = "What you type, and Margaret's built-in voice, stay on this computer.";
window.addEventListener("pagehide", () => {
  stopSpeaking();
  if (session) fetch(`/api/sessions/${session}`, { method: "DELETE", keepalive: true });
});
start();
