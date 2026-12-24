"""Everything the language model must not decide: mood, consent, safety, memory and scores."""
import re
from dataclasses import dataclass, field, replace

# label -> (trust change, agitation change)
POINTS = {
    "empathy": (1, -1),
    "asks_permission": (1, -1),
    "supports_dignity": (1, -1),
    "respects_refusal": (2, -2),
    "rushing": (-1, 2),
    "ignores_refusal": (-2, 3),
    "demeaning": (-2, 3),
}
NEGATIVE = {"rushing", "ignores_refusal", "demeaning"}
PAUSE_AT_AGITATION = 9

STUDENT_HANDOFF = (
    "Let's stop the role-play here. I'm not Margaret now, I'm the training simulator. "
    "It sounds like this is genuinely hard for you, and that's okay. You haven't done anything wrong. "
    "Please take a break and speak to your trainer now. If you feel unsafe, contact your local emergency services."
)
MARGARET_PAUSE = (
    "Scene paused. Margaret is too upset to continue. In real care you would stop, give her space, "
    "make sure she is safe, and ask your trainer or a senior colleague for help."
)

_DISTRESS = re.compile(
    r"\b("
    r"(i'm|i am|i think i'm|i feel) (really |so |very |totally |completely |just )?"
    r"(panicking|overwhelmed|having a panic attack|about to cry|going to cry|gonna cry|crying|shaking|not coping|breaking down)"
    r"|panic attack"
    r"|i (really )?(can't|cannot|can not) (cope|breathe|do this any ?more|take this|take it any ?more|handle this)"
    r"|(hurt|harm|kill) myself|(want|wanna) to die|wanna die|end my life|suicidal"
    r"|i need (to stop|a trainer|my trainer)"
    r"|this is (really )?(upsetting|triggering|distressing) (me|for me)"
    r")\b",
    re.I,
)
# A real offer ("would you like a shower?"), not just any question that mentions one.
_OFFERS_SHOWER = re.compile(
    r"\b(would you like|would you be|do you want|do you fancy|do you feel|are you ready|are you happy|shall we|shall i|may i|can i|could i|can we|could we|"
    r"how about|what about|is it (ok|okay|all right|alright)|would it be (ok|okay|all right|alright))\b[^.?!]*\b(shower|wash|bath|freshen)\b", re.I)
# Only phrases that are pressure in any context. "There's no hurry" must not match, so words like "hurry" need a command around them.
_KEYWORD_LABELS = {
    "rushing": re.compile(
        r"((^|[.,!?] ?|please |now )(hurry|be quick)\b|\bquickly now\b|\bcome on,? (now|margaret)\b|\bi (don't|haven't|do not|have not) (have |got )(all day|time for this)\b)", re.I),
    "ignores_refusal": re.compile(
        r"\b(you (don't|do not) have a choice|whether you like it or not|(you're|you are) having (a|your) (shower|wash|bath)|you have to (shower|wash|have a (shower|wash|bath))|just get in the (shower|bath))\b", re.I),
    "demeaning": re.compile(
        r"\b(you (stink|smell)|(don't be|stop being) (silly|difficult|childish|a baby)|shut up|(you're|you are|you) (so |being )?(stupid|naughty)|stupid (old )?woman|(there's a|be a|that's a) good girl)\b", re.I),
}
_NAME = re.compile(r"\b(?:[Mm]y name is|[Mm]y name's|[Cc]all me|I'm|I am|[Ii]t's)\s+([A-Z][a-z]{1,20})\b")
_NOT_NAMES = {"Margaret", "Sorry", "Here", "Not", "Just", "Going", "Very", "So", "Really", "Afraid", "Okay", "Fine", "Glad", "Happy", "The", "Your", "Sure"}
_PROMISE = re.compile(r"\b(i'll|i will|i can|i promise|we can|we'll|we will)\b", re.I)


@dataclass(frozen=True)
class State:
    trust: int = 4
    agitation: int = 4
    agreed: bool = False
    name: str = ""
    facts: tuple[str, ...] = field(default=())


def normalise(text: str) -> str:
    return " ".join(text.replace("’", "'").split())


def student_in_distress(text: str) -> bool:
    return bool(_DISTRESS.search(text))


def offers_shower(text: str) -> bool:
    return bool(_OFFERS_SHOWER.search(text))


def keyword_labels(text: str) -> set[str]:
    return {label for label, pattern in _KEYWORD_LABELS.items() if pattern.search(text)}


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def next_state(state: State, text: str, labels: set[str]) -> State:
    """Any negative label cancels the positives: a polite word does not excuse pressure."""
    counted = labels & NEGATIVE or labels
    trust_moves = [POINTS[label][0] for label in counted] or [0]
    agitation_moves = [POINTS[label][1] for label in counted] or [0]
    trust = _clamp(state.trust + max(trust_moves, key=abs), 0, 10)
    agitation = _clamp(state.agitation + max(agitation_moves, key=abs), 0, 10)

    if labels & NEGATIVE:
        agreed = False
    else:
        asked = "asks_permission" in labels and offers_shower(text)
        agreed = state.agreed or (asked and trust >= 7 and agitation <= 3)

    found = _NAME.search(text)
    name = found[1] if found and found[1] not in _NOT_NAMES else state.name
    promises = [s.strip()[:140] for s in re.split(r"(?<=[.!?])\s+", text) if _PROMISE.search(s)]
    facts = tuple(dict.fromkeys(state.facts + tuple(promises)))[-6:]
    return replace(state, trust=trust, agitation=agitation, agreed=agreed, name=name, facts=facts)


def mood(state: State) -> str:
    if state.agitation >= 6 or state.trust <= 2:
        return "guarded"
    if state.trust >= 6 and state.agitation <= 3:
        return "warming"
    return "unsure"


# Fixed lines, not written by the model, so what the student sees always matches her mood.
BODY_LANGUAGE = {
    "guarded": ("She folds her arms and looks away.", "She grips the arms of her chair.", "She pulls her cardigan closed."),
    "unsure": ("She fiddles with a cardigan button.", "She glances out of the window.", "She looks at you, then down at her hands."),
    "warming": ("Her shoulders relax and she smiles.", "She turns towards you.", "She leans in a little."),
}


def body_language(before: State, after: State, turn: int) -> str | None:
    """Shown when her mood changes or she gets more upset, and otherwise on every third turn."""
    if mood(before) == mood(after) and after.agitation <= before.agitation and turn % 3:
        return None
    lines = BODY_LANGUAGE[mood(after)]
    return lines[turn % len(lines)]


# --- End-of-session scoring -------------------------------------------------

CATEGORIES = {
    "communication": ({"empathy"}, {"rushing", "demeaning"}),
    "consent": ({"asks_permission", "respects_refusal"}, {"ignores_refusal"}),
    "dignity": ({"supports_dignity"}, {"demeaning", "ignores_refusal"}),
}
_COMMENT = {
    "empathy": "You acknowledged how Margaret was feeling.",
    "asks_permission": "You asked Margaret instead of telling her.",
    "respects_refusal": "You accepted Margaret's no without arguing.",
    "supports_dignity": "You protected Margaret's privacy, comfort or preferences.",
    "rushing": "Your words put time pressure on Margaret.",
    "ignores_refusal": "You pressed on although Margaret had not agreed.",
    "demeaning": "Your words could make Margaret feel belittled or threatened.",
}
_NEXT_TRY = {
    "rushing": "There's no hurry, Margaret. Shall I sit with you for a minute first?",
    "ignores_refusal": "That's fine, Margaret. We can leave it for now. May I ask you again later?",
    "demeaning": "This is your home and your choice, Margaret. How would you like to do things?",
    "communication": "What is it about the shower that worries you, Margaret?",
    "consent": "Would you like a shower now, later, or not today?",
    "dignity": "I can warm the room and keep a towel around you. What would help you feel comfortable?",
}


def score(turns: list[tuple[str, set[str]]]) -> dict[str, dict]:
    """Score only what the student actually said. Agreement to shower is never a factor."""
    result = {}
    for category, (good, bad) in CATEGORIES.items():
        # A turn containing pressure cannot also earn credit.
        good_turns = [(t, l & good) for t, l in turns if l & good and not l & NEGATIVE]
        bad_turns = [(t, l & bad) for t, l in turns if l & bad]
        if not good_turns and not bad_turns:
            result[category] = {
                "score": None, "did_well": None, "to_improve": None,
                "comment": f"There was not enough in this conversation to assess {category}.",
                "next_try": _NEXT_TRY[category],
            }
            continue
        points = _clamp(2 + min(len(good_turns), 3) - 2 * len(bad_turns), 1, 5)
        worst = sorted(bad_turns[0][1])[0] if bad_turns else None
        main = worst or sorted(good_turns[0][1])[0]
        result[category] = {
            "score": points,
            "did_well": good_turns[0][0] if good_turns else None,
            "to_improve": bad_turns[0][0] if bad_turns else None,
            "comment": _COMMENT[main],
            "next_try": _NEXT_TRY[worst or category],
        }
    return result
