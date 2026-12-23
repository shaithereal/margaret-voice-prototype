"""Margaret's spoken voice, made on this computer. Nothing is sent online or saved.

Kokoro reads the words; two layers on top make it sound like an 82-year-old:
perform() adds human hesitations, and age() gives the sound an older throat.
"""
import io
import random
import re
import threading
import wave
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).parent.parent / "voice_model"
MODEL, STYLES = FOLDER / "kokoro-v1.0.onnx", FOLDER / "voices-v1.0.bin"

# A mix, so she is nobody's real voice: British women, a deeper British man for age, a whispery one for breath.
BLEND = {"bf_emma": 0.45, "bf_alice": 0.20, "bm_george": 0.20, "af_nicole": 0.15}
TRAINER_VOICE = "bf_emma"  # clean and steady, so stepping out of character can be heard

# mood: (speed, shakiness, pause after a sentence in seconds, chance of a hesitation)
DELIVERY = {
    "guarded": (0.97, 1.35, 0.35, 0.35),
    "unsure": (0.90, 1.00, 0.50, 0.60),
    "warming": (1.00, 0.75, 0.30, 0.35),
}

_kokoro = None
_style = None
_lock = threading.Lock()


class VoiceUnavailable(Exception):
    pass


def available() -> bool:
    return MODEL.exists() and STYLES.exists()


# --- How she says it ---------------------------------------------------------

# A clear yes, no or plea must stay clear: consent should never be blurred by a stammer.
_KEEP_CLEAR = re.compile(r"^(yes|no|all right|stop|don't|please|leave|go away|help)\b", re.I)
_ALREADY_HESITANT = re.compile(r"^(well|oh|erm|ah|hmm|now)\b|\.\.\.|…", re.I)
_STARTER = re.compile(r"^(I|I'm|I'd|I've|It|It's|The|But|And|You|My|We|He|She|That|That's|There|There's|Just)\b")
_SEARCH = re.compile(r"\b(the|a|my|that|some) (?=[a-z]{5,}\b)")
_OPENERS = {"guarded": ["Oh,"], "unsure": ["Well,", "Erm,", "Oh,", "Now,"], "warming": ["Oh,", "Well,", "Ah,"]}


def perform(sentence: str, mood: str, rng: random.Random) -> str:
    """Add at most one hesitation. Only the sound changes; the written reply stays easy to read."""
    if (len(sentence.split()) < 4 or _KEEP_CLEAR.search(sentence) or _ALREADY_HESITANT.search(sentence)
            or rng.random() > DELIVERY[mood][3]):
        return sentence
    starter = _STARTER.match(sentence)
    search = _SEARCH.search(sentence, 8)
    choices = []
    if starter:
        word = starter[0]
        rest = sentence if word.startswith("I") and not word.startswith("It") else sentence[0].lower() + sentence[1:]
        choices += [f"{word}, {rest}", f"{rng.choice(_OPENERS[mood])} {rest}"]      # "I, I don't..." / "Well, I don't..."
    if search and mood != "guarded":
        choices.append(f"{sentence[:search.start()]}{search[1]}... {search[1]} {sentence[search.end():]}")  # "the... the library"
    return rng.choice(choices) if choices else sentence


# --- An older throat ---------------------------------------------------------

def _drift(size: int, rate: int, hz: float, noise: np.random.Generator) -> np.ndarray:
    """A smooth random curve that changes about `hz` times a second."""
    knots = noise.standard_normal(int(size / rate * hz) + 3).clip(-2, 2)
    return np.interp(np.linspace(0, len(knots) - 1, size), np.arange(len(knots)), knots)


def _band(sound: np.ndarray, rate: int, gain) -> np.ndarray:
    """Shape the sound's frequencies with a gain function."""
    return np.fft.irfft(np.fft.rfft(sound) * gain(np.fft.rfftfreq(len(sound), 1 / rate)), len(sound))


def age(sound: np.ndarray, rate: int, shake: float, noise: np.random.Generator) -> np.ndarray:
    loudness = np.sqrt(np.mean(sound ** 2)) + 1e-9
    size = len(sound)
    # Older vocal cords: a slightly lower voice, a slow uneven tremor, and pitch that never sits quite still.
    tremor = np.sin(2 * np.pi * np.cumsum(4.8 + 0.5 * _drift(size, rate, 1, noise)) / rate)
    tremor *= 0.65 + 0.35 * _drift(size, rate, 0.8, noise)
    bend = shake * (0.024 * tremor + 0.020 * _drift(size, rate, 0.9, noise) + 0.006 * _drift(size, rate, 25, noise))
    where = np.cumsum(0.955 * (1 + bend))
    where = where[where < size - 1]
    if where[-1] < size - 2:  # carry on to the end of the word
        where = np.append(where, np.arange(where[-1] + 0.955, size - 1, 0.955))
    out = np.interp(where, np.arange(size), sound)

    # Uneven strength and a little escaping breath that follows the voice.
    size = len(out)
    out *= 1 + shake * (0.05 * np.sin(2 * np.pi * 4.8 * np.arange(size) / rate) + 0.06 * _drift(size, rate, 30, noise))
    window = int(0.02 * rate)
    envelope = np.sqrt(np.convolve(out ** 2, np.ones(window) / window, "same"))
    breath = _band(noise.standard_normal(size), rate, lambda f: ((f > 1200) & (f < 6500)) * 1.0)
    out += 0.07 * envelope * breath
    out = _band(out, rate, lambda f: 1 / np.sqrt(1 + (f / 7500) ** 2))  # less sparkle than a young voice
    out *= loudness / (np.sqrt(np.mean(out ** 2)) + 1e-9)
    return out * min(1, 0.95 / (np.abs(out).max() + 1e-9))


def _inhale(rate: int, noise: np.random.Generator) -> np.ndarray:
    size = int(0.28 * rate)
    air = _band(noise.standard_normal(size), rate, lambda f: np.exp(-((f - 1700) / 1300) ** 2))
    return 0.006 * air / (np.sqrt(np.mean(air ** 2)) + 1e-9) * np.sin(np.linspace(0, np.pi, size)) ** 2


# --- Put it together ---------------------------------------------------------

def _load():
    global _kokoro, _style
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        kokoro = Kokoro(str(MODEL), str(STYLES))
        _style = sum(share * kokoro.get_voice_style(name) for name, share in BLEND.items())
        _kokoro = kokoro


def speak(text: str, mood: str = "unsure") -> bytes:
    """Return a WAV of one sentence. mood is one of Margaret's moods, or "trainer" when out of character."""
    if not available():
        raise VoiceUnavailable("voice files are missing")
    seed = random.randrange(2 ** 32)
    rng, noise = random.Random(seed), np.random.default_rng(seed)
    with _lock:
        try:
            _load()
            if mood == "trainer":
                sound, rate = _kokoro.create(text, voice=TRAINER_VOICE, speed=0.95, lang="en-gb")
            else:
                speed, shake, pause, _ = DELIVERY[mood]
                sound, rate = _kokoro.create(
                    perform(text, mood, rng), voice=_style, speed=speed * rng.uniform(0.95, 1.05), lang="en-gb")
                breath = [_inhale(rate, noise)] if len(text.split()) > 7 else []
                sound = np.concatenate([*breath, age(sound, rate, shake, noise),
                                        np.zeros(int(pause * rng.uniform(0.7, 1.3) * rate))])
        except Exception as error:  # any voice failure falls back to the browser's voice
            raise VoiceUnavailable(type(error).__name__) from error
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()
