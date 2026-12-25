"""The terrain brush: paint grass, water or rock, and get the edges the game's own maps would have there.

Nothing about edges is known beforehand. The brush looks at the maps of the game's files that use the same tile
picture and counts, for two terrains A and B, which tile stands at a place given where A lies around it (up to 3
rows above and below and 2 columns to the sides), and which tiles stand side by side. After a stroke it chooses the
tiles around the painted cells by these counts. What it paints is therefore made of pairs the game has itself, but it
is a proposal: odd corners can need a hand.

A *terrain* is a tile, or a pattern of up to 2 x 2 tiles, that fills areas in the game's maps. Tiles are named by
(tileset, number), so maps that have a tileset in the other slot count too. What hangs over the edge on the layer above
(the leaves of a forest) belongs to it: an edge is a pair of a lower and an upper tile. No Tk here.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .map_records import lowest_layer

WINDOWS = ((2, 3), (1, 3), (1, 2), (1, 1))      # (columns to each side, rows up and down), the most exact one first
WEIGHTS = (8, 4, 2, 1)
REACH_X, REACH_Y = 1, 3                         # an edge is at most this far from the terrain
NEAR, PAD = 3, 3                                # the other terrain lies within this distance
AT_LEAST = 20                                   # 3 x 3 areas a tile must fill to count as a terrain
PATTERN_AT_LEAST = 60
MAPS_AT_LEAST = 4
BELONGS = .6                                    # an edge tile is within reach of the terrain this often, or decoration
STEPS, THING = 2, 5                             # see _between; a thing is known by its other tiles this far around
OFTEN_EDGE = .9                                 # a second or third row belongs to the edge when it is there this often
LEAVES_SHARE = .01                              # leaves are on this part of all edge cells; a lantern is not
LEAVES_BELONG = .4                              # on the upper layer, where single trees have the same leaves


@dataclass(frozen=True)
class Terrain:
    """``pattern`` = the tiles at (0,0), (1,0), (0,1), (1,1); ``tiles`` = these and the sprinkles on them."""
    pattern: tuple
    tiles: frozenset
    count: int


@dataclass(frozen=True)
class Sample:
    """The lowest layer of one of the game's maps and the one above it, as (tileset, tile); None is no tile above."""
    width: int
    height: int
    tiles: tuple
    upper: tuple


def upper_tiles(words, info) -> tuple:
    return tuple(tile if word else None for word, tile in zip(words, words_to_tiles(words, info)))


def words_to_tiles(words, info) -> tuple:
    slots = info["mc_id_slot0"], info["mc_id_slot1"]
    return tuple((slots[word >> 8], word & 255) if word < 512 else (-1, word) for word in words)


def upper_layer(info) -> int | None:
    """The layer above the lowest one, when it has tiles."""
    above = lowest_layer(info) + 1
    return above if above < len(info["layer_flags"]) and info["layer_flags"][above][0] else None


def layer_words(m, layer) -> list:
    start, cells = m.offsets[layer], m.info["w"] * m.info["h"]
    raw = m.source if m.source is m.raw else m.raw
    return [raw[at] | raw[at + 1] << 8 for at in range(start, start + 2 * cells, 2)]


# ---- rows of bits ----------------------------------------------------------------------------------------------------
def _rows(width, height, tiles, chosen) -> list:
    """One number per row: bit x + PAD is on where the tile is one of ``chosen``. The margins repeat the border."""
    rows = []
    for y in range(height):
        bits = 0
        for x, tile in enumerate(tiles[y * width:(y + 1) * width]):
            if tile in chosen:
                bits |= 1 << x + PAD
        if bits >> PAD & 1:
            bits |= (1 << PAD) - 1
        if bits >> PAD + width - 1 & 1:
            bits |= (1 << PAD) - 1 << PAD + width
        rows.append(bits)
    return rows


def _around(rows, dx, dy) -> list:
    wide = []
    for bits in rows:
        for _ in range(dx):
            bits |= bits << 1 | bits >> 1
        wide.append(bits)
    found = []
    for y in range(len(rows)):
        bits = 0
        for row in wide[max(0, y - dy):y + dy + 1]:
            bits |= row
        found.append(bits)
    return found


def _near_rows(rows, above, under) -> list:
    """The cells at most so many rows above or under a cell of ``rows``, and one column beside it."""
    wide = _around(rows, REACH_X, 0)
    found = []
    for y in range(len(wide)):
        bits = 0
        for row in wide[max(0, y - under):y + above + 1]:
            bits |= row
        found.append(bits)
    return found


def _between(one, other) -> list:
    """The cells that touch both terrains, or do so over a few more cells that are neither. The wall of a house
    stands near a road as often as the road's edge does, but it touches only the grass."""
    free = [~(a | b) for a, b in zip(one, other)]
    def touched(rows):
        found = [bits & mask for bits, mask in zip(_around(rows, 1, 1), free)]
        for _step in range(STEPS):
            up, down = [0, *found[:-1]], [*found[1:], 0]
            found = [(bits | bits << 1 | bits >> 1 | a | b) & mask for bits, a, b, mask in zip(found, up, down, free)]
        return found
    return [a & b for a, b in zip(touched(one), touched(other))]


def _key(rows, x, y, window) -> int:
    dx, dy = window
    size, shift, last, key = 2 * dx + 1, x + PAD - dx, len(rows) - 1, 0
    for row in range(y - dy, y + dy + 1):
        key = key << size | rows[min(max(row, 0), last)] >> shift & (1 << size) - 1
    return key


# ---- what the game's maps say -----------------------------------------------------------------------------------------
def find_terrains(samples) -> list[Terrain]:
    """The terrains of some maps, the commonest first."""
    single, double, sprinkles, total = Counter(), Counter(), defaultdict(Counter), Counter()
    for sample in samples:
        w, g = sample.width, sample.tiles
        total.update(g)
        for y in range(sample.height - 2):
            for at in range(y * w, y * w + w - 2):
                middle = g[at + w + 1]
                corners, sides = (g[at], g[at + 2], g[at + 2 * w], g[at + 2 * w + 2]), (g[at + 1], g[at + 2 * w + 1])
                if corners[0] != corners[1] or corners[0] != corners[2] or corners[0] != corners[3] or sides[0] != sides[1] \
                        or g[at + w] != g[at + w + 2]:
                    continue
                if corners[0] == sides[0] == g[at + w]:
                    if middle == corners[0]:
                        single[middle] += 1
                    else:
                        sprinkles[corners[0]][middle] += 1
                else:
                    pattern = corners[0], sides[0], g[at + w], middle
                    x, y_ = at % w & 1, y & 1                   # as it stands at even places
                    turned = tuple(pattern[(i & 1 ^ x) + 2 * (i >> 1 ^ y_)] for i in range(4))
                    double[turned] += 1
    found, used = [], set()
    patterns = Counter({(tile,) * 4: n for tile, n in single.items() if n >= AT_LEAST})
    alike = defaultdict(Counter)                                # the same pattern shifted by one is the same terrain
    for pattern, n in double.items():
        alike[frozenset(pattern)][pattern] += n
    for counts in alike.values():
        if sum(counts.values()) >= PATTERN_AT_LEAST:
            patterns[counts.most_common(1)[0][0]] += sum(counts.values())
    for pattern, n in patterns.most_common():
        if set(pattern) & used or any(sheet < 0 for sheet, _tile in pattern):
            continue
        tiles = set(pattern)
        for tile in pattern:
            tiles |= {other for other, count in sprinkles[tile].items() if count >= .5 * total[other]}
        used |= tiles
        found.append(Terrain(pattern, frozenset(tiles), n))
    return found


class Edges:
    """What stands around terrain ``one`` where it meets terrain ``other``: pairs of a lower and an upper tile."""

    def __init__(self, samples, one: Terrain, other: Terrain):
        self.tables = [defaultdict(Counter) for _ in WINDOWS]
        self.beside, self.below = Counter(), Counter()
        both = []
        for sample in samples:
            here = set(sample.tiles)
            if here & one.tiles and here & other.tiles:
                rows = _rows(sample.width, sample.height, sample.tiles, one.tiles)
                others = _rows(sample.width, sample.height, sample.tiles, other.tiles)
                both.append((sample, rows, _around(rows, REACH_X, REACH_Y), _around(others, NEAR, NEAR), _between(rows, others)))
        self.lower, self.upper = (self._belonging(both, layer) for layer in ("tiles", "upper"))
        self.sure = self._belonging(both, "tiles", True)      # certainly an edge, wherever it stands
        self.lower |= other.tiles
        edges, places = Counter(), Counter()                  # how often there is an edge so many rows above or below
        for sample, rows, reach, near, _touch in both:
            w, h = sample.width, sample.height
            # What does not belong to the edge counts as nothing: a roof above, a barrel (None as the lower tile).
            g = [(lower if lower in self.lower or lower in one.tiles else None, upper if upper in self.upper else None)
                 for lower, upper in zip(sample.tiles, sample.upper)]
            for y in range(h):
                for x in range(w):
                    tile, bit = g[y * w + x], 1 << x + PAD
                    if tile[0] is None or not reach[y] & near[y] & bit:
                        continue
                    if x + 1 < w:
                        self.beside[tile, g[y * w + x + 1]] += 1
                    if y + 1 < h:
                        self.below[tile, g[y * w + x + w]] += 1
                    if not rows[y] & bit:
                        for table, window in zip(self.tables, WINDOWS):
                            table[_key(rows, x, y, window)][tile] += 1
                        for way in (1, -1):
                            row = next((d for d in range(1, REACH_Y + 1) if 0 <= y + way * d < h and rows[y + way * d] & bit), None)
                            if row is not None:
                                places[way * row] += 1
                                edges[way * row] += tile[0] not in other.tiles or tile[1] is not None
                                break
        # A road's edge is one row high, the wall of a cave two or three.
        self.above, self.under = (max([1, *(d for d in range(2, REACH_Y + 1) if edges[way * d] >= OFTEN_EDGE * max(1, places[way * d]))])
                                  for way in (1, -1))
        self.wide, self.high = Counter(), Counter()
        for (tile, _next), n in self.beside.items():
            self.wide[tile] += n
        for (tile, _next), n in self.below.items():
            self.high[tile] += n

    @staticmethod
    def _belonging(both, layer, touching=False) -> set:
        """The tiles of a layer that stand beside the first terrain most of the time, and on more than a few maps.
        ``touching``: that even touch both terrains (``_between``)."""
        total, beside, maps, cells = Counter(), Counter(), Counter(), 0
        for sample, rows, reach, near, between in both:
            if layer == "upper":
                inside = (1 << sample.width) - 1 << PAD
                cells += sum(bin(a & b & ~c & inside).count("1") for a, b, c in zip(reach, near, rows))
            tiles, here = getattr(sample, layer), set()
            total.update(tiles)
            for y in range(sample.height):
                bits = (between if touching else reach)[y] >> PAD
                for x, tile in enumerate(tiles[y * sample.width:(y + 1) * sample.width]):
                    if bits >> x & 1:
                        beside[tile] += 1
                        here.add(tile)
            maps.update(here)
        few = min(MAPS_AT_LEAST, max(1, len(both) // 4))
        often = BELONGS if layer == "tiles" else LEAVES_BELONG
        return {tile for tile, n in beside.items() if tile is not None and n >= max(LEAVES_SHARE * cells, often * total[tile]) and maps[tile] >= few}

    def __bool__(self):
        return bool(self.tables[-1])

    def choices(self, rows, x, y, there) -> Counter:
        """{tile: how well it suits the terrain around}; only tiles of the sheets ``there``."""
        found = Counter()
        for table, window, weight in zip(self.tables, WINDOWS, WEIGHTS):
            counts = table.get(_key(rows, x, y, window))
            if not counts:
                continue
            usable = [(tile, n) for tile, n in counts.items() if tile[0][0] in there and (tile[1] is None or tile[1][0] in there)]
            all_of_them = sum(n for _tile, n in usable)
            for tile, n in usable:
                found[tile] += weight * n / (all_of_them + 4)
        return found


def _best_phase(terrain, tiles, width, height, cells) -> tuple[int, int]:
    """How the pattern lies, from the cells of the terrain around the painted ones."""
    if len(set(terrain.pattern)) == 1:
        return 0, 0
    xs, ys = [x for x, _y in cells], [y for _x, y in cells]
    votes = Counter()
    for y in range(max(0, min(ys) - 6), min(height, max(ys) + 7)):
        for x in range(max(0, min(xs) - 6), min(width, max(xs) + 7)):
            for px in (0, 1):
                for py in (0, 1):
                    votes[px, py] += tiles[y * width + x] == terrain.pattern[(x + px & 1) + 2 * (y + py & 1)]
    return max(votes, key=lambda phase: (votes[phase], phase == (0, 0)))


class TerrainMaker:
    """The terrains of one map, with what the game's own maps say about them. ``samples``: maps with its tilesets."""

    def __init__(self, samples, info):
        self.sheets = [info["mc_id_slot0"], info["mc_id_slot1"]]
        self.samples = samples
        self.terrains = [terrain for terrain in find_terrains(samples) if all(sheet in self.sheets for sheet, _tile in terrain.pattern)]
        self.edges = {}

    def word(self, tile) -> int:
        return 0 if tile is None else self.sheets.index(tile[0]) << 8 | tile[1]

    def edges_of(self, one, other) -> Edges:
        key = one.pattern, other.pattern
        if key not in self.edges:
            self.edges[key] = Edges(self.samples, one, other)
        return self.edges[key]

    def stroke(self, width, height, words, above, terrain, cells) -> dict:
        """{(0 or 1, x, y): word} after ``terrain`` was painted on ``cells``: the cells and the edges around them, on the
        lowest layer (0) and the one above (1). ``above`` = the words of that layer, or None when the map has none.
        Things that are neither terrain nor edge (houses, signs) stay."""
        cells = {(x, y) for x, y in cells if 0 <= x < width and 0 <= y < height}
        if not cells:
            return {}
        info = {"mc_id_slot0": self.sheets[0], "mc_id_slot1": self.sheets[1]}
        lower, upper = words_to_tiles(words, info), upper_tiles(above, info) if above else (None,) * len(words)
        tiles = list(zip(lower, upper))
        px, py = _best_phase(terrain, lower, width, height, cells)
        counts = Counter()                        # the terrain it lies in: the commonest other one, before the stroke
        for y in range(max(0, min(y for _x, y in cells) - 7), min(height, max(y for _x, y in cells) + 8)):
            first = max(0, min(x for x, _y in cells) - 7)
            counts.update(lower[y * width + first:y * width + min(width, max(x for x, _y in cells) + 8)])
        others = sorted((other for other in self.terrains if other is not terrain),
                        key=lambda other: -sum(counts[tile] for tile in other.tiles))
        other = next((other for other in others if any(counts[tile] for tile in other.tiles)), None)
        meets = other is not None and bool(self.edges_of(terrain, other))
        leaves = self.edges_of(terrain, other).upper | self.edges_of(other, terrain).upper if meets else set()
        thirds = frozenset().union(*(one.tiles for one in self.terrains if one is not terrain and one is not other))
        kept = _around(_rows(width, height, lower, thirds), REACH_X, REACH_Y)      # edges of a third terrain stay
        for x, y in cells:
            old, over = tiles[y * width + x]
            tiles[y * width + x] = (old if old in terrain.tiles else terrain.pattern[(x + px & 1) + 2 * (y + py & 1)],
                                    None if over in leaves and not kept[y] >> x + PAD & 1 else over)
        if meets:
            self._fit(width, height, tiles, lower, terrain, other, cells, kept)
        return {(layer, at % width, at // width): self.word(new[layer]) for at, (old, new) in enumerate(zip(zip(lower, upper), tiles))
                if old != new for layer in ((0, 1) if above else (0,)) if old[layer] != new[layer]}

    def _fit(self, width, height, tiles, before, terrain, other, painted, kept) -> None:
        edges, back = self.edges_of(terrain, other), self.edges_of(other, terrain)
        may_change = other.tiles | (edges.lower | back.lower) - terrain.tiles
        leaves = edges.upper | back.upper | {None}
        rows = _rows(width, height, [lower for lower, _upper in tiles], terrain.tiles)
        reach = _near_rows(rows, edges.above, edges.under)
        left = _around(_rows(width, height, [lower for lower, _upper in tiles], other.tiles), REACH_X, REACH_Y)
        px, py = _best_phase(terrain, before, width, height, painted)
        ground = frozenset().union(*(one.tiles for one in self.terrains))
        known, sure = ground | edges.lower | back.lower, edges.sure | back.sure

        def of_a_thing(x, y, far):
            """The wall of a house can stand for an edge in the counts; here its roof gives it away."""
            seen, edge = {(x, y)}, [(x, y)]
            for _step in range(far):
                edge = [(cx, cy) for px, py in edge for cx, cy in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1))
                        if 0 <= cx < width and 0 <= cy < height and (cx, cy) not in seen and not seen.add((cx, cy))
                        and (before[cy * width + cx] not in ground or tiles[cy * width + cx][1] is not None)]
                if any(before[cy * width + cx] not in known or tiles[cy * width + cx][1] not in leaves for cx, cy in edge):
                    return True
            return False
        ox, oy = _best_phase(other, before, width, height, painted)
        choices = {}
        for y in range(max(0, min(y for _x, y in painted) - REACH_Y), min(height, max(y for _x, y in painted) + REACH_Y + 1)):
            for x in range(max(0, min(x for x, _y in painted) - REACH_X - 1), min(width, max(x for x, _y in painted) + REACH_X + 2)):
                old, over = tiles[y * width + x]
                wide = REACH_X + (old not in other.tiles or over is not None)
                if old in terrain.tiles or old not in may_change or over not in leaves or not any(
                        (x + dx, y + dy) in painted for dx in range(-wide, wide + 1) for dy in range(-edges.under, edges.above + 1)):
                    continue
                if kept[y] >> x + PAD & 1 and (old not in other.tiles or over is not None):
                    continue
                if (old not in other.tiles or over is not None) and of_a_thing(x, y, 2 if old in sure and over is None else THING):
                    continue
                if old not in other.tiles and not left[y] >> x + PAD & 1:     # an edge of what is gone now
                    choices[x, y] = Counter({(terrain.pattern[(x + px & 1) + 2 * (y + py & 1)], None): 1})
                    continue
                plain = other.pattern[(x + ox & 1) + 2 * (y + oy & 1)]
                suits = edges.choices(rows, x, y, self.sheets) if reach[y] >> x + PAD & 1 else Counter()
                if not suits:
                    suits = Counter({(old if old in other.tiles else plain, None): 1})
                elif (plain, None) not in suits:
                    for tile in {(tile, None) for tile in other.tiles} & set(suits):    # one plain tile stands for all
                        suits[plain, None] += suits.pop(tile)
                choices[x, y] = suits
        for (x, y), suits in choices.items():
            tiles[y * width + x] = suits.most_common(1)[0][0]
        pair = lambda table, one, two: math.log(table.get((one, two), 0) + .02)
        for _round in range(6):
            changed = False
            for (x, y), suits in choices.items():
                if len(suits) < 2:
                    continue
                at = y * width + x
                def value(tile):
                    found = 2 * math.log(suits[tile]) - math.log(edges.wide[tile] + 1) - math.log(edges.high[tile] + 1)
                    found += pair(edges.beside, tiles[at - 1], tile) if x else 0
                    found += pair(edges.beside, tile, tiles[at + 1]) if x + 1 < width else 0
                    found += pair(edges.below, tiles[at - width], tile) if y else 0
                    return found + (pair(edges.below, tile, tiles[at + width]) if y + 1 < height else 0)
                best = max((tile for tile, _n in suits.most_common(10)), key=value)
                if best != tiles[at]:
                    tiles[at], changed = best, True
            if not changed:
                break


# ---- the maps of the files ----------------------------------------------------------------------------------------------
def maps_with_tiles_of(project, m) -> list:
    """The game's own maps, as the files have them, that share a tileset with ``m``."""
    index = project.__dict__.setdefault("_terrain_index", {})
    if not index:
        for key in project.source_maps:
            info = project.map(key).info if key not in project.edits else _source_info(project, key)
            index[key] = {info["mc_id_slot0"], info["mc_id_slot1"]} - {-1} if any(t for t, _a, _b in info["layer_flags"]) else set()
    mine = {m.info["mc_id_slot0"], m.info["mc_id_slot1"]} - {-1}
    return [_source_map(project, key) for key, sheets in index.items() if sheets & mine]


def samples_for(project, m) -> list[Sample]:
    """The lowest two layers of the game's own maps that have one of the tilesets of ``m``, each only once."""
    seen, found = set(), []
    for source in maps_with_tiles_of(project, m):
        words = tuple(layer_words(source, lowest_layer(source.info)))
        above = upper_layer(source.info)
        over = tuple(layer_words(source, above)) if above is not None else (0,) * len(words)
        same = source.info["mc_id_slot0"], source.info["mc_id_slot1"], source.info["w"], words, over
        if same not in seen:
            seen.add(same)
            found.append(Sample(source.info["w"], source.info["h"], words_to_tiles(words, source.info),
                                upper_tiles(over, source.info)))
    return found


def _source_map(project, key):
    """A map as the files have it, without the project's changes."""
    if key not in project.edits:
        return project.map(key)
    from .comparison import without_edits
    return without_edits(project).map(key)


def _source_info(project, key):
    return _source_map(project, key).info
