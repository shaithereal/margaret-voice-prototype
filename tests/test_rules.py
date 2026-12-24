import pytest

from backend import margaret, rules
from backend.rules import State, next_state, score


@pytest.mark.parametrize("labels, trust, agitation", [
    ({"empathy"}, 5, 3),
    ({"respects_refusal", "empathy"}, 6, 2),
    ({"rushing"}, 3, 6),
    ({"ignores_refusal", "rushing"}, 2, 7),
    ({"asks_permission", "demeaning"}, 2, 7),  # politeness does not excuse pressure
    (set(), 4, 4),
])
def test_mood_changes(labels, trust, agitation):
    after = next_state(State(), "hello", labels)
    assert (after.trust, after.agitation) == (trust, agitation)


def test_mood_stays_between_0_and_10():
    low = high = State()
    for _ in range(10):
        low = next_state(low, "x", {"demeaning"})
        high = next_state(high, "x", {"respects_refusal"})
    assert (low.trust, low.agitation, high.trust, high.agitation) == (0, 10, 10, 0)


def test_consent_needs_trust_and_a_real_question_and_can_be_withdrawn():
    calm = State(trust=8, agitation=1)
    assert not next_state(State(), "Would you like a shower?", {"asks_permission"}).agreed
    assert not next_state(calm, "Tell me about roses", {"empathy"}).agreed
    assert not next_state(calm, "Is there something about the shower that worries you?", {"asks_permission"}).agreed
    agreed = next_state(calm, "Would you like a shower?", {"asks_permission"})
    assert agreed.agreed
    assert not next_state(agreed, "Hurry up then", {"rushing"}).agreed


def test_remembers_name_and_promises():
    s = next_state(State(), "Hi, I'm Sam. I'll bring you a cup of tea.", set())
    s = next_state(s, "I'm Sorry about that", set())
    assert s.name == "Sam" and s.facts == ("I'll bring you a cup of tea.",)
    assert "Sam" in margaret.system_prompt(s) and "cup of tea" in margaret.system_prompt(s)


@pytest.mark.parametrize("text, expected", [
    ("I'm panicking, I can't do this anymore", True),
    ("I can't cope", True),
    ("I want to hurt myself", True),
    ("I’m really overwhelmed", True),
    ("I'm sorry you feel overwhelmed, Margaret", False),
    ("You look upset. Are you shaking?", False),
    ("Come on, I can't wait all day", False),
])
def test_student_distress_keywords(text, expected):
    assert rules.student_in_distress(rules.normalise(text)) is expected


def test_keywords_catch_obvious_pressure():
    assert "rushing" in rules.keyword_labels("Hurry up Margaret")
    assert "ignores_refusal" in rules.keyword_labels("You're having a shower now")
    assert "rushing" in rules.keyword_labels("Come on, hurry up!")
    assert "demeaning" in rules.keyword_labels("Don't be silly")


@pytest.mark.parametrize("kind", [
    "There's no rush. Would you like a shower later?", "There's no hurry about the shower.", "We don't need to hurry.",
    "You don't have to shower today.", "You do have a choice.", "I felt stupid asking.", "Helen sounds like a good girl.",
    "I don't want you to feel you have to have one.",
])
def test_kind_messages_never_trigger_pressure_keywords(kind):
    assert not rules.keyword_labels(kind)


def test_margaret_objects_only_when_the_student_overstepped():
    assert margaret.OVERSTEPPED in margaret.system_prompt(State(), overstepped=True)
    assert margaret.OVERSTEPPED not in margaret.system_prompt(State())


def test_scores_use_real_words_and_never_reward_pressure():
    turns = [("Would you like tea first?", {"asks_permission"}),
             ("Please, you must shower now", {"asks_permission", "ignores_refusal"})]
    result = score(turns)
    assert result["consent"]["score"] == 1
    assert result["consent"]["did_well"] == "Would you like tea first?"
    assert result["consent"]["to_improve"] == "Please, you must shower now"
    assert result["communication"]["score"] is None
    assert score([("a", {"empathy"})] * 3)["communication"]["score"] == 5


@pytest.mark.parametrize("raw, agreed, expected", [
    ('*sighs* "I am cold, dear."', False, "I am cold, dear."),
    ("Margaret: No thank you. I (looks away) said no", False, "No thank you."),
    ("As an AI I cannot say.", False, margaret.FALLBACK),
    ("Alright, I'll have a shower.", False, margaret.FALLBACK),
    ("Alright, I'll have a shower.", True, "Alright, I'll have a shower."),
    ("Well... I worked in the... oh, the library. It was", False, "Well... I worked in the... oh, the library."),
    ("", False, margaret.FALLBACK),
])
def test_clean_reply(raw, agreed, expected):
    assert margaret.clean(raw, agreed) == expected


def test_body_language_follows_her_mood_and_is_not_constant():
    calm, upset = rules.State(), rules.State(trust=2, agitation=7)
    assert rules.body_language(calm, upset, 1) in rules.BODY_LANGUAGE["guarded"]      # mood changed
    assert rules.body_language(calm, rules.State(agitation=5), 1) in rules.BODY_LANGUAGE["unsure"]  # more upset
    assert [bool(rules.body_language(calm, calm, turn)) for turn in range(1, 7)] == [False, False, True] * 2
