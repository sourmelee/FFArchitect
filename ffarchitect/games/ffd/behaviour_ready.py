"""Ready-made behaviours: a few questions, and the steps for them at the start of a part.

Each one is made of the same steps that the window offers, so it can be changed line by line afterwards. A rule that
happens only once keeps that in an own number of the monster, which starts at 0 in every battle and which two monsters of a
kind do not share.
"""
from __future__ import annotations

from . import behaviour as B
from . import behaviour_words as W

F = W.Field
OWN_NUMBERS = range(1, 16)
_WHO = F("target", "Who it is for", "choice", W._choices(W.TARGETS, W.COMMON_TARGETS))
_HP = F("hp", "When its HP are at most, in %", "number", low=1, high=99)
_ODDS = F("odds", "What it does then, and how often", "odds")
_STEPS = {kind.key: kind for kind in W.STEPS}
_TESTS = {kind.key: kind for kind in W.TESTS}


def step(key, **values) -> list:
    kind = _STEPS[key]
    return [B.Step(raw) for raw in kind.make({**kind.start, **values})]


def test(key, **values) -> bytes:
    kind = _TESTS[key]
    return kind.make({**kind.start, **values})[0]


def free_number(parts) -> int:
    """An own number that the behaviour does not use yet."""
    used = set()
    for block in parts.values():
        for item, _test in B.every(block):
            if isinstance(item, B.Step):
                args = W.instruction(item.raw).args
                used |= {args.get(key) for bank, key in (("dst_bank", "dst_key"), ("src_bank", "src_key"), ("a_bank", "a_key"),
                                                         ("b_bank", "b_key")) if args.get(bank) == W.OWN}
    for number in OWN_NUMBERS:
        if number not in used:
            return number
    raise ValueError("All own numbers of the monster are in use")


def at_top(parts, part, items) -> dict:
    return {**parts, part: (*items, *parts.get(part, ()))}


def _say(values, place="bottom"):
    return step("say", text=values["text"], place=place) if values.get("text") is not None else []


def _odds(parts, values):
    return {**parts, B.TURN: (*step("target", target=values["target"]), *step("odds", odds=values["odds"]), B.Step(B.OVER))}


def _last_chance(parts, values):
    own = free_number(parts)
    strong = values["percent"] != 100
    then = [*step("number", place=(W.OWN, own)), *_say(values), *step("target", target=values["target"]),
            *(step("strength", percent=values["percent"]) if strong else ()), *step("use", action=values["action"]),
            *(step("usual strength") if strong else ()), B.Step(B.OVER)]
    return at_top(parts, B.TURN, [B.When((test("hp", number=values["hp"]), test("compare", left=(W.OWN, own))), tuple(then))])


def _second_phase(parts, values):
    own = free_number(parts)
    first = B.When((test("compare", left=(W.OWN, own)),), (*step("number", place=(W.OWN, own)), *_say(values)))
    then = (*((first,) if values.get("text") is not None else ()), *step("target", target=values["target"]),
            *step("odds", odds=values["odds"]), B.Step(B.OVER))
    return at_top(parts, B.TURN, [B.When((test("hp", number=values["hp"]),), then)])


def _every_turns(parts, values):
    own = free_number(parts)
    return at_top(parts, B.TURN, [
        *step("number", place=(W.OWN, own), value=(W.FIGHTER, 0)), *step("number", place=(W.OWN, own), operation=5, value=(W.FIXED, values["turns"])),
        B.When((test("compare", left=(W.OWN, own)),), (*step("target", target=values["target"]), *step("use", action=values["action"]), B.Step(B.OVER)))])


def _strikes_back(parts, values):
    return at_top(parts, B.HIT, [B.When((test("hit", bits=values["bits"]), test("chance", percent=values["percent"])), (
        *step("target", target=0xfa), *step("use", action=values["action"]), B.Step(B.OVER)))])


def _speaks(part):
    return lambda parts, values: at_top(parts, part, _say(values))


def _runs(parts, values):
    return at_top(parts, B.TURN, [B.When((test("turn", compare=5, number=values["turns"]), test("chance", percent=values["percent"])), (
        *_say(values, "top"), *step("leave"), B.Step(B.OVER)))])


_TEXT = F("text", "What it says (can stay empty)", "text")
_ACTION = F("action", "What it uses", "action")
READY = (
    W.Kind("odds", "", "Attacks, and sometimes a spell", (_WHO, _ODDS), {"target": 2, "odds": ((80, *W.ATTACK), (20, *W.SPELL))}, _odds, None,
           "The whole of its turn becomes: choose someone, and use one of several things by chance."),
    W.Kind("last chance", "", "A strong attack when its HP are low, once", (_HP, _TEXT, _WHO, _ACTION, F("percent", "Strength in %", "number", low=1, high=999)),
           {"hp": 30, "text": None, "target": 1, "action": W.SPELL, "percent": 150}, _last_chance, None,
           "On its first turn with so few HP. Afterwards it goes on with its other steps."),
    W.Kind("second phase", "", "Another way to fight when its HP are low", (_HP, _TEXT, _WHO, _ODDS),
           {"hp": 50, "text": None, "target": 2, "odds": ((50, *W.ATTACK), (50, *W.SPELL))}, _second_phase, None,
           "From then on it does only this on its turns. It says the text once."),
    W.Kind("every turns", "", "A special attack every few turns", (F("turns", "Every how many turns", "number", low=2, high=99), _WHO, _ACTION),
           {"turns": 3, "target": 1, "action": W.SPELL}, _every_turns, None, "On the other turns it goes on with its other steps."),
    W.Kind("strikes back", "", "Strikes back", (F("bits", "When it was hit by", "choice", W._choices(W.HITS)),
           F("percent", "Chance in %", "number", low=1, high=100), _ACTION), {"bits": 1, "percent": 30, "action": W.ATTACK}, _strikes_back, None,
           "Against the one who hit it, right after the hit."),
    W.Kind("speaks", "", "Says something when the battle starts", (F("text", "What it says", "text"),), {"text": None}, _speaks(B.START), None,
           "Before the first turn. Every monster with this behaviour says it."),
    W.Kind("last words", "", "Last words", (F("text", "What it says", "text"),), {"text": None}, _speaks(B.FALLS), None,
           "When it has no HP left, before it disappears."),
    W.Kind("runs", "", "Runs away", (F("turns", "From which of its turns on", "number", low=1, high=99), F("percent", "Chance in % on each turn", "number", low=1, high=100),
           F("text", "What is shown (can stay empty)", "text")), {"turns": 3, "percent": 30, "text": 43}, _runs, None,
           "It leaves the battle and gives nothing."),
)
