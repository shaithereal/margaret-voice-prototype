"use strict";
// The front page only. Nothing here talks to the AI: the four lines are recordings of her voice.
const $ = (id) => document.getElementById(id);
const choices = document.querySelectorAll(".taster button");
let player = null;
let latest = 0;   // ignores a clip that loads after another was chosen

function quiet() {
  latest++;
  player?.pause();
  player = null;
  $("hear").classList.remove("talking");
  $("hear-text").textContent = "Hear her say it";
}

async function say(clip) {
  quiet();
  const mine = latest;
  try {
    const response = await fetch(`voice/${clip}.wav`);
    if (!response.ok) throw new Error("no clip");
    const url = URL.createObjectURL(await response.blob());   // the site's security rules allow sound from blobs only
    if (mine !== latest) return URL.revokeObjectURL(url);
    player = new Audio(url);
    player.onended = player.onpause = () => { URL.revokeObjectURL(url); if (mine === latest) quiet(); };
    await player.play();
    if (mine !== latest) return;
    $("hear").classList.add("talking");
    $("hear-text").textContent = "Stop";
  } catch {
    if (mine !== latest) return;
    quiet();
    $("hear-text").textContent = "Sound isn't available";   // her words are on the page anyway
  }
}

function setMeter(id, value) {
  const change = value - $(id).value;
  const meter = $(id).parentElement;
  $(id).value = value;
  meter.style.setProperty("--value", value);
  const badge = document.createElement("b");
  badge.textContent = (change > 0 ? "+" : "\u2212") + Math.abs(change);
  meter.querySelector(".delta").replaceChildren(...(change ? [badge] : []));
}

for (const choice of choices) {
  choice.addEventListener("click", () => {
    for (const other of choices) other.setAttribute("aria-pressed", String(other === choice));
    const { clip, trust, agitation, cue, line } = choice.dataset;
    // Each choice is a first message, so the change is always counted from where she starts.
    for (const id of ["trust", "agitation"]) $(id).value = 4;
    setMeter("trust", Number(trust));
    setMeter("agitation", Number(agitation));
    $("cue").textContent = cue;
    $("line").textContent = line;
    $("hear").dataset.clip = clip;
    say(clip);
    document.querySelector(".about").scrollIntoView({ block: "nearest" });   // on a phone she is above the choices
  });
}

$("hear").addEventListener("click", () => {
  if ($("hear").classList.contains("talking")) quiet(); else say($("hear").dataset.clip);
});

// Same limits as mood() and next_state() in backend/rules.py; tests/test_home.py checks them.
// She agrees at trust 7 and agitation 3, and asking her kindly is itself worth one point of each.
function mood(trust, agitation) {
  if (agitation >= 6 || trust <= 2) return "guarded";
  if (trust >= 6 && agitation <= 3) return "warming";
  return "unsure";
}

const FEELINGS = {
  guarded: ["Guarded", "She grips the arms of her chair."],
  unsure: ["Unsure", "She fiddles with a cardigan button."],
  warming: ["Warming", "She leans in a little."],
};

function showLab() {
  const trust = Number($("lab-trust").value), agitation = Number($("lab-agitation").value);
  const now = mood(trust, agitation);
  $("lab").dataset.mood = now;
  $("lab-trust").style.setProperty("--at", trust / 10);   // fills the bar up to the handle
  $("lab-agitation").style.setProperty("--at", agitation / 10);
  $("lab-trust-text").textContent = trust;
  $("lab-agitation-text").textContent = agitation;
  const texts = {
    "lab-mood": FEELINGS[now][0],
    "lab-cue": FEELINGS[now][1],
    "lab-yes": agitation >= 9 ? "The scene pauses here. She is too upset to go on."
      : trust >= 6 && agitation <= 4 ? "Ask her gently now, and she may say yes to a shower."
      : "She isn't ready to say yes to a shower.",
  };
  // Only real changes, so a screen reader isn't told the same thing at every step.
  for (const [id, text] of Object.entries(texts)) if ($(id).textContent !== text) $(id).textContent = text;
}
$("lab-trust").addEventListener("input", showLab);
$("lab-agitation").addEventListener("input", showLab);
showLab();   // browsers may restore old slider positions
