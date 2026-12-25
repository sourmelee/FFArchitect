"""Marks as the game's own maps have them: blocked behind a well, in front of a sign, and so on.

Things on the upper layer (signs, roofs, trees, furniture) say nothing about walking by themselves. The game's maps mark
the ground around them. For every cell under or right below such a thing this looks up what the game's maps with the same
tileset have there, for the same tiles, and proposes it when most of them agree.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from .map_records import lowest_layer
from .terrain_brush import layer_words, maps_with_tiles_of, upper_layer, upper_tiles, words_to_tiles
from .tile_marks import BY_VALUE, plane_offsets

AT_LEAST, MOST = 2, .6                 # so many places in the game, and this part of them agrees


def _cells(lower, upper, width):
    """(place, the exact surroundings, only what is above) for the cells that something of the upper layer touches."""
    for at, ground in enumerate(lower):
        here, over = upper[at], upper[at - width] if at >= width else None
        if here is not None or over is not None:
            yield at, (ground, here, over), (here, over)


def learn(project, m) -> tuple[dict, dict]:
    """How the game's maps mark the surroundings: {(ground, here, above): Counter of marks}, and without the ground."""
    exact, loose, seen = defaultdict(Counter), defaultdict(Counter), set()
    for source in maps_with_tiles_of(project, m):
        info = source.info
        layer, above = lowest_layer(info), upper_layer(info)
        plane = plane_offsets(info)[layer]
        if plane is None or above is None or info["overhead_threshold"] > layer:
            continue
        words, over = layer_words(source, layer), layer_words(source, above)
        marks = source.source[plane:plane + len(words)]
        same = info["mc_id_slot0"], info["mc_id_slot1"], tuple(words), tuple(over), marks
        if same in seen:
            continue
        seen.add(same)
        for at, near, thing in _cells(words_to_tiles(words, info), upper_tiles(over, info), info["w"]):
            exact[near][marks[at]] += 1
            loose[thing][marks[at]] += 1
    return exact, loose


def advice(project, m) -> list[tuple[int, int, int]]:
    """(x, y, mark) for the unmarked cells of the lowest layer that the game's maps mark most of the time."""
    info = m.info
    layer, above = lowest_layer(info), upper_layer(info)
    if above is None:
        return []
    exact, loose = learn(project, m)
    snapshot, width = project.tile_snapshot(m), info["w"]
    rows = [[snapshot.tile(one, at % width, at // width) for at in range(width * info["h"])] for one in (layer, above)]
    found = []
    for at, near, thing in _cells(words_to_tiles(rows[0], info), upper_tiles(rows[1], info), width):
        x, y = at % width, at // width
        if project.mark(m, layer, x, y):
            continue
        for counts in (exact.get(near), loose.get(thing)):
            if counts and sum(counts.values()) >= AT_LEAST:
                value, n = counts.most_common(1)[0]
                if value and value in BY_VALUE and n >= MOST * sum(counts.values()):
                    found.append((x, y, value))
                break
    return found
