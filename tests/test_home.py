"""The front page shows sample replies and explains her rules. These must match what the demo really does."""
import re
from pathlib import Path

import pytest

from backend import rules

FRONTEND = Path(__file__).parent.parent / "frontend"
PAGE = (FRONTEND / "index.html").read_text(encoding="utf-8")
CHOICES = re.findall(
    r'data-clip="(\w+)" data-label="(\w+)" data-trust="(\d+)" data-agitation="(\d+)"\s+data-cue="([^"]+)" data-line="[^"]+">([^<]+)<', PAGE)


def test_the_page_has_three_choices():
    assert len(CHOICES) == 3


@pytest.mark.parametrize("clip, label, trust, agitation, cue, words", CHOICES)
def test_sample_replies_match_the_rules(clip, label, trust, agitation, cue, words):
    state = rules.next_state(rules.State(), words, {label} | rules.keyword_labels(words))
    assert (state.trust, state.agitation) == (int(trust), int(agitation))
    assert cue in rules.BODY_LANGUAGE[rules.mood(state)]
    assert (FRONTEND / "voice" / f"{clip}.wav").exists()


def test_sample_feedback_matches_the_scoring():
    words = "That's fine. We don't have to do it now."
    result = rules.score([(words, {"respects_refusal"})])["consent"]
    assert f'Consent <span>{result["score"]} out of 5' in PAGE
    for text in (result["comment"], result["did_well"], result["next_try"]):
        assert text in PAGE


def test_slider_limits_match_the_rules():
    """home.js repeats three rules, so run its conditions against the real ones at every slider position."""
    script = (FRONTEND / "home.js").read_text(encoding="utf-8")

    def condition(pattern):
        found = re.search(pattern, script)[1]
        return compile(found.replace("||", "or").replace("&&", "and"), "home.js", "eval")

    guarded = condition(r'if \((.+)\) return "guarded"')
    warming = condition(r'if \((.+)\) return "warming"')
    may_agree = condition(r': (trust .+) \? "Ask her gently')
    for trust in range(11):
        for agitation in range(11):
            here = {"trust": trust, "agitation": agitation}
            state = rules.State(**here)
            shown = "guarded" if eval(guarded, {}, here) else "warming" if eval(warming, {}, here) else "unsure"
            assert shown == rules.mood(state)
            asked = rules.next_state(state, "Would you like a shower now?", {"asks_permission"})
            assert eval(may_agree, {}, here) == asked.agreed
