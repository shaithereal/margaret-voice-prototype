"""The ageing and hesitation layers, tested without the voice files."""
import random

import numpy as np
import pytest

from backend import voice

RATE = 24000


def pitches(sound):
    """Pitch every 20 ms, from the time between upward zero crossings."""
    up = np.flatnonzero((sound[:-1] < 0) & (sound[1:] >= 0)) / RATE
    return np.array([(np.sum((up >= t) & (up < t + 0.06)) - 1) / np.ptp(up[(up >= t) & (up < t + 0.06)])
                     for t in np.arange(0.1, len(sound) / RATE - 0.2, 0.02)])


def test_ageing_lowers_and_shakes_the_voice_but_keeps_its_loudness(monkeypatch):
    tone = 0.2 * np.sin(2 * np.pi * 200 * np.arange(3 * RATE) / RATE)
    quiet_air = lambda sound, rate, gain: np.zeros_like(sound) if gain(np.array([200.0]))[0] == 0 else sound
    monkeypatch.setattr(voice, "_band", quiet_air)  # measure pitch without the added breath
    aged = voice.age(tone, RATE, 1.0, np.random.default_rng(1))
    found = pitches(aged)
    assert 180 < np.median(found) < 200
    assert 0.01 < np.std(found) / np.median(found) < 0.05  # shaky, not wild
    assert np.sqrt(np.mean(aged ** 2)) == pytest.approx(np.sqrt(np.mean(tone ** 2)), rel=0.05)
    assert np.abs(aged).max() <= 0.95 and np.isfinite(aged).all()


def test_hesitations_are_sometimes_added_and_keep_every_word():
    line = "I left my glasses in the library again."
    said = {voice.perform(line, "unsure", random.Random(seed)) for seed in range(60)}
    assert line in said and len(said) > 3
    assert "I, I left my glasses in the library again." in said
    assert "I left my glasses in the... the library again." in said
    assert all(set(line.lower().split()) <= set(s.lower().split()) for s in said if "..." not in s)


@pytest.mark.parametrize("line", ["Yes, I would like a shower.", "No, I don't want one today.", "Please leave me alone now.", "Oh, it was lovely back then.", "Thank you, dear."])
def test_clear_answers_are_never_blurred(line):
    assert {voice.perform(line, mood, random.Random(seed)) for mood in voice.DELIVERY for seed in range(30)} == {line}
