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


def palette_rectangle(start, end):
    """Bounds in the displayed 16×16 tile-ID palette, not native atlas columns."""
    x0, y0 = start
    x1, y1 = end
    x1 = max(0, min(15, x1))
    y1 = max(0, min(15, y1))
    if not (0 <= x0 < 16 and 0 <= y0 < 16):
        raise ValueError("Palette selection must start inside the palette")
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def palette_brush(slot, bounds, info, sheets):
    if type(slot) is not int or slot not in (0, 1) or sheets.get(slot) is None:
        raise ValueError("Select an available tileset slot")
    x0, y0, x1, y1 = bounds
    if not (0 <= x0 <= x1 < 16 and 0 <= y0 <= y1 < 16):
        raise ValueError("Invalid palette selection bounds")
    return TileBrush.capture(x1-x0+1, y1-y0+1,
                             ((slot << 8) | (y*16+x)
                              for y in range(y0, y1+1) for x in range(x0, x1+1)),
                             info, sheets)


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


@dataclass(frozen=True)
class LayerBrush:
    """Session-local capture of multiple existing drawable native planes."""
    width: int
    height: int
    planes: tuple[tuple[int, TileBrush], ...]

    @classmethod
    def capture(cls, width, height, planes, info, sheets):
        planes = tuple(planes)
        if not planes or len(planes) < 2:
            raise ValueError("Select at least two visible drawable layers")
        indices = [layer for layer, _ in planes]
        if any(type(layer) is not int or layer < 0 for layer in indices) or indices != sorted(set(indices)):
            raise ValueError("Invalid or duplicate layer indices")
        if (type(width) is not int or type(height) is not int or width < 1
                or height < 1 or width * height * len(planes) > MAX_BRUSH_CELLS):
            raise ValueError("Multilayer selection may contain at most 4096 cells across all layers")
        return cls(width, height, tuple(
            (layer, TileBrush.capture(width, height, words, info, sheets))
            for layer, words in planes))

    def changes(self, x, y, info, sheets, offsets, visible, **options):
        result = []
        for layer, brush in self.planes:
            if layer >= len(offsets) or offsets[layer] is None or not visible(layer):
                raise ValueError(f"Destination layer {layer} is missing or hidden")
            result.extend((layer, cx, cy, word) for cx, cy, word in
                          brush.changes(x, y, info, sheets, **options))
        return result
