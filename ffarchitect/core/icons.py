"""Original 16 x 16 toolbar icons, drawn with plain primitives (no third-party art).

Icons are pixel art: they are produced at 16 x 16 and only ever enlarged by a
whole-number factor (nearest neighbour), following the project's pixel rule.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

SIZE = 16
INK = (40, 44, 52, 255)
PAPER = (250, 250, 245, 255)
BLUE = (60, 120, 210, 255)
GREEN = (60, 160, 90, 255)
RED = (205, 70, 60, 255)
GOLD = (220, 170, 50, 255)
GREY = (150, 150, 158, 255)
BROWN = (150, 100, 55, 255)


def _canvas():
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def _folder(d):
    d.polygon([(1, 4), (6, 4), (7, 5), (14, 5), (14, 13), (1, 13)], fill=GOLD, outline=INK)
    d.line([(1, 7), (14, 7)], fill=INK)


def _project(d):
    d.rectangle([3, 1, 12, 14], fill=BLUE, outline=INK)
    d.rectangle([5, 3, 10, 6], fill=PAPER)
    d.line([(3, 12), (12, 12)], fill=PAPER)


def _save(d):
    d.rectangle([1, 1, 14, 14], fill=BLUE, outline=INK)
    d.rectangle([4, 2, 11, 6], fill=PAPER)
    d.rectangle([4, 9, 11, 13], fill=GREY)
    d.point((9, 3), fill=INK)


def _arrow(d, mirror):
    pts = [(2, 7), (7, 2), (7, 5), (13, 5), (13, 11), (10, 11), (10, 9), (7, 9), (7, 12)]
    if mirror:
        pts = [(15 - x, y) for x, y in pts]
    d.polygon(pts, fill=GREEN, outline=INK)


def _layer(d, highlight):
    for i, top in enumerate((2, 6, 10)):
        colour = BLUE if i == highlight else GREY
        d.polygon([(1, top + 2), (8, top - 1), (14, top + 2), (8, top + 5)], fill=colour, outline=INK)


def _event(d):
    d.rectangle([2, 2, 13, 13], fill=PAPER, outline=INK)
    d.rectangle([5, 4, 10, 8], fill=RED)
    d.rectangle([4, 9, 11, 11], fill=RED)


def _walk(d):
    d.rectangle([1, 1, 14, 14], fill=GREEN, outline=INK)
    d.rectangle([8, 1, 14, 14], fill=RED, outline=INK)
    d.ellipse([3, 9, 5, 12], fill=PAPER)
    d.ellipse([4, 4, 6, 7], fill=PAPER)


def _pencil(d):
    d.polygon([(3, 12), (11, 4), (13, 6), (5, 14), (2, 14)], fill=GOLD, outline=INK)
    d.line([(10, 5), (12, 7)], fill=INK)


def _rectangle(d):
    d.rectangle([2, 4, 13, 12], fill=GREEN, outline=INK)


def _fill(d):
    d.polygon([(2, 7), (7, 2), (12, 7), (7, 12)], fill=GREY, outline=INK)
    d.polygon([(10, 9), (13, 9), (14, 13), (11, 14)], fill=BLUE)


def _terrain(d):
    d.rectangle([1, 1, 14, 14], fill=GREEN, outline=INK)
    d.polygon([(4, 14), (4, 9), (6, 7), (9, 7), (11, 5), (14, 5), (14, 14)], fill=BLUE)
    d.line([(4, 14), (4, 9), (6, 7), (9, 7), (11, 5), (14, 5)], fill=GOLD)


def _select(d):
    for x in range(2, 14, 3):
        d.line([(x, 3), (x + 1, 3)], fill=INK)
        d.line([(x, 12), (x + 1, 12)], fill=INK)
    for y in range(3, 13, 3):
        d.line([(2, y), (2, y + 1)], fill=INK)
        d.line([(13, y), (13, y + 1)], fill=INK)


def _stamp(d):
    d.rectangle([6, 1, 9, 7], fill=BROWN, outline=INK)
    d.rectangle([2, 8, 13, 11], fill=BROWN, outline=INK)
    d.line([(2, 14), (13, 14)], fill=RED)


def _inspect(d):
    d.ellipse([2, 2, 10, 10], fill=PAPER, outline=INK)
    d.line([(9, 9), (14, 14)], fill=INK, width=2)


DIGITS = {1: ["010", "110", "010", "010", "111"],
          2: ["110", "001", "010", "100", "111"],
          3: ["110", "001", "010", "001", "110"]}


def _zoom(d, factor):
    d.rectangle([1, 1, 14, 14], fill=PAPER, outline=INK)
    for y, row in enumerate(DIGITS[factor]):
        for x, bit in enumerate(row):
            if bit == "1":
                d.rectangle([3 + 2 * x, 3 + 2 * y, 4 + 2 * x, 4 + 2 * y], fill=INK)
    d.line([(10, 9), (13, 12)], fill=INK)        # the "x"
    d.line([(13, 9), (10, 12)], fill=INK)


def _database(d):
    for top in (2, 6, 10):
        d.ellipse([2, top, 13, top + 4], fill=GOLD, outline=INK)


def _messages(d):
    d.rounded_rectangle([1, 2, 14, 10], radius=2, fill=PAPER, outline=INK)
    d.polygon([(4, 10), (7, 10), (4, 14)], fill=PAPER, outline=INK)
    d.line([(4, 5), (11, 5)], fill=GREY)
    d.line([(4, 7), (9, 7)], fill=GREY)


def _build(d):
    d.rectangle([2, 6, 13, 14], fill=BROWN, outline=INK)
    d.line([(2, 9), (13, 9)], fill=INK)
    d.polygon([(5, 1), (10, 1), (10, 4), (12, 4), (7.5, 7), (3, 4), (5, 4)], fill=GREEN, outline=INK)


def _playtest(d):
    d.polygon([(4, 2), (13, 8), (4, 14)], fill=GREEN, outline=INK)


DRAW = {
    "open_folder": _folder, "open_project": _project, "save": _save,
    "undo": lambda d: _arrow(d, False), "redo": lambda d: _arrow(d, True),
    "layer_lower": lambda d: _layer(d, 2), "layer_upper": lambda d: _layer(d, 0), "layer_event": _event, "layer_walk": _walk,
    "pencil": _pencil, "rectangle": _rectangle, "fill": _fill, "terrain": _terrain, "select": _select, "stamp": _stamp,
    "inspect": _inspect, "zoom_1": lambda d: _zoom(d, 1), "zoom_2": lambda d: _zoom(d, 2),
    "zoom_3": lambda d: _zoom(d, 3), "database": _database, "messages": _messages,
    "build": _build, "playtest": _playtest,
}


def icon(name, scale=1):
    """The named icon at ``scale`` (a whole number) times 16 px."""
    if type(scale) is not int or scale < 1:
        raise ValueError("Icon scale must be a whole number of at least 1")
    image, draw = _canvas()
    DRAW[name](draw)
    if scale > 1:
        image = image.resize((SIZE * scale, SIZE * scale), Image.Resampling.NEAREST)
    return image


def ui_scale(tk_scaling):
    """Whole-number UI factor from Tk's pixels-per-point (1.333 at 96 DPI)."""
    return max(1, int(tk_scaling / (96 / 72) + 0.25))
