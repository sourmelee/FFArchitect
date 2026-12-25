"""Pictures and sounds of the maker's own: an asset pack, one folder with the game's file names.

A file in the pack takes the place of the original with the same name, or adds a look (``mc5_7.png``: tileset 5, look 7)
or a sound (``snd0_90.ogg``: song 90). The pack is a plain folder beside the project, so it can be filled by hand, kept in
one piece and used by several projects. The original files are never touched. A pack makes a project one for FFSeraph.
"""
from __future__ import annotations

import os
import re
import shutil
import struct
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

KINDS = {
    "tileset": ("Tilesets", re.compile(r"mc(\d{1,3})_(\d{1,3})\.png")),
    "character": ("Characters", re.compile(r"fldchr(\d{1,3})_(\d{1,3})\.png")),
    "portrait": ("Characters in menus", re.compile(r"fldchr(\d{1,3})_(\d{1,3})_1\.png")),
    "monster": ("Monsters", re.compile(r"mon(\d{1,3})_(\d{1,3})\.png")),
    "background": ("Battle backgrounds", re.compile(r"btlbg(\d{1,3})_(\d{1,3})\.png")),
    "effect": ("Battle effects", re.compile(r"efcimg(\d{1,3})_(\d{1,3})_(\d{1,3})\.png")),
    "field": ("Field effects", re.compile(r"feimg(\d{1,3})_(\d{1,3})\.png")),
    "window": ("Windows and icons", re.compile(r"(?:sysimg|sys_etc_img)(\d{1,3})_(\d{1,3})\.png")),
    "other": ("Other pictures", re.compile(r"[A-Za-z][A-Za-z_]*\.png")),
    "song": ("Songs", re.compile(r"snd0_(\d{1,3})\.ogg")),
    "jingle": ("Jingles", re.compile(r"snd1_(\d{1,3})\.ogg")),
    "sound": ("Sounds", re.compile(r"snd2_(\d{1,3})\.ogg")),
    "chiptune": ("Chiptune versions", re.compile(r"sndc[01]_(\d{1,3})\.ogg")),
}
SOUNDS = ("song", "jingle", "sound", "chiptune")
MODES = ("1", "L", "LA", "P", "RGB", "RGBA")
SIZE_LIMIT = 64 << 20
MONSTER_SIDE = 512
SAMPLES = 128 << 20                     # what FFSeraph decodes of one song: 24 minutes in stereo at 48 kHz
HOW_TO_OGG = "Save it as Ogg Vorbis (.ogg) first, for example with Audacity."


def kind_of(name: str) -> str | None:
    return next((kind for kind, (_title, pattern) in KINDS.items() if pattern.fullmatch(name)), None)


@dataclass(frozen=True)
class Sound:
    rate: int
    channels: int
    seconds: float
    loop: tuple | None = None           # (start, end) in seconds, from the file's LOOPSTART and LOOPLENGTH


def _packets(data: bytes):
    """The packets of the first stream of an Ogg file."""
    at, packet = 0, b""
    while data[at:at + 4] == b"OggS" and at + 27 <= len(data):
        lacing = data[at + 27:at + 27 + data[at + 26]]
        at += 27 + len(lacing)
        for size in lacing:
            packet += data[at:at + size]
            at += size
            if size < 255:
                yield packet
                packet = b""


def read_sound(path: Path) -> Sound:
    """What FFSeraph needs to know of an Ogg Vorbis file; ValueError in words when it cannot play it."""
    data = Path(path).read_bytes()
    if data[:4] != b"OggS":
        raise ValueError(f"This is not an Ogg file. {HOW_TO_OGG}")
    packets = _packets(data)
    head, comments = next(packets, b""), next(packets, b"")
    if head[:7] != b"\x01vorbis" or len(head) < 16 or comments[:7] != b"\x03vorbis":
        raise ValueError(f"This Ogg file is not Vorbis (perhaps Opus). {HOW_TO_OGG}")
    channels, rate = head[11], int.from_bytes(head[12:16], "little")
    if channels not in (1, 2) or not 8000 <= rate <= 192000:
        raise ValueError("The game plays mono and stereo between 8 and 192 kHz")
    last = data.rfind(b"OggS")
    frames = struct.unpack_from("<q", data, last + 6)[0]
    if frames <= 0 or frames * channels > SAMPLES:
        raise ValueError("The sound is empty" if frames <= 0 else "The sound is too long for the game")
    tags = {}
    try:
        at = 7 + 4 + int.from_bytes(comments[7:11], "little")
        count = int.from_bytes(comments[at:at + 4], "little")
        at += 4
        for _ in range(count):
            size, = struct.unpack_from("<I", comments, at)
            name, _sign, value = comments[at + 4:at + 4 + size].decode("utf-8", "replace").partition("=")
            tags.setdefault(name.upper(), value)
            at += 4 + size
    except struct.error:
        raise ValueError("The comments of this Ogg file are damaged") from None
    start, length = tags.get("LOOPSTART"), tags.get("LOOPLENGTH")
    loop = None
    if start is not None or length is not None:
        if not (start or "").isdigit() or not (length or "").isdigit() or int(length) == 0 or int(start) >= frames:
            raise ValueError("The loop of this song needs both comments, LOOPSTART and LOOPLENGTH, in samples and inside the song")
        loop = int(start) / rate, min(int(start) + int(length), frames) / rate
    return Sound(rate, channels, frames / rate, loop)


def picture_size(path: Path) -> tuple[int, int]:
    """Width and height of a PNG that the game can draw."""
    try:
        with Image.open(path) as image:
            if image.format != "PNG" or image.mode not in MODES:
                raise ValueError("The picture must be a PNG with 8 bits a colour")
            image.load()
            return image.size
    except (UnidentifiedImageError, SyntaxError, OSError) as exc:
        raise ValueError("This is not a PNG picture, or it is damaged") from exc


class OwnAssets:
    """Part of ``project.Project``. ``asset_pack`` is the folder or None."""

    asset_pack: Path | None = None

    # ---- what is there ----------------------------------------------------------------
    def original_like(self, name: str) -> Path | None:
        """The original that ``name`` replaces, or another look of the same thing; None when it is new."""
        kind = kind_of(name)
        if kind is None:
            return None
        for path in (self.source / name, self.source / f"{Path(name).stem}.dat"):
            if path.is_file():
                return path
        if kind in SOUNDS or kind == "other":
            return None
        if kind == "tileset" and self.is_new_tileset(ident := int(name[2:].split("_")[0])):
            return next(iter(sorted(self.source.glob(f"mc{self.tileset_edits[str(ident)]['like']}_*.png"))), None)
        stem = name.split("_")[0] if kind != "effect" else name.rpartition("_")[0]
        pattern = KINDS[kind][1]
        return min((path for path in self.source.glob(f"{stem}_*.png") if pattern.fullmatch(path.name)),
                   key=lambda path: [int(number) for number in re.findall(r"\d+", path.name)], default=None)

    def pack_files(self) -> dict:
        """{name: file} of everything in the pack with a name of the game, sound or not."""
        if self.asset_pack is None or not self.asset_pack.is_dir():
            return {}
        return {path.name: path for path in sorted(self.asset_pack.iterdir()) if path.is_file() and kind_of(path.name)}

    def own_files(self) -> dict:
        """{name: file} of the pack without copies of the originals, which stay the originals."""
        return {name: path for name, path in self.pack_files().items() if not self._same_as_original(name, path)}

    def _same_as_original(self, name, path) -> bool:
        original = self.source / name
        if not original.is_file():
            return False
        now = path.stat()
        cache = self.__dict__.setdefault("_same_files", {})
        key = path, now.st_size, now.st_mtime_ns
        if key not in cache:
            same = now.st_size == original.stat().st_size and path.read_bytes() == original.read_bytes()
            if not same and name.endswith(".png"):
                try:
                    with Image.open(path) as mine, Image.open(original) as theirs:
                        same = mine.size == theirs.size and mine.convert("RGBA").tobytes() == theirs.convert("RGBA").tobytes()
                except (OSError, SyntaxError):
                    same = False
            cache[key] = same
        return cache[key]

    def asset_names(self) -> dict:
        """{name: file} of all pictures and sounds as the project has them."""
        found = {path.name: path for path in self.source.iterdir() if kind_of(path.name) and path.is_file()}
        return found | self.own_files()

    def check_own_file(self, name: str, path: Path) -> None:
        """ValueError in words when the game cannot use ``path`` as ``name``."""
        kind = kind_of(name)
        if kind is None or kind == "other" and not (self.source / name).is_file():
            raise ValueError(f"{name} is not a name of the game's pictures and sounds")
        if Path(path).stat().st_size > SIZE_LIMIT:
            raise ValueError(f"{name} is larger than 64 MB")
        if kind in SOUNDS:
            read_sound(path)
            return
        width, height = picture_size(path)
        like = self.original_like(name)
        if like is None:
            raise ValueError(f"The game has nothing that {name} could be another look of" + (
                ". New tilesets are made in Tools, Tilesets" if kind == "tileset" else ""))
        try:
            size = picture_size(like)
        except ValueError:
            return                      # the original is there in the game's own packing
        if (width, height) == size or kind == "monster" and max(width, height) <= MONSTER_SIDE:
            return
        raise ValueError(f"{name} must have {size[0]} × {size[1]} pixels; yours has {width} × {height}"
                         + (f". Monsters can also have another size, up to {MONSTER_SIDE} × {MONSTER_SIDE}" if kind == "monster" else ""))

    def own_problems(self) -> dict:
        """{name or folder: what is wrong}; empty when the pack can go into a game."""
        pictures = self.pack_files()
        problems = {f"Tileset {ident}": f"Your new tileset has no picture. It is mc{ident}_0.png" for ident, edit in self.tileset_edits.items()
                    if "like" in edit and not any(name.startswith(f"mc{ident}_") for name in pictures)}
        if self.asset_pack is None:
            return problems
        if not self.asset_pack.is_dir():
            return {str(self.asset_pack): "The folder with your pictures and sounds is not there"}
        for name, path in self.own_files().items():
            try:
                self.check_own_file(name, path)
            except (OSError, ValueError) as exc:
                problems[name] = str(exc)
        for path in sorted(self.asset_pack.iterdir()):
            if path.is_file() and not kind_of(path.name) and path.suffix.lower() in (".png", ".ogg", ".wav", ".mp3", ".bmp", ".jpg"):
                problems[path.name] = "The game has no picture or sound with this name"
        return problems

    # ---- changes ------------------------------------------------------------------------
    def set_asset_pack(self, folder: Path | None) -> None:
        if folder is not None:
            folder = Path(folder).resolve()
            if folder == self.source or self.source in folder.parents or folder in self.source.parents:
                raise ValueError("Choose a folder outside the original asset folder")
        self.asset_pack = folder

    def put_own_file(self, name: str, path: Path) -> Path:
        """Copy a picture or sound into the pack under the game's name."""
        if self.asset_pack is None:
            raise ValueError("The project has no folder for your pictures and sounds yet")
        self.check_own_file(name, path)
        self.asset_pack.mkdir(parents=True, exist_ok=True)
        target = self.asset_pack / name
        if Path(path).resolve() != target.resolve():
            temporary = target.with_name(f".{name}.tmp")
            shutil.copyfile(path, temporary)
            os.replace(temporary, target)
        return target

    def take_own_file(self, name: str) -> None:
        """Take a file out of the pack; the original is back."""
        if kind_of(name) is None or self.asset_pack is None:
            raise ValueError(f"{name} is not in the pack")
        (self.asset_pack / name).unlink()

    def next_look(self, name: str) -> str:
        """The name for one more look of a tileset, character, monster or background, or for one more sound."""
        kind = kind_of(name)
        numbers = [int(number) for number in re.findall(r"\d+", Path(name).stem)]
        taken = set(self.asset_names()) | set(self.pack_files())
        if kind in ("song", "jingle", "sound"):
            stem = name.rpartition("_")[0]
            made = (f"{stem}_{number}.ogg" for number in range(1, 256))
        elif kind in ("tileset", "character", "monster", "background"):
            stem = name.split("_")[0]
            made = (f"{stem}_{look}.png" for look in range(numbers[1] + 1, 256))
        else:
            raise ValueError("Only tilesets, characters, monsters, backgrounds and sounds can get one more")
        found = next((one for one in made if one not in taken), None)
        if found is None:
            raise ValueError("There is no number left for one more")
        return found

    # ---- builds -------------------------------------------------------------------------
    def hidden_by(self, own) -> list:
        """Originals that must not lie beside the own files: the same picture in the game's packing, which the game
        would take first, and the chiptune version of a song that is another song now."""
        names = [f"{Path(name).stem}.dat" for name in own]
        names += [f"sndc{name[3:]}" for name in own if kind_of(name) in ("song", "jingle") and f"sndc{name[3:]}" not in own]
        return [name for name in names if (self.source / name).is_file()]

    def write_own_files(self, folder: Path) -> list:
        """Put the pack into a built folder, a copy of the source; returns the names that are other there now."""
        if problems := self.own_problems():
            name, text = next(iter(problems.items()))
            raise ValueError(f"{name}: {text}" + (f" (and {len(problems) - 1} more files)" if len(problems) > 1 else ""))
        own = self.own_files()
        for name in self.hidden_by(own):
            (folder / name).unlink(missing_ok=True)
        for name, path in own.items():
            shutil.copyfile(path, folder / name)
        return sorted({*own, *self.hidden_by(own)})


# ---- empty templates ------------------------------------------------------------------------
TILE = 32                               # pixels of a tile in the game's tilesets
BLOCK = 4                               # pixels per cell when figures of a sheet are looked for


def figures(image: Image.Image) -> list:
    """Boxes (left, top, right, bottom) around the separate figures of a sheet."""
    alpha = image.convert("RGBA").getchannel("A").point(lambda value: 255 if value else 0)
    small = alpha.resize((max(1, image.width // BLOCK), max(1, image.height // BLOCK)), Image.Resampling.BOX)
    filled = {(x, y) for y in range(small.height) for x in range(small.width) if small.getpixel((x, y))}
    boxes = []
    while filled:
        start = filled.pop()
        around, left, top, right, bottom = [start], *start, *start
        while around:
            x, y = around.pop()
            left, top, right, bottom = min(left, x), min(top, y), max(right, x), max(bottom, y)
            for near in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if near in filled:
                    filled.remove(near)
                    around.append(near)
        boxes.append((left * BLOCK, top * BLOCK, (right + 1) * BLOCK, (bottom + 1) * BLOCK))
    return sorted(boxes, key=lambda box: (box[1], box[0]))


def character_parts(project, graphics, context, model: int) -> list:
    """Boxes of the parts that the game cuts out of a character sheet: from the movements that events, jobs, characters
    and monsters use with it."""
    from .event_ir import decode_event_map
    field, battle = set(), set()
    for key in project.source_maps:
        for event in decode_event_map(project.map(key).source).events:
            header = event.header
            if header[7] == 0 and int.from_bytes(header[0x2b:0x2d], "big") == model:
                field.add(header[0x28])
    try:
        for row in context.rows("jobs"):
            battle |= {row.body[2 + 2 * who] for who in (0, 1) if len(row.body) > 4 and row.body[1 + 2 * who] == model}
        for row in context.rows("monsters"):
            if row.fields["model_id"] == 512 + model and row.fields["model_sub"] > 0:
                battle.add(row.fields["model_sub"] - 1)
    except (OSError, ValueError, KeyError, IndexError):
        pass
    boxes = set()
    for read, numbers in ((lambda number: graphics.record("field_anm.dat", number), field), (graphics.battle_record, battle)):
        for number in numbers:
            try:
                boxes |= {(x, y, x + w, y + h) for texture, x, y, w, h in read(number).sprites if texture == 0 and w > 0 and h > 0}
            except ValueError:
                continue
    return sorted(boxes, key=lambda box: (box[1], box[0]))


def template(original: Image.Image, kind: str, parts=()) -> Image.Image:
    """An empty picture of the size the game needs, with lines where things go and nothing of the original."""
    from PIL import ImageDraw, ImageFont
    made = Image.new("RGBA", original.size, (0, 0, 0, 0))
    draw, line, faint = ImageDraw.Draw(made), (255, 0, 160, 255), (0, 160, 255, 255)
    if kind == "tileset":
        font = ImageFont.load_default()
        draw.fontmode = "1"
        for number in range((original.width // TILE) * (original.height // TILE)):
            x, y = number % (original.width // TILE) * TILE, number // (original.width // TILE) * TILE
            draw.rectangle((x, y, x + TILE - 1, y + TILE - 1), outline=faint)
            draw.text((x + 4, y + 3), str(number), fill=line, font=font)
        return made
    if parts or original.getchannel("A").getextrema()[0] == 0:
        for left, top, right, bottom in parts or figures(original):
            draw.rectangle((left, top, right - 1, bottom - 1), outline=faint)
    draw.rectangle((0, 0, original.width - 1, original.height - 1), outline=line)
    return made
