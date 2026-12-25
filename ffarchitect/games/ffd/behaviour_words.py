"""The steps and tests of a monster's behaviour in words, and as forms that make them.

A :class:`Kind` stands for one or a few instructions of the battle script: it reads them into named values, makes them from
values again, and says them in words. What has no kind of its own is shown with its name from :data:`OTHERS` and its plain
numbers (:data:`OTHER`, :data:`OTHER_TEST`). Numbers and names are those of FFOracle ``docs/formats/battle_scripts.md``.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from . import behaviour as B

HIGHEST = 0x7fffffff
FIXED, OWN, FIGHTER, SHARED, ITEM, RANDOM, OTHER_VALUE = range(7)            # where a value comes from
SPELL = (1, 25)                                                              # Fire: what a new choice starts with
ATTACK = (0, 1)                                                              # the battle ability "Attack"
ACTION_TABLES = {0: "commands", 1: "magic", 2: "items"}
TARGETS = {2: "one of the party, by chance", 1: "the whole party", 0xfa: "who hit it last", 0xfc: "itself",
           6: "one of the monsters, by chance", 5: "all monsters", 12: "one of the other monsters, by chance",
           11: "all other monsters", 7: "all fallen monsters", 3: "all fallen party members", 10: "anyone, by chance",
           8: "everyone", 0: "one of the party", 4: "one monster", 9: "the one chosen before", 0xfb: "those chosen before",
           0xfd: "the target of before", 0xfe: "those kept for later", 0xff: "itself (the other number for it)"}
COMMON_TARGETS = (2, 1, 0xfa, 0xfc, 6, 5, 12, 11, 7, 3, 10, 8)
FIGHTER_VALUES = {9: "HP in %", 5: "HP", 3: "highest HP", 10: "MP in %", 6: "MP", 4: "highest MP", 0: "turns taken",
                  7: "lost HP", 8: "lost MP", 2: "level", 17: "strength", 21: "speed", 18: "vitality", 20: "intelligence",
                  19: "mind", 11: "attack power", 12: "hit rate", 13: "defense", 14: "evasion", 15: "magic defense",
                  16: "magic evasion", 22: "physical damage taken in %", 23: "magic damage taken in %", 50: "row",
                  56: "number of the character or monster", 55: "place in the battle", 100: "HP about to change",
                  101: "MP about to change", 110: "item to steal", 111: "steal rate", 112: "gil"}
SETTABLE = (5, 6, 3, 4, 0, 2, 17, 21, 18, 20, 19, 11, 12, 13, 14, 15, 16, 22, 23, 50)
OTHER_VALUES = {0x65: "how many it aims at", 0: "the party's gil", 0x66: "average level of the party",
                0x67: "average level of the monsters", 1: "EXP of the battle", 2: "gil of the battle", 3: "AP of the battle"}
OPERATIONS = {0: "is set to", 1: "goes up by", 2: "goes down by", 3: "is multiplied by", 4: "is divided by",
              5: "becomes the rest when divided by", 6: "is at most", 7: "is at least", 8: "is set, without its sign, to"}
COMPARISONS = {0: "is", 1: "is not", 2: "is less than", 3: "is at most", 4: "is more than", 5: "is at least"}
MIRRORED = {0: 0, 1: 1, 2: 4, 3: 5, 4: 2, 5: 3}
STATUSES = ("Poison", "Venom", "Blind", "Silence", "Mini", "Toad", "Stone", "KO", "Petrifying", "Berserk", "Confuse", "Sleep",
            "Paralyze", "Float", "Curse")
HITS = {3: "a physical attack or magic", 1: "a physical attack", 2: "magic", 0x10: "an item", 0x1ff: "anything"}
RESULTS = {0x1008: "won", 0x1009: "lost", 0x100a: "escaped"}
LEFT = tuple(bytes.fromhex(raw) for raw in ("0701201200", "080200000005000000000000", "0701200000", "0701200a00", "f6"))
OTHERS = {  # the instructions without a form, by their code
    0x00: "That is all, and the monster stays", 0x07: "Set a mark", 0x08: "Change a value", 0x0a: "Aim", 0x0b: "Choose who follows",
    0x65: "Use nothing", 0x6f: "Strength of what follows", 0x0d: "Close the text at the top", 0x0e: "Wait for the text at the top",
    0x10: "Close the text at the bottom", 0x11: "Wait for the text at the bottom", 0x15: "Show a movement",
    0x16: "Color a fighter", 0x17: "Usual colors again", 0x18: "Fade the screen", 0x19: "End the fading",
    0x1a: "Wait for the fading", 0x1b: "Show an effect", 0x1c: "Wait for the effects", 0x1d: "Set a waiting effect",
    0x1e: "Choose who the effect comes from or goes to", 0x32: "Shake the screen", 0x33: "Stop shaking",
    0x34: "Change the background", 0x36: "Effect in the background", 0x37: "Give or take a status", 0x38: "Change the look of a party member",
    0x3c: "Play the start of an action", 0x3d: "Someone joins the party", 0x47: "Keep the targets for later",
    0x48: "Take the kept targets", 0x50: "Move", 0x51: "Nothing", 0x52: "Wait for the movement", 0x53: "Put at a place",
    0x66: "Another effect for the attack", 0x67: "The usual effect for the attack", 0x68: "Give a command and end",
    0x69: "Take back its command", 0x6e: "Hit at once", 0x71: "Element and extras of what follows", 0x72: "No extras any more",
    0xd2: "Fade the colors of a fighter", 0xdc: "Show a fighter", 0xdd: "Hide a fighter", 0xe6: "Drawing order",
    0xf2: "Go to phase 5 of the battle", 0xf3: "Auto-battle off", 0xf5: "Show the damage", 0xf6: "Apply the damage",
    0xf1: "End the battle at once", 0xf7: "Prepare the damage", 0xfa: "Hold a fighter still", 0xfb: "Hold still, and wake the fallen",
    0xfc: "Let go of a fighter", 0xfd: "Open the menu", 0xfe: "The turn is over, and its turns count from 0 again"}


@dataclass(frozen=True)
class Field:
    """One value of a form. ``type``: choice, number, record, action, value, place, text, odds, bits, sound, yes."""
    key: str
    label: str
    type: str
    choices: tuple = ()                 # ((value, text), ...)
    low: int = 0
    high: int = 0
    table: str = ""


@dataclass(frozen=True)
class Kind:
    key: str
    group: str
    title: str
    fields: tuple
    start: dict                         # values of a new one
    make: object                        # values -> [instruction, ...]
    read: object                        # [Instruction, ...] -> values or None
    words: object                       # (values, names) -> text
    length: int = 1                     # instructions it stands for, at most


def _choices(words, order=None):
    return tuple((value, words[value]) for value in (order or words))


# ---- values ---------------------------------------------------------------------------------
def random_value(low, high) -> tuple:
    return RANDOM, (low & 0xffff) << 16 | high & 0xffff


def value_words(value, names) -> str:
    """A (source, number) in words."""
    source, key = value
    if source == FIXED:
        return str(key)
    if source == RANDOM:
        return f"a random number from {key >> 16 & 0xffff} to {key & 0xffff}"
    if source == OWN:
        return f"own number {key}"
    if source == SHARED:
        return f"battle number {key}"
    if source == FIGHTER:
        return FIGHTER_VALUES.get(key, f"value {key} of the fighter")
    if source == ITEM:
        who = "the item in use" if key >> 16 == 0x1000 else names.of("items", key >> 16)
        return f"how many of {who} there are" if key & 0xffff == 0 else f"value {key & 0xffff} of {who}"
    return OTHER_VALUES.get(key, f"value {key} of the battle") if source == OTHER_VALUE else f"value {source}:{key}"


def action_words(action, names) -> str:
    kind, ident = action
    if (kind, ident) == ATTACK:
        return "Attack"
    return names.of(ACTION_TABLES[kind], ident) if kind in ACTION_TABLES else "nothing"


def _calc(place, operation, value) -> bytes:
    return struct.pack(">BBiBBi", 8, place[0], place[1], operation, value[0], _signed(value[1]))


def _signed(number):
    return number - (1 << 32) if number > HIGHEST else number


def _compare(a, operation, b) -> bytes:
    return struct.pack(">BBBiBBi", 9, 1, a[0], _signed(a[1]), operation, b[0], _signed(b[1]))


def _percent(number) -> str:
    return f"{number} %"


# ---- steps ------------------------------------------------------------------------------------
def _only(code, read):
    """A reader of one instruction with this code."""
    def reader(found):
        return read(found[0].args) if len(found) == 1 and found[0].op == code else None
    return reader


def _say(values):
    number = struct.pack(">h", values["text"])
    if values["place"] == "top":
        return [b"\x0c" + number + b"\0", b"\x0e", b"\x0d"]
    return [b"\x0f" + number, b"\x11", *([b"\x10"] if values["close"] else [])]


def _read_say(found):
    codes = [ins.op for ins in found]
    if codes == [0x0c, 0x0e, 0x0d] and not found[0].args["hold"]:
        return {"text": found[0].args["msg"], "place": "top", "close": True}
    if codes in ([0x0f, 0x11], [0x0f, 0x11, 0x10]):
        return {"text": found[0].args["msg"], "place": "bottom", "close": len(codes) == 3}
    return None


def _read_text(found):
    if len(found) != 1 or found[0].op not in (0x0c, 0x0f):
        return None
    return {"text": found[0].args["msg"], "place": {0x0f: "bottom", 0x0c: "top"}[found[0].op], "hold": bool(found[0].args.get("hold"))}


def _read_end(found):
    if len(found) == 2 and found[0].op == 7 and found[1].op == 0xf0:
        flag = found[0].args
        if flag["bank"] == 5 and flag["key"] in RESULTS and flag["mode"] == 0:
            return {"result": flag["key"]}
    return {"result": 0} if len(found) == 1 and found[0].op == 0xf0 else None


def _odds_words(values, names):
    total = sum(weight for weight, _kind, _ident in values["odds"]) or 1
    return "Use one of: " + ", ".join(f"{action_words(action, names)} {_percent(round(100 * weight / total))}"
                                      for weight, *action in values["odds"])


def _number_words(values, names):
    place = value_words(values["place"], names)
    return f"{place[:1].upper()}{place[1:]} {OPERATIONS.get(values['operation'], 'stays')} {value_words(values['value'], names)}"


def _about_words(values, names):
    kind, ident = values["who"], values["number"]
    if kind == 0:
        return "What follows is about this monster itself"
    who = {1: lambda: names.of("characters", ident), 2: lambda: names.of("monsters", ident),
           3: lambda: f"number {ident + 1} of those it aims at"}.get(kind, lambda: f"fighter {kind}:{ident}")()
    return f"What follows is about {who}"


def _look_words(values, names):
    return f"Take the look of {names.look(values['model'], values['variant'])}"


MARKS = {0: "on", 1: "off", 2: "the other way round"}
ACTIONS, TEXTS, NUMBERS, SHOW, FLOW = "What it does", "What it says", "Switches and numbers", "Picture and sound", "The battle"
STEPS = (
    Kind("use", ACTIONS, "Use an attack, a spell or an item", (Field("action", "What", "action"),), {"action": ATTACK},
         lambda v: [struct.pack(">BBh", 0x64, *v["action"])], _only(0x64, lambda a: {"action": (a["type"], a["id"])}),
         lambda v, names: f"Use {action_words(v['action'], names)}"),
    Kind("odds", ACTIONS, "Use one of several, by chance", (Field("odds", "Which, and how often", "odds"),),
         {"odds": ((80, *ATTACK), (20, *SPELL))},
         lambda v: [bytes([0x65, len(v["odds"])]) + b"".join(struct.pack(">BBh", *row) for row in v["odds"])],
         _only(0x65, lambda a: {"odds": tuple(a["choices"])} if a["choices"] else None), _odds_words),
    Kind("target", ACTIONS, "Choose who it is for", (Field("target", "What follows is for", "choice", _choices(TARGETS, COMMON_TARGETS)),),
         {"target": 2}, lambda v: [bytes([0x0a, v["target"]])], _only(0x0a, lambda a: {"target": a["mode"]}),
         lambda v, names: f"Aim at {TARGETS.get(v['target'], 'target ' + str(v['target']))}"),
    Kind("strength", ACTIONS, "Make what follows stronger or weaker", (Field("percent", "Strength in %", "number", low=0, high=999),),
         {"percent": 150}, lambda v: [struct.pack(">BBh", 0x6f, 0, v["percent"])],
         _only(0x6f, lambda a: {"percent": a["percent"]} if a["indirect"] != 1 else None),
         lambda v, names: f"What follows has {_percent(v['percent'])} of its strength"),
    Kind("usual strength", ACTIONS, "Usual strength again", (), {}, lambda v: [b"\x70"], _only(0x70, lambda a: {}),
         lambda v, names: "What follows has its usual strength again"),
    Kind("say", TEXTS, "Say something and wait until it was read", (
        Field("text", "Text", "text"), Field("place", "Where", "choice", (("bottom", "In a window at the bottom"), ("top", "In a line at the top"))),
        Field("close", "Close the window at the bottom afterwards", "yes")), {"text": None, "place": "bottom", "close": True},
        _say, _read_say, lambda v, names: f"Say ({v['place']}): {names.text(v['text'])}" + ("" if v["close"] else ", and keep the window"), 3),
    Kind("text", TEXTS, "Show a text and go on at once", (
        Field("text", "Text", "text"), Field("place", "Where", "choice", (("top", "In a line at the top"), ("bottom", "In a window at the bottom"))),
        Field("hold", "The line at the top stays until it is closed", "yes")), {"text": None, "place": "top", "hold": False},
        lambda v: [struct.pack(">BhB", 0x0c, v["text"], v["hold"]) if v["place"] == "top" else struct.pack(">Bh", 0x0f, v["text"])], _read_text,
        lambda v, names: f"Show ({v['place']}): {names.text(v['text'])}" + (", until it is closed" if v["hold"] else "")),
    Kind("switch", NUMBERS, "Turn a battle switch on or off", (
        Field("switch", "Battle switch", "number", low=0, high=127), Field("mark", "Turn it", "choice", _choices(MARKS))), {"switch": 64, "mark": 0},
        lambda v: [struct.pack(">BBhB", 7, 2, v["switch"], v["mark"])],
        _only(7, lambda a: {"switch": a["key"], "mark": a["mode"]} if a["bank"] == 2 and a["mode"] in MARKS and 0 <= a["key"] < 128 else None),
        lambda v, names: f"Turn battle switch {v['switch']} {MARKS[v['mark']]}"),
    Kind("number", NUMBERS, "Change a number or a value of the monster", (
        Field("place", "What", "place"), Field("operation", "It", "choice", _choices(OPERATIONS)), Field("value", "This", "value")),
        {"place": (OWN, 1), "operation": 0, "value": (FIXED, 1)},
        lambda v: [_calc(v["place"], v["operation"], v["value"])],
        _only(8, lambda a: {"place": (a["dst_bank"], a["dst_key"]), "operation": a["calc"], "value": (a["src_bank"], a["src_key"])}
              if a["calc"] in OPERATIONS else None), _number_words),
    Kind("about", NUMBERS, "Choose who the numbers and conditions are about", (
        Field("who", "Who", "choice", ((0, "this monster itself"), (1, "a party member"), (2, "a monster"), (3, "one of those it aims at"))),
        Field("number", "Which", "fighter")), {"who": 0, "number": 0},
        lambda v: [struct.pack(">BBBh", 0x0b, v["who"], 0, v["number"] if v["who"] else 0)],
        _only(0x0b, lambda a: {"who": a["kind"], "number": a["id"]} if not a["indirect"] and a["kind"] < 4 else None), _about_words),
    Kind("look", SHOW, "Take the look of another monster", (Field("look", "Look like", "look"),), {"model": 0, "variant": 0, "flag": 1},
         lambda v: [struct.pack(">BhBB", 0x35, v["model"], v["variant"], v["flag"])], _only(0x35, dict), _look_words),
    Kind("wait", SHOW, "Wait", (Field("frames", "Frames (30 are a second)", "number", low=0, high=255),), {"frames": 20},
         lambda v: [bytes([2, v["frames"]])], _only(2, dict), lambda v, names: f"Wait {v['frames']} frames"),
    Kind("music", SHOW, "Change the music", (Field("song", "Song", "sound", table="song"),), {"song": 0},
         lambda v: [bytes([3, v["song"]])], _only(3, lambda a: {"song": a["bgm"]}), lambda v, names: f"Play the song {names.of('song', v['song'])}"),
    Kind("no music", SHOW, "Stop the music", (), {}, lambda v: [b"\x04"], _only(4, dict), lambda v, names: "Stop the music"),
    Kind("sound", SHOW, "Play a sound", (Field("sound", "Sound", "sound", table="sound"),), {"sound": 0},
         lambda v: [bytes([5, v["sound"]])], _only(5, lambda a: {"sound": a["se"]}), lambda v, names: f"Play the sound {names.of('sound', v['sound'])}"),
    Kind("leave", FLOW, "Leave the battle", (), {}, lambda v: list(LEFT),
         lambda found: {} if [ins.raw for ins in found] == list(LEFT) else None, lambda v, names: "It leaves the battle", len(LEFT)),
    Kind("end", FLOW, "End the battle for all", (Field("result", "The battle counts as", "choice", (*_choices(RESULTS), (0, "what it is"))),),
         {"result": 0x1008}, lambda v: [*([struct.pack(">BBhB", 7, 5, v["result"], 0)] if v["result"] else []), b"\xf0"], _read_end,
         lambda v, names: "End the battle" + (f" as {RESULTS[v['result']]}" if v["result"] else ""), 2),
    Kind("over", FLOW, "The turn is over", (), {}, lambda v: [B.OVER], _only(0xff, dict), lambda v, names: "It is done here"),
)


# ---- tests --------------------------------------------------------------------------------------
def _test(code, read):
    def reader(found):
        return read(found[0].args) if len(found) == 1 and found[0].op == B.IF and found[0].args["sub"] == code else None
    return reader


def _sides(args) -> tuple:
    """A comparison with its plain number on the right."""
    a, how, b = (args["a_bank"], args["a_key"]), args["cmp"], (args["b_bank"], args["b_key"])
    return (b, MIRRORED[how], a) if a[0] == FIXED and b[0] != FIXED and how in MIRRORED else (a, how, b)


def _one_value(key):
    """Reads "this value of the fighter compared with a number"."""
    def read(args):
        a, how, b = _sides(args)
        return {"compare": how, "number": b[1]} if a == (FIGHTER, key) and b[0] == FIXED and how in COMPARISONS else None
    return _test(1, read)


def _read_chance(args):
    a, how, b = _sides(args)
    if a[0] == RANDOM and b[0] == FIXED and (a[1] >> 16, a[1] & 0xffff) == (1, 100) and how in (2, 3):
        chance = b[1] - (how == 2)
        return {"percent": chance} if 0 <= chance <= 100 else None
    return None


def _read_compare(args):
    a, how, b = _sides(args)
    return {"left": a, "compare": how, "right": b} if how in COMPARISONS else None


def _turn_words(values, names):
    number = values["number"]
    return {0: f"it is its turn number {number}", 5: f"it is its turn number {number} or a later one",
            4: f"it has taken more than {number} turns", 2: f"it has taken less than {number} turns"}.get(
        values["compare"], f"the number of its turn {COMPARISONS[values['compare']]} {number}")


def _status_words(values, names):
    found = [name for bit, name in enumerate(STATUSES) if values["bits"] >> bit & 1]
    joined = {0: " and ", 1: " or "}.get(values["how"], " or ").join(found) or "no status"
    return f"it {'does not have' if values['how'] == 2 else 'has'} {joined}"


HEALTH, TIME, HIT, AROUND, NUMBER = "Its HP and turns", "Chance", "What hit it", "Who is there", "Switches and numbers"
_COMPARE = Field("compare", "", "choice", _choices(COMPARISONS, (3, 2, 5, 4, 0, 1)))
HIT_BY = {0: "a battle ability", 1: "a spell or its effect", 2: "an item with the effect of a spell"}
TESTS = (
    Kind("hp", HEALTH, "Its HP", (_COMPARE, Field("number", "% of the highest HP", "number", low=0, high=100)), {"compare": 3, "number": 50},
         lambda v: [_compare((FIGHTER, 9), v["compare"], (FIXED, v["number"]))], _one_value(9),
         lambda v, names: f"HP {COMPARISONS[v['compare']]} {_percent(v['number'])}"),
    Kind("turn", HEALTH, "Which of its turns it is", (_COMPARE, Field("number", "turn number", "number", low=0, high=9999)),
         {"compare": 0, "number": 1}, lambda v: [_compare((FIGHTER, 0), v["compare"], (FIXED, v["number"]))], _one_value(0), _turn_words),
    Kind("chance", TIME, "By chance", (Field("percent", "Chance in %", "number", low=0, high=100),), {"percent": 50},
         lambda v: [_compare(random_value(1, 100), 3, (FIXED, v["percent"]))], _test(1, _read_chance),
         lambda v, names: f"a chance of {_percent(v['percent'])} comes true"),
    Kind("hit", HIT, "What it was hit by", (Field("bits", "It was hit by", "choice", _choices(HITS)),
                                            Field("clear", "Count every hit only once", "yes")), {"bits": 3, "clear": True},
         lambda v: [struct.pack(">BBBiBB", 9, 2, 7, v["bits"], 1, v["clear"])],
         _test(2, lambda a: {"bits": a["mask"], "clear": bool(a["clear"])} if a["field"] == 7 and a["mode"] == 1 and a["mask"] in HITS else None),
         lambda v, names: f"it was hit by {HITS[v['bits']]}"),
    Kind("hit by", HIT, "It was hit by a certain spell or ability", (Field("kind", "Hit by", "choice", _choices(HIT_BY)),
                                                                     Field("ident", "Which", "hit")), {"kind": 1, "ident": SPELL[1]},
         lambda v: [struct.pack(">BBBh", 9, 3, v["kind"], v["ident"])],
         _test(3, lambda a: {"kind": a["kind"], "ident": a["id"]} if a["kind"] in HIT_BY else None),
         lambda v, names: f"the last hit was {names.of('commands' if v['kind'] == 0 else 'magic', v['ident'])}" + (" from an item" if v["kind"] == 2 else "")),
    Kind("there", AROUND, "Someone is in the battle", (Field("who", "Who", "choice", ((2, "a monster"), (1, "a party member"))),
                                                       Field("number", "Which", "fighter")), {"who": 2, "number": 1},
         lambda v: [struct.pack(">BBBBh", 9, 4, v["who"], 0, v["number"])],
         _test(4, lambda a: {"who": a["kind"], "number": a["id"]} if not a["indirect"] and a["kind"] in (1, 2) else None),
         lambda v, names: f"{names.of('monsters' if v['who'] == 2 else 'characters', v['number'])} is in the battle"),
    Kind("status", AROUND, "It has a status", (Field("how", "", "choice", ((1, "has one of these"), (0, "has all of these"), (2, "has none of these"))),
                                               Field("bits", "Status", "bits", tuple(enumerate(STATUSES)))), {"how": 1, "bits": 1},
         lambda v: [struct.pack(">BBBiBB", 9, 2, 0, v["bits"], v["how"], 0)],
         _test(2, lambda a: {"how": a["mode"], "bits": a["mask"]} if a["field"] == 0 and a["mode"] < 3 and not a["clear"]
               and 0 < a["mask"] < 1 << len(STATUSES) else None), _status_words),
    Kind("switch", NUMBER, "A battle switch", (Field("switch", "Battle switch", "number", low=0, high=127),
                                               Field("off", "is", "choice", ((0, "on"), (1, "off"))), Field("clear", "Turn it off then", "yes")),
         {"switch": 64, "off": 0, "clear": False}, lambda v: [struct.pack(">BBBhBB", 9, 0, 2, v["switch"], v["off"], v["clear"])],
         _test(0, lambda a: {"switch": a["key"], "off": int(a["invert"] != 0), "clear": bool(a["clear"])}
               if a["bank"] == 2 and 0 <= a["key"] < 128 else None),
         lambda v, names: f"battle switch {v['switch']} is {('on', 'off')[v['off']]}" + (" (it is turned off then)" if v["clear"] else "")),
    Kind("compare", NUMBER, "Compare a number", (Field("left", "This", "value"), _COMPARE, Field("right", "this", "value")),
         {"left": (OWN, 1), "compare": 0, "right": (FIXED, 0)}, lambda v: [_compare(v["left"], v["compare"], v["right"])], _test(1, _read_compare),
         lambda v, names: f"{value_words(v['left'], names)} {COMPARISONS[v['compare']]} {value_words(v['right'], names)}"),
)
OTHER = Kind("other", "", "Another instruction", (), {}, None, None, None)
OTHER_TEST = Kind("other", "", "Another condition", (), {}, None, None, None)

# ---- reading ------------------------------------------------------------------------------------------
def instruction(raw: bytes):
    return B.decode(raw + bytes(16), 0)


def read_test(raw: bytes) -> tuple:
    """(kind, values) of a test."""
    found = [instruction(raw)]
    for kind in TESTS:
        if (values := kind.read(found)) is not None:
            return kind, values
    return OTHER_TEST, {}


def read_steps(block, at: int) -> tuple:
    """(kind, values, how many steps of the block it stands for) of the step at ``at``."""
    raws = []
    for item in block[at:at + max(kind.length for kind in STEPS)]:
        if not isinstance(item, B.Step):
            break
        raws.append(item.raw)
    found = [instruction(raw) for raw in raws]
    for count in range(len(found), 0, -1):
        for kind in STEPS:
            if kind.length >= count and (values := kind.read(found[:count])) is not None:
                return kind, values, count
    return OTHER, {}, 1


def slices(block) -> list:
    """The block as it is shown: [(where, how many items)]."""
    found, at = [], 0
    while at < len(block):
        count = read_steps(block, at)[2] if isinstance(block[at], B.Step) else 1
        found.append((at, count))
        at += count
    return found


def raw_words(raw: bytes, names) -> str:
    """An instruction without a form: its name and FFOracle's reading of it."""
    from ffd.bsc.disasm import render
    ins = instruction(raw)
    title = OTHERS.get(ins.op, "It is done here" if ins.flow == "end" else "Instruction")
    text = render(ins, names.oracle)
    if ins.op == B.IF:
        return text.removeprefix("IF ").rsplit(" ELSE ", 1)[0]
    text = text.removeprefix(ins.name).strip()
    return title + (f" ({text})" if text else "")


def step_words(block, at: int, names) -> str:
    kind, values, _count = read_steps(block, at)
    return raw_words(block[at].raw, names) if kind is OTHER else kind.words(values, names)


def test_words(raw: bytes, names) -> str:
    kind, values = read_test(raw)
    return raw_words(raw, names) if kind is OTHER_TEST else kind.words(values, names)


def when_words(item, names) -> str:
    return "When " + " and ".join(test_words(test, names) for test in item.tests)


PART_NAMES = {B.TURN: "On its turn", B.START: "When the battle starts", B.HIT: "When it was hit",
              B.CONFUSED: "On its turn while confused", B.FALLS: "When it falls"}


def lines(block, names, depth: int = 0) -> list[str]:
    """The block as indented lines."""
    found, room = [], "    " * depth
    for at, _count in slices(block):
        item = block[at]
        if isinstance(item, B.When):
            found += [f"{room}{when_words(item, names)}:", *lines(item.then, names, depth + 1)]
            if item.otherwise:
                found += [f"{room}Otherwise:", *lines(item.otherwise, names, depth + 1)]
        elif isinstance(item, B.Repeat):
            found += [f"{room}Again and again:", *lines(item.block, names, depth + 1)]
        elif isinstance(item, B.Again):
            found.append(f"{room}Once more from the start of the repeat" + (f" ({item.outer} further out)" if item.outer else ""))
        else:
            found.append(room + step_words(block, at, names))
    return found


class Names:
    """Names for the words, from an open window (``app``); without one there are only numbers."""

    def __init__(self, app=None):
        self.app, self.namer = app, app.namer() if app is not None else None
        self._looks = None

    def of(self, table, ident) -> str:
        return (self.namer and self.namer.name((table, ident))) or f"{table} {ident}"

    def text(self, number) -> str:
        try:
            text = self.app.project.record_text("battle_messages", number)[0]
        except (AttributeError, OSError, ValueError, KeyError, IndexError):
            return f"text {number}"
        return "\u201c" + " ".join(text.split()) + "\u201d"

    def looks(self) -> dict:
        """{(picture, variant): the monsters with it}."""
        if self._looks is None:
            self._looks = {}
            try:
                for row in self.app.context.rows("monsters"):
                    look = int.from_bytes(row.body[56:58], "big", signed=True), row.body[58]
                    self._looks.setdefault(look, []).append(row.id)
            except (AttributeError, OSError, ValueError, KeyError, IndexError):
                pass
        return self._looks

    def look(self, model, variant) -> str:
        found = self.looks().get((model, variant))
        return self.of("monsters", found[0]) if found else f"picture {model}, variant {variant}"

    def oracle(self, kind, ident):
        """Names for FFOracle's listing."""
        table = {"ability": "commands", "magic": "magic", "item": "items", "monster": "monsters", "chara": "characters"}.get(kind)
        return self.of(table, ident) if table and self.namer else None
