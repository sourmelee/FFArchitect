"""Session-local single-layer tile stamps; exact slot/atlas identities are preserved."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib

MAX_BRUSH_CELLS = 4096


def sheet_identity(info, sheets, slot):
    sheet = sheets.get(slot)
    if sheet is None:
        raise ValueError(f"Tileset slot {slot} is unavailable")
    image, size = sheet
    return (info[f"mc_id_slot{slot}"], info[f"variant_slot{slot}"], size,
            image.size, image.mode, hashlib.sha256(image.tobytes()).hexdigest())


def check_word(word, sheets):
    if type(word) is not int or not 0 <= word <= 0x1ff:
        raise ValueError("Clipboard contains an unsupported native tile word")
    if word:
        slot, tile = word >> 8, word & 255
        sheet = sheets.get(slot)
        if sheet is None:
            raise ValueError(f"Tileset slot {slot} is unavailable")
        image, size = sheet
        columns = image.width // size
        if columns < 1 or (tile // columns + 1) * size > image.height:
            raise ValueError("Clipboard tile lies outside its tileset image")


@dataclass(frozen=True)
class TileBrush:
    width: int
    height: int
    words: tuple[int, ...]
    identities: tuple

    @classmethod
    def capture(cls, width, height, words, info, sheets):
        if (type(width) is not int or type(height) is not int or
                width < 1 or height < 1 or width * height > MAX_BRUSH_CELLS):
            raise ValueError("Choose a selection of at most 4096 tiles")
        words = tuple(words)
        if len(words) != width * height:
            raise ValueError("Tile selection dimensions do not match its contents")
        for word in set(words):
            check_word(word, sheets)
        slots = sorted({word >> 8 for word in words if word})
        return cls(width, height, words,
                   tuple((slot, sheet_identity(info, sheets, slot)) for slot in slots))

    def changes(self, x, y, info, sheets, *, mirror_x=False, mirror_y=False, skip_empty=False):
        if not (0 <= x and 0 <= y and x + self.width <= info["w"] and
                y + self.height <= info["h"]):
            raise ValueError("The complete stamp must fit inside the map")
        for slot, identity in self.identities:
            if sheet_identity(info, sheets, slot) != identity:
                raise ValueError(f"Clipboard tileset slot {slot} does not match the destination")
        result = []
        for dy in range(self.height):
            sy = self.height - 1 - dy if mirror_y else dy
            for dx in range(self.width):
                sx = self.width - 1 - dx if mirror_x else dx
                word = self.words[sy * self.width + sx]
                if not word and skip_empty:
                    continue
                result.append((x + dx, y + dy, word))
        return result
