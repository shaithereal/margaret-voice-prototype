"use strict";
const $ = (id) => document.getElementById(id);
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const canSpeak = "speechSynthesis" in window;
const READY = Recognition ? "Press Speak and talk, or type." : "This browser can't take voice input. Please type, or use Chrome or Edge.";

let session = null;   // session id from the server
let busy = false;
let recogniser = null;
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
      method, headers: body && { "Content-Type": "application/json" }, body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Can't reach the server. Check that it is still running, then try again.");
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === "string" ? data.detail : "Something went wrong. Please try again.");
  return data;
}

function addMessage(who, text) {
  const item = document.createElement("li");
  const name = document.createElement("b");
  item.className = who;
  name.textContent = who === "student" ? "You" : "Margaret";
  item.append(name, text);   // text only, never HTML
  $("log").append(item);
  $("log").scrollTop = $("log").scrollHeight;
  return item;
}

function showMood({ trust, agitation }) {
  for (const [id, value] of Object.entries({ trust, agitation })) {
    $(id).value = value;
    $(id + "-text").textContent = `${value} of 10`;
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

function listen() {
  if (recogniser) { recogniser.stop(); return; }   // second press: finish and send
  stopSpeaking();                                  // so the mic doesn't hear Margaret
  const rec = new Recognition();
  let heard = "", problem = "";
  recogniser = rec;
  rec.lang = navigator.language.startsWith("en") ? navigator.language : "en-GB";
  rec.interimResults = true;
  rec.onresult = (event) => {
    heard = Array.from(event.results, (r) => r[0].transcript).join(" ").trim().slice(0, 500);
    $("text").value = heard;
  };
  rec.onerror = (event) => {
    problem = {
      "not-allowed": "Microphone access is blocked. Allow it in the browser's address bar, or type instead.",
      "no-speech": "I didn't hear anything. Press Speak and try again.",
      "audio-capture": "No microphone was found. Please type instead.",
      "network": "Voice input needs an internet connection. Please type instead.",
    }[event.error] || "Voice input stopped working. Try again, or type instead.";
  };
  rec.onend = () => {
    if (recogniser !== rec) return;   // cancelled by Start again or Finish
    stopListening();
    if (heard && !problem) send(heard);
    else setStatus(problem || "I didn't hear anything. Press Speak and try again.", Boolean(problem));
  };
  try { rec.start(); } catch { stopListening(); setStatus("Voice input could not start. Please type instead.", true); return; }
  $("mic-text").textContent = "Done";
  $("mic").setAttribute("aria-pressed", "true");
  setScene("listening");
  setStatus("Listening. Your message is sent when you stop talking.");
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
    if (data.reply) addMessage("margaret", data.reply);
    ended = data.mode !== "roleplay";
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
  $("cards").replaceChildren(...Object.entries(feedback).map(([name, item]) => {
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
  }));
  $("feedback-intro").textContent = mode === "student_handoff"
    ? "Please speak to your trainer first. This feedback can wait, and you can go through it together."
    : "This is about how you spoke with Margaret, not whether she had a shower. The quotes are your own words.";
  $("chat").hidden = true;
  $("feedback").hidden = false;
  document.querySelector("main").scrollTop = 0;
  $("feedback-title").focus();
}

async function finish() {
  if (busy || !session) return;
  const mine = round;
  const ended = !$("notice").hidden;
  stopListening();
  stopSpeaking();
  busy = true;
  refresh(ended);
  setStatus("Writing your feedback…");
  try {
    const data = await api(`/sessions/${session}/finish`);
    if (mine !== round) return;
    session = null;
    showFeedback(data);
  } catch (error) {
    if (mine !== round) return;
    setStatus(error.message, true);
  }
  busy = false;
  refresh(ended);
}

async function start() {
  const mine = ++round;
  stopListening();
  stopSpeaking();
  if (session) api(`/sessions/${session}`, "DELETE").catch(() => {});
  session = null;
  busy = false;
  setScene("waiting");
  $("log").replaceChildren();
  $("text").value = "";
  $("notice").hidden = $("feedback").hidden = true;
  $("chat").hidden = false;
  refresh();
  setStatus("Starting…");
  try {
    const data = await api("/sessions");
    if (mine !== round) return;
    session = data.id;
    showMood(data);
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
$("again").addEventListener("click", start);
$("voice").addEventListener("change", () => { if (!$("voice").checked) stopSpeaking(); describeVoice(); });
if (canSpeak) speechSynthesis.addEventListener("voiceschanged", describeVoice);   // browsers load voices late
describeVoice();
window.addEventListener("pagehide", () => {
  stopSpeaking();
  if (session) fetch(`/api/sessions/${session}`, { method: "DELETE", keepalive: true });
});
start();
