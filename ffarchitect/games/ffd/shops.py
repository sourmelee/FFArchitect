"""Shops: every ``Open shop`` command of the maps, gathered by what they sell.

The game has no shop table (FFOracle ``docs/formats/shops.md``, ARM): a shop is a 138-byte event command,
u8 0x4F · u8 kind (0 items, 1 magic) · s16 title message · 5 bytes that nothing reads · u8 number of
goods · 64 × s16 goods. Prices belong to the item and spell records. The same stock often stands in
several commands: one for each clerk, or for each state of the story.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .event_ir import decode_event_map

OPEN_SHOP = 0x4f
SIZE = 138
SLOTS = 64
MOST = {0: SLOTS, 1: 15}          # the magic shop's list does not scroll; the game's largest has 15 spells
TABLES = {0: "items", 1: "magic"}
KEY_ITEM = 25                     # never enters the bag (GameClass::AddItem)


@dataclass(frozen=True)
class Stock:
    kind: int
    title: int
    goods: tuple[int, ...]


@dataclass(frozen=True)
class Place:
    map_key: str
    event: int
    event_id: int
    block: int
    packet: bytes


def is_shop(packet: bytes) -> bool:
    return len(packet) == SIZE and packet[0] == OPEN_SHOP and packet[1] in TABLES and packet[9] <= SLOTS


def read_stock(packet: bytes) -> Stock:
    if not is_shop(packet):
        raise ValueError("Not an Open shop command")
    word = lambda at: int.from_bytes(packet[at:at + 2], "big", signed=True)
    return Stock(packet[1], word(2), tuple(word(10 + 2 * i) for i in range(packet[9])))


def write_stock(packet: bytes, stock: Stock) -> bytes:
    """``packet`` selling ``stock``; the kind of shop stays."""
    old = read_stock(packet)
    if stock.kind != old.kind:
        raise ValueError("The kind of a shop cannot change")
    if not 1 <= len(stock.goods) <= MOST[stock.kind]:
        raise ValueError(f"This shop can sell 1 to {MOST[stock.kind]} different things")
    if any(type(v) is not int or not -32768 <= v <= 32767 for v in (stock.title, *stock.goods)):
        raise ValueError("Invalid shop value")
    goods = b"".join(ident.to_bytes(2, "big", signed=True) for ident in stock.goods)
    return (packet[:2] + stock.title.to_bytes(2, "big", signed=True) + packet[4:9]
            + bytes([len(stock.goods)]) + goods.ljust(2 * SLOTS, b"\0"))


def is_shop_change(original: bytes, packet: bytes) -> bool:
    """Same kind of shop and nothing changed but title and goods; every new entry is a possible number."""
    if not is_shop(original) or not is_shop(packet) or original[1] != packet[1] or original[4:9] != packet[4:9]:
        return False
    old, new = read_stock(original), read_stock(packet)
    if any(packet[10 + 2 * packet[9]:]) and packet[10 + 2 * packet[9]:] != original[10 + 2 * packet[9]:]:
        return False
    highest = 639 if new.kind == 0 else 255
    return all(0 <= ident <= highest or ident in old.goods for ident in new.goods)


def scan_shops(project, keys=None) -> tuple[list[Place], list[str]]:
    """Every shop command with the project's changes, and the maps that could not be read."""
    places, failed = [], []
    for key in sorted(project.maps if keys is None else keys, key=lambda k: tuple(map(int, k.split(":")))):
        try:
            event_map = decode_event_map(project.effective_events(project.map(key)))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            failed.append(f"{key}: {exc}")
            continue
        for index, event in enumerate(event_map.events):
            for block, packet in enumerate(event.packets):
                if is_shop(packet.data):
                    places.append(Place(key, index, int.from_bytes(event.header[:2], "big"), block, packet.data))
    return places, failed


def by_stock(places) -> dict:
    """{Stock: [Place, ...]} in the order of the first place."""
    shops = defaultdict(list)
    for place in places:
        shops[read_stock(place.packet)].append(place)
    return dict(shops)
