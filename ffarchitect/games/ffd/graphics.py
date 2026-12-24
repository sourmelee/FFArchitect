"""Read-only representative graphics from the user's Android assets."""
from __future__ import annotations

import struct

from PIL import Image
from ffd.effects.archive import AnmRecord
from ffd.menus.draw import ICONTBL, NO_ICON_TYPE
from ffd.ports.battle_ui import SysAnm


class Graphics:
    def __init__(self, assets):
        self.assets = assets
        self.archives = {}
        self.records = {}

    def record(self, filename, index):
        key = filename, index
        if key in self.records:
            return self.records[key]
        if filename not in self.archives:
            raw = self.assets.get(filename)
            if not raw:
                raise ValueError(f"{filename} is missing")
            try:
                count = struct.unpack_from("<i", raw)[0]
                if not 0 <= count <= 1024 or len(raw) < 4 * (count + 2):
                    raise ValueError("invalid animation table length")
                offsets = struct.unpack_from(f"<{count + 1}i", raw, 4)
                if (offsets[0] < 4 * (count + 2) or offsets[-1] > len(raw)
                        or any(a > b for a, b in zip(offsets, offsets[1:]))):
                    raise ValueError("invalid animation offsets")
                self.archives[filename] = SysAnm(raw)
            except (struct.error, ValueError, OverflowError) as exc:
                raise ValueError(f"{filename} could not be decoded: {exc}") from exc
        if not 0 <= index < len(self.archives[filename].records):
            raise ValueError(f"{filename} animation {index} is unavailable")
        try:
            record = self.archives[filename].record(index)
        except (IndexError, struct.error, ValueError) as exc:
            raise ValueError(f"{filename} animation {index} is unavailable: {exc}") from exc
        self.records[key] = record
        return record

    def image(self, stem):
        image = self.assets.image(stem)
        if image is None:
            raise ValueError(f"Image {stem}.dat/.png is missing or invalid")
        return image

    def character_sheet(self, model, palette):
        stem = f"fldchr{model}_{palette}"
        image = self.assets.image(stem)
        if image is None and palette != 0:
            stem = f"fldchr{model}_0"
            image = self.assets.image(stem)
        if image is None:
            raise ValueError(f"Image {stem}.dat/.png is missing or invalid")
        return image, stem

    def battle_record(self, index):
        key = "btlanm_sp.dat", index
        if key in self.records:
            return self.records[key]
        raw = self.assets.get("btlanm_sp.dat")
        if not raw:
            raise ValueError("btlanm_sp.dat is missing")
        try:
            banks = struct.unpack_from("<i", raw)[0]
            if not 1 <= banks <= 1024 or len(raw) < 4 * (banks + 2):
                raise ValueError("invalid bank table length")
            offsets = struct.unpack_from(f"<{banks + 1}i", raw, 4)
            if (offsets[0] < 4 * (banks + 2) or offsets[-1] > len(raw)
                    or any(a > b for a, b in zip(offsets, offsets[1:]))):
                raise ValueError("invalid bank offsets")
            bank, end = offsets[:2]
            if bank + 4 > end:
                raise ValueError("truncated bank")
            count = struct.unpack_from("<i", raw, bank)[0]
            if not 0 <= count <= 4096 or bank + 4 * (count + 2) > end:
                raise ValueError("invalid record table length")
            entries = struct.unpack_from(f"<{count + 1}i", raw, bank + 4)
            if (entries[-1] > end - bank or entries[-1] < 4 * (count + 2)
                    or any(x < 4 * (count + 2) or x >= entries[-1] for x in entries[:-1])):
                raise ValueError("invalid record offsets")
            if not 0 <= index < count:
                raise ValueError(f"animation {index} is unavailable")
            start = entries[index]
            stop = min((x for x in entries if x > start), default=entries[-1])
            data = raw[bank + start:bank + stop]
            sections = struct.unpack_from("<6i", data)
            if (sections[0] < 24 or sections[-1] > len(data)
                    or any(a > b for a, b in zip(sections, sections[1:]))):
                raise ValueError("invalid animation sections")
            record = AnmRecord.parse(data, 0, len(data))
        except (struct.error, IndexError, ValueError, OverflowError) as exc:
            raise ValueError(f"btlanm_sp.dat could not be decoded: {exc}") from exc
        self.records[key] = record
        return record

    def front_sequence(self):
        raw = self.assets.get("boot_data.dat")
        if not raw:
            raise ValueError("boot_data.dat is missing")
        try:
            start, end = struct.unpack_from("<II", raw, 0x38)
            if start > end or end > len(raw) or end - start < 11:
                raise ValueError("invalid field animation type table")
            if int.from_bytes(raw[start:start + 2], "big") < 1:
                raise ValueError("no field animation type 0")
            return 1 + raw[start + 8]
        except (struct.error, IndexError, ValueError) as exc:
            raise ValueError(f"Front-facing animation unavailable: {exc}") from exc

    def item(self, row):
        kind = row.fields.get("item_type")
        if not isinstance(kind, int) or kind < 0 or kind >= len(ICONTBL) or kind == NO_ICON_TYPE:
            raise ValueError("This item type has no supported icon")
        record = self.record("sysanm.dat", 0)
        sprite = ICONTBL[kind]
        if sprite >= len(record.sprites):
            raise ValueError(f"Item icon {sprite} is not in sysanm.dat")
        texture, x, y, w, h = record.sprites[sprite]
        if not 0 <= texture < len(record.bindings):
            raise ValueError(f"Item icon uses unsupported system texture {texture}")
        bank, sheet = record.bindings[texture]
        if bank != 0 or sheet not in (0, 1, 2, 3):
            raise ValueError(f"Item icon uses unsupported system image binding {bank}:{sheet}")
        return self.crop(self.image(f"sysimg{sheet}_0"), x, y, w, h), f"Item type icon ({kind})"

    @staticmethod
    def crop(image, x, y, w, h):
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > image.width or y + h > image.height:
            raise ValueError("Graphic rectangle is outside its image")
        return image.crop((x, y, x + w, y + h))

    def frame(self, sheet, record, sequences):
        for n in sequences:
            if not 0 <= n < len(record.anims):
                continue
            count, first, _, _ = record.anims[n]
            if count <= 0 or not 0 <= first < len(record.keys):
                continue
            _, part_count, part_index = record.keys[first]
            if part_count <= 0 or part_index < 0 or part_index + part_count > len(record.parts):
                continue
            pieces = []
            for part in record.parts[part_index:part_index + part_count]:
                sprite, dx, dy, _, _, orient, color, rotation = part
                if not 0 <= sprite < len(record.sprites):
                    raise ValueError("Animation references a missing sprite")
                tex, x, y, w, h = record.sprites[sprite]
                if tex != 0 or orient not in (0, 1, 2, 3) or rotation != 0 or color != b"\xff" * 4:
                    raise ValueError("Animation uses unsupported textures or transforms")
                image = self.crop(sheet, x, y, w, h).convert("RGBA")
                if orient & 1:
                    image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if orient & 2:
                    image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                pieces.append((dx, dy, image))
            x0 = min(p[0] for p in pieces)
            y0 = min(p[1] for p in pieces)
            x1 = max(x + image.width for x, y, image in pieces)
            y1 = max(y + image.height for x, y, image in pieces)
            if x1 - x0 > 2048 or y1 - y0 > 2048:
                raise ValueError("Animation frame is too large to preview")
            out = Image.new("RGBA", (x1 - x0, y1 - y0))
            for x, y, image in pieces:
                out.alpha_composite(image, (x - x0, y - y0))
            # Keep the native top-left offset relative to the animation origin.
            # Cropping removes this geometry, so it must travel with the preview.
            out.info["ffarchitect_frame_origin"] = (x0, y0)
            return out, n
        raise ValueError("Animation has no drawable frames")

    def character(self, model, palette, animation, sequence, fallback=True):
        if not (0 <= model < 32768 and 0 <= palette <= 255):
            raise ValueError("Character image ID is not supported")
        sheet, stem = self.character_sheet(model, palette)
        archive_name = "field_anm.dat"
        try:
            record = self.record(archive_name, animation)
            order = [sequence]
            if fallback:
                order += [i for i in range(len(record.anims)) if i != sequence]
            out, n = self.frame(sheet, record, order)
            return out, f"Representative frame: {stem}, animation {animation}:{n}"
        except ValueError as exc:
            return sheet, f"Sprite sheet: {stem} ({exc})"

    def event(self, event):
        if event["type"] != 0:
            raise ValueError("Not a character event; graphics may be map tiles or script effects")
        h = event["header"]
        return self.character(event["chara_img"], event["chara_var"], h[40], h[41])

    def battle_monster(self, row):
        """(picture, dx, dy) of a monster as a battle shows it, from the position its formation gives.

        ``SetBtlEnemyParam`` (FFSeraph docs/BATTLE_PRESENTATION.md, ARM): the position is the top left corner
        of the picture; an animated monster stands in the middle of a 32 x 48 box there.
        """
        model, variant, animation = (row.fields[name] for name in ("model_id", "model_variant", "model_sub"))
        if model >= 512:
            sheet, _stem = self.character_sheet(model - 512, variant)
        else:
            sheet = self.image(f"mon{model}_{variant}")
        if animation <= 0:
            return sheet, 0, 0
        image, _n = self.frame(sheet, self.battle_record(animation - 1), [0])
        x, y = image.info["ffarchitect_frame_origin"]
        return image, 16 + x, 24 + y

    def database(self, key, row, character=None):
        if key == "items":
            return self.item(row)
        if key == "characters":
            return self.character(row["f186"], row["f187"], row["f188"], self.front_sequence(), fallback=False)
        if key == "monsters":
            model, variant = row.fields["model_id"], row.fields["model_variant"]
            if model >= 512:
                image, stem = self.character_sheet(model - 512, variant)
            else:
                stem = f"mon{model}_{variant}"
                image = self.image(stem)
            return image, f"Battle image sheet: {stem}"
        if key == "jobs":
            if character is None:
                raise ValueError("Choose a character for the job preview")
            variant = character["f173"]
            if variant not in (0, 1) or len(row.body) < 5:
                raise ValueError("Character job-model variant or job graphics data is unsupported")
            model, animation = row.body[1 + 2 * variant], row.body[2 + 2 * variant]
            palette = character["f190"]
            if not model:
                model, palette, animation = character["f186"], character["f187"], character["f189"]
            sheet, stem = self.character_sheet(model, palette)
            image, _ = self.frame(sheet, self.battle_record(animation), [0])
            return image, f"Side idle: {stem}, battle animation {animation}:0"
        raise ValueError("No graphic mapping is available for this category")


def event_frame_geometry(image, header, tile_px):
    """Position a cropped animation in map pixels, preserving its native origin.

    Initial actor pixel coordinates are (rect origin + spawn offset)*32+16;
    DrawChara adds 16 to Y, then draws each part at its own signed offset.
    The event rectangle is a trigger/movement area, not the sprite bounds.
    This is a representative static frame, not the script-driven live pose.
    """
    dx, dy = image.info["ffarchitect_frame_origin"]
    scale = tile_px / 32
    origin_x = (header[2] + header[0x39]) * 32 + 16
    origin_y = (header[3] + header[0x3a]) * 32 + 32
    left = round((origin_x + dx) * scale)
    top = round((origin_y + dy) * scale)
    right = round((origin_x + dx + image.width) * scale)
    bottom = round((origin_y + dy + image.height) * scale)
    return (left, top), (max(1, right - left), max(1, bottom - top))


def integer_scale(image, width, height, upscale=True):
    """Largest whole-number factor at which ``image`` fits the box (minimum 1)."""
    if width < 1 or height < 1 or image.width < 1 or image.height < 1:
        raise ValueError("Invalid preview dimensions")
    if not upscale:
        return 1
    return max(1, min(width // image.width, height // image.height))


def fit_image(image, width, height, upscale=True, anchor="nw"):
    """Present pixel art at an integer nearest-neighbour scale only.

    Never resamples by a fractional ratio. Images that fit are enlarged by
    the largest whole factor (when ``upscale``); images larger than the box
    stay at 1x and are clipped to it from the top-left (``anchor="nw"``,
    keeping the first sheet frame visible) or the centre (``"center"``).
    ``info["ffarchitect_scale"]`` and ``info["ffarchitect_clipped"]`` on the
    result let callers report what is shown.
    """
    if anchor not in ("nw", "center"):
        raise ValueError("Invalid preview anchor")
    factor = integer_scale(image, width, height, upscale)
    result = image
    if factor > 1:
        result = image.resize((image.width * factor, image.height * factor), Image.Resampling.NEAREST)
    clipped = result.width > width or result.height > height
    if clipped:
        w, h = min(width, result.width), min(height, result.height)
        left = (result.width - w) // 2 if anchor == "center" else 0
        top = (result.height - h) // 2 if anchor == "center" else 0
        result = result.crop((left, top, left + w, top + h))
    elif result is image:
        result = image.copy()
    result.info["ffarchitect_scale"] = factor
    result.info["ffarchitect_clipped"] = clipped
    return result
