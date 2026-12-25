"""Ready-made events: a chest, an inn, a shop, a villager, a thing to look at, a resting place, a boss and a scene.

Each is made of commands as the game's own events use them, from a few values (the classes below), at a tile of a map.
What it needs besides (messages, a free switch) is made with it, and events and switches get names. Afterwards it is an
ordinary event: the event window shows and changes all of it, and nothing here is stored.

How the game does these things (FFOracle ``docs/formats/names.md``, ``events.md``): the values for a common event go into
the variables of bank 2, then the event is called. 259 opens a chest, 264 is the night at an inn, 257 starts a battle.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .annotations import EMPTY
from .command_words import INN as INN_EVENT
from .doors import LEFT, RIGHT, UP
from .event_records import CHARACTER, PLACE, PLAYER, EventCopy
from .event_script import Command
from .event_writing import (END, HEAL, TITLE_SCREEN, Ask, If, call, fade, fade_song, flat, gil, item, jingle, message,
                            set_values, song, sound, switch, wait, walk, word)
from .free_switches import CHESTS, FIGHT, SAVED, free_switch
from .messages import _text, message_slots
from .shops import MOST, read_stock, write_stock
from .usages import BATTLE, TREASURE

# The game's own events and commands that these are made from.
CHEST, BLOCK = ("0:1:608", 2), ("0:1:604", 7)              # a chest; a character without a picture
INN, SHOP, SPELLS, FIGHT_VALUES = "5:0:101:3:0", "0:0:507:2:0", "1:0:508:2:0", "0:1:902:10:43"
SONG_NOW = "0:6:10000:5:59"            # puts the number of the song that belongs to the map now into variable 2:0
OPENED, FADED_IN = (0, 10), (0, 0)     # switch 0:10 on: the map does not fade in by itself; 0:0 on: the scene may start
CHIME, SLEEP = 5, 3                    # sound "received", jingle "a night's rest"
MOST_GIL, MOST_COUNT, MOST_PRICE, MOST_STEPS = 9_999_999, 99, 9_999, 15
STANDS, WALKS, STROLLS = 1, 2, 3       # header 0x35: stands still, stays in its rectangle, goes anywhere
SPEED, PAUSE = 2, 2


@dataclass(frozen=True)
class Gift:
    item: int = 0
    count: int = 1
    gil: int = 0

    def __bool__(self):
        return bool(self.item or self.gil)


@dataclass(frozen=True)
class Chest:
    gift: Gift = Gift()


@dataclass(frozen=True)
class Inn:
    price: int = 10
    sprite: tuple[int, int] = (54, 0)
    facing: int = 1
    bed: tuple[int, int, int] | None = None    # layer, x, y: where the party wakes up
    side: int = RIGHT                           # LEFT or RIGHT: where it gets out of the bed


@dataclass(frozen=True)
class Shop:
    goods: tuple[int, ...] = ()
    magic: bool = False
    title: str = ""
    sprite: tuple[int, int] = (56, 0)
    facing: int = 1


@dataclass(frozen=True)
class Villager:
    lines: tuple[tuple[str, str], ...] = ()    # (text, speaker)
    sprite: tuple[int, int] = (50, 0)
    facing: int = 1
    movement: int = STANDS
    gift: Gift = Gift()                         # handed over once
    later: tuple[tuple[str, str], ...] = ()    # said instead once the gift is given, or once ``when`` is on
    when: tuple[int, int] | None = None         # a switch


@dataclass(frozen=True)
class Look:
    lines: tuple[tuple[str, str], ...] = ()
    blocks: bool = True


@dataclass(frozen=True)
class Rest:
    question: str = "Rest here for a while?"
    after: str = "Everyone feels rested."
    sprite: tuple[int, int] | None = None


@dataclass(frozen=True)
class Boss:
    battle: int = 0
    lines: tuple[tuple[str, str], ...] = ()
    sprite: tuple[int, int] = (59, 2)
    facing: int = 1
    song: int = 33
    background: tuple[int, int] | None = None  # None: that of the map
    after: tuple[tuple[str, str], ...] = ()
    gift: Gift = Gift()


@dataclass(frozen=True)
class Scene:
    lines: tuple[tuple[str, str], ...] = ()
    steps: int = 0
    direction: int = UP
    song: int = 0
    gift: Gift = Gift()
    the_end: bool = False                       # goes back to the title screen


@dataclass
class Made:
    """What was put on the map: the place of the event in the list, and the switch that belongs to it."""
    event: int
    switch: tuple[int, int] | None = None
    helpers: tuple[int, ...] = field(default=())


# ---- small parts ------------------------------------------------------------------------------------------------------
def _lines(project, key, lines) -> tuple[Command, ...]:
    bank = project.maps[key].group
    return tuple(message(project.add_message(bank, line)) for line in lines)


def message_with(project, bank: int, text: str) -> int:
    """The message of a chapter that has exactly this text and no speaker; a new one when there is none."""
    data = project.effective_message_file(bank)
    for ident, (words, speaker) in enumerate(message_slots(data)):
        try:
            if _text(data, words) == text and not _text(data, speaker):
                return ident
        except ValueError:
            continue
    return project.add_message(bank, (text, ""))


def gift_words(project, gift: Gift) -> str:
    parts = []
    if gift.item:
        name = project.record_text("items", gift.item)[0]
        parts.append(name if gift.count == 1 else f"{gift.count} x {name}")
    if gift.gil:
        parts.append(f"{gift.gil} gil")
    return " and ".join(parts)


def _give(project, key, gift: Gift) -> tuple[Command, ...]:
    if not gift:
        return ()
    return (sound(CHIME), *((item(gift.item, gift.count),) if gift.item else ()), *((gil(gift.gil),) if gift.gil else ()),
            message(message_with(project, project.maps[key].group, f"Received {gift_words(project, gift)}.")))


def _values(project, origin: str, values) -> Command:
    return Command(set_values(project.origin_packet(origin), values), origin)


def _put(project, key, kind, x, y, script=(), *, trigger=None, sprite=None, facing=None, movement=STANDS, when=()) -> int:
    """An event from the plain ones of the game. ``when`` = up to two (bank, switch, on)."""
    empty = project.empty_event(kind, key)
    return _place(project, key, empty, x, y, script, trigger=trigger, sprite=sprite, facing=facing, movement=movement, when=when)


def _place(project, key, like: EventCopy, x, y, script, *, trigger=None, sprite=None, facing=None, movement=STANDS, when=()) -> int:
    header = bytearray(like.header)
    if trigger is not None:
        header[8] = trigger
    for at in (9, 14):
        header[at] = 0
    for at, (bank, number, on) in zip((9, 14), when, strict=False):
        header[at:at + 5] = bytes([1, bank]) + word(number) + bytes([int(on)])
    if sprite is not None:
        header[0x2b:0x2e] = word(sprite[0]) + bytes([sprite[1]])
    if facing is not None:
        header[0x35], header[0x36], header[0x38], header[0x3b] = movement, facing, SPEED, PAUSE
    return project.paste_event(key, EventCopy(like.origin, bytes(header), flat(script)), x, y)


def _name_event(project, key, index, name) -> None:
    project.set_annotation(f"event:{key}:{index}", {**EMPTY, "name": name[:120]})


def _own_switch(project, bank, name) -> tuple[int, int]:
    number = free_switch(project, bank)
    project.set_annotation(f"switch:{bank}:{number}", {**EMPTY, "name": name[:120]})
    return bank, number


def _dark(project, key, x, y, *when) -> int:
    """Keeps the map black until the scene with the same conditions fades it in."""
    index = _put(project, key, PLACE, x, y, (switch(*OPENED),), trigger=4, when=((*FADED_IN, False), *when))
    _name_event(project, key, index, "Black until the scene starts")
    return index


# ---- checks -----------------------------------------------------------------------------------------------------------
def _whole(value, low, high, words) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{words}: {low} to {high}")


def check_lines(lines, words) -> None:
    if any(not text.strip() for text, _speaker in lines):
        raise ValueError(f"{words}: a page is empty")


def check_gift(project, gift: Gift) -> None:
    _whole(gift.gil, 0, MOST_GIL, "Gil")
    if gift.item:
        if not 1 <= gift.item < len(project.record_texts("items")):
            raise ValueError("The game has no such item")
        _whole(gift.count, 1, MOST_COUNT, "Count")


# ---- the events -------------------------------------------------------------------------------------------------------
def add_chest(project, key, x, y, chest: Chest) -> Made:
    gift = chest.gift
    if not gift:
        raise ValueError("Choose what is in the chest")
    check_gift(project, gift)
    what = gift_words(project, gift)
    bank, number = _own_switch(project, CHESTS, f"Chest opened: {what}")
    like = project.copy_event(*CHEST)
    origin = like.commands[0].origin
    values = _values(project, origin, {8: gift.item, 9: gift.count if gift.item else 0, 10: gift.gil, 12: number})
    index = _place(project, key, like, x, y, (values, call(TREASURE), END), when=((bank, number, False),))
    _name_event(project, key, index, f"Chest: {what}")
    return Made(index, (bank, number))


def way_out_of_bed(is_open, x, y, side) -> tuple[int, int, int] | None:
    """(x, y, side) where the party can get up when a bed was pointed at: that tile, or the one above or below it. On
    the pillow the way to the side is open, on the blanket it is not, and the party would stand there for good.
    ``is_open(x, y, side)``: whether one can step from the tile to that side."""
    return next(((x, row, way) for row in (y, y - 1, y + 1) for way in (side, LEFT + RIGHT - side) if is_open(x, row, way)), None)


def add_inn(project, key, x, y, inn: Inn) -> Made:
    _whole(inn.price, 0, MOST_PRICE, "Price")
    info = project.map(key).info
    if inn.bed is not None and not (0 <= inn.bed[1] < info["w"] and 0 <= inn.bed[2] < info["h"]):
        raise ValueError("The bed must be on this map")
    if inn.side not in (LEFT, RIGHT):
        raise ValueError("The party gets up to the left or to the right")
    layer, bed_x, bed_y = inn.bed or (0, 0, 0)
    values = _values(project, INN, {0: inn.price, 1: layer, 2: bed_x, 3: bed_y, 4: inn.side, 6: int(inn.bed is not None)})
    index = _put(project, key, CHARACTER, x, y, (values, call(INN_EVENT), END), sprite=inn.sprite, facing=inn.facing)
    _name_event(project, key, index, f"Inn, {inn.price} gil")
    return Made(index)


def add_shop(project, key, x, y, shop: Shop) -> Made:
    kind = int(shop.magic)
    if not shop.goods:
        raise ValueError("Choose what the shop sells")
    if not shop.title.strip():
        raise ValueError("The shop needs a title")
    if len(shop.goods) > MOST[kind]:
        raise ValueError(f"This shop can sell {MOST[kind]} different things at most")
    origin = SPELLS if shop.magic else SHOP
    title = message_with(project, project.maps[key].group, shop.title.strip())
    packet = write_stock(project.origin_packet(origin), replace(read_stock(project.origin_packet(origin)), title=title,
                                                               goods=tuple(shop.goods)))
    index = _put(project, key, CHARACTER, x, y, (Command(packet, origin),), sprite=shop.sprite, facing=shop.facing)
    _name_event(project, key, index, f"Shop: {shop.title.strip()}")
    return Made(index)


def add_villager(project, key, x, y, villager: Villager) -> Made:
    check_lines(villager.lines, "What the character says")
    check_lines(villager.later, "What the character says later")
    check_gift(project, villager.gift)
    if not villager.lines:
        raise ValueError("The character says nothing")
    if villager.gift and villager.when is not None:
        raise ValueError("Choose a gift or a switch, not both")
    if (villager.when is not None) != bool(villager.later) and not villager.gift:
        raise ValueError("Other lines need a switch, and a switch needs other lines")
    who = next((speaker for _text, speaker in villager.lines if speaker.strip()), "")
    own = None
    script = _lines(project, key, villager.lines)
    later = _lines(project, key, villager.later) or script
    if villager.gift:
        own = _own_switch(project, SAVED, f"Received from {who or 'a character'}: {gift_words(project, villager.gift)}")
        script = (If(*own, False, (*script, *_give(project, key, villager.gift), switch(*own)), later),)
    elif villager.when is not None:
        script = (If(*villager.when, True, later, script),)
    index = _put(project, key, CHARACTER, x, y, script, sprite=villager.sprite, facing=villager.facing, movement=villager.movement)
    if who:
        _name_event(project, key, index, who)
    return Made(index, own)


def add_look(project, key, x, y, look: Look) -> Made:
    check_lines(look.lines, "Text")
    if not look.lines:
        raise ValueError("Write what the party reads")
    script = _lines(project, key, look.lines)
    if look.blocks:
        index = _place(project, key, project.copy_event(*BLOCK), x, y, script)
    else:
        index = _put(project, key, PLACE, x, y, script, trigger=1)
    _name_event(project, key, index, f"Look: {' '.join(look.lines[0][0].split())}")
    return Made(index)


def add_rest(project, key, x, y, rest: Rest) -> Made:
    if not rest.question.strip():
        raise ValueError("Write the question")
    bank = project.maps[key].group
    after = (message(message_with(project, bank, rest.after.strip())),) if rest.after.strip() else ()
    script = (Ask(message_with(project, bank, rest.question.strip()),
                  (fade(True, 20), HEAL, jingle(SLEEP), wait(80), fade(False, 20), *after)),)
    if rest.sprite is not None:
        index = _put(project, key, CHARACTER, x, y, script, sprite=rest.sprite, facing=1)
    else:
        index = _place(project, key, project.copy_event(*BLOCK), x, y, script)
    _name_event(project, key, index, "Resting place")
    return Made(index)


def _song_after(project) -> Command:
    """Variable 2:5 is the song that plays when the map is loaded again after a battle; 0 leaves it silent."""
    packet = bytearray(project.origin_packet(SONG_NOW))
    packet[5:7] = word(5)
    return Command(bytes(packet), SONG_NOW)


def fight(project, key, battle: int, song_number: int, background=None) -> tuple[Command, ...]:
    """Starts a battle that the party cannot flee from."""
    place, variant = background or project.map_properties(project.map(key))["background"]
    return (_values(project, FIGHT_VALUES, {0: battle, 1: place, 2: variant, 3: 0, 4: song_number, 5: 0, 6: 0, 7: 1}),
            _song_after(project), call(BATTLE))


def add_boss(project, key, x, y, boss: Boss) -> Made:
    check_lines(boss.lines, "Before the battle")
    check_lines(boss.after, "After the battle")
    check_gift(project, boss.gift)
    if project.formation(project.maps[key].group, boss.battle) is None:
        raise ValueError("Choose the battle")
    who = next((speaker for _text, speaker in reversed(boss.lines) if speaker.strip()), "") or "the boss"
    beaten, fought = _own_switch(project, SAVED, f"Defeated: {who}"), _own_switch(project, FIGHT, f"Battle just won: {who}")
    index = _put(project, key, CHARACTER, x, y, (*_lines(project, key, boss.lines), switch(*fought),
                                                 *fight(project, key, boss.battle, boss.song, boss.background)),
                 sprite=boss.sprite, facing=boss.facing, when=((*beaten, False),))
    _name_event(project, key, index, f"Boss: {who}")
    # The map is loaded again after a battle, so what comes next is a scene of its own.
    dark = _dark(project, key, x, y, (*fought, True))
    then = _put(project, key, PLACE, x, y, (
        fade(False, 20), wait(10), *_lines(project, key, boss.after), *_give(project, key, boss.gift), switch(*beaten), switch(*fought, False)),
        trigger=4, when=((*fought, True), (*FADED_IN, True)))
    _name_event(project, key, then, f"After the battle: {who}")
    return Made(index, beaten, (dark, then))


def add_scene(project, key, x, y, scene: Scene) -> Made:
    check_lines(scene.lines, "Text")
    check_gift(project, scene.gift)
    _whole(scene.steps, 0, MOST_STEPS, "Steps")
    if not (scene.lines or scene.steps or scene.gift or scene.the_end):
        raise ValueError("Nothing happens in this scene")
    seen = _own_switch(project, SAVED, f"Scene seen on map {key}")
    dark = _dark(project, key, x, y, (*seen, False))
    script = (*((song(scene.song),) if scene.song else ()), fade(False, 20), wait(20),
              *((*walk(PLAYER, [scene.direction] * scene.steps), wait(10)) if scene.steps else ()),
              *_lines(project, key, scene.lines), *_give(project, key, scene.gift), switch(*seen),
              *((fade_song(40), fade(True, 40), wait(40), TITLE_SCREEN) if scene.the_end else ()))
    index = _put(project, key, PLACE, x, y, script, trigger=4, when=((*seen, False), (*FADED_IN, True)))
    _name_event(project, key, index, "The end" if scene.the_end else "Scene on arrival")
    return Made(index, seen, (dark,))


MAKE = {Chest: add_chest, Inn: add_inn, Shop: add_shop, Villager: add_villager, Look: add_look, Rest: add_rest, Boss: add_boss,
        Scene: add_scene}
WORDS = {Chest: "treasure chest", Inn: "inn", Shop: "shop", Villager: "character", Look: "thing to look at", Rest: "resting place",
         Boss: "boss", Scene: "scene"}


def add_ready_event(project, key: str, x: int, y: int, values) -> Made:
    """Put the event that ``values`` describe on the map at ``x``, ``y``."""
    return MAKE[type(values)](project, key, x, y, values)
