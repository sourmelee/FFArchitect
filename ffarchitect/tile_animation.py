"""Read-only animated chip preview using FFOracle's native metadata and clock."""
from __future__ import annotations

from dataclasses import dataclass
from time import monotonic
from PIL import Image
from ffd.field.chips import ChipWorld, load_chip_attribute, current_frame, CONST_SPEED

MAX_ANIMATED_CELLS = 32768


@dataclass(frozen=True)
class Animation:
    record: tuple
    delay: int

    @property
    def base(self):
        return self.record[0]

    @property
    def count(self):
        return self.record[5]

    @property
    def mode(self):
        return ("loop", "ping-pong", "fixed", "fixed")[self.record[4]]


def decode_animations(assets, info, sheets):
    """Validate section/atlas boundaries before using the pinned Oracle decoder."""
    capk, constants = assets.get("capk.dat"), assets.get("field_constant.dat")
    if not capk or not constants:
        return {}, ["capk.dat or field_constant.dat missing"]
    if len(capk) < 8 or len(constants) < CONST_SPEED + 8:
        return {}, ["Truncated chip metadata or field constants"]
    count = int.from_bytes(capk[:4], "little")
    if not 1 <= count <= 4096 or 4*(count+2) > len(capk):
        return {}, ["Invalid chip section table"]
    world = ChipWorld(1, 1, [], const=constants)
    animations, issues = {}, []
    for slot in (0, 1):
        mc = info[f"mc_id_slot{slot}"]
        if mc < 0:
            continue
        if mc >= count or sheets.get(slot) is None:
            issues.append(f"Slot {slot}: missing chip section or sheet")
            continue
        off = int.from_bytes(capk[4+4*mc:8+4*mc], "little")
        end = int.from_bytes(capk[8+4*mc:12+4*mc], "little")
        if not 4*(count+2) <= off < end <= len(capk) or off+2 > end:
            issues.append(f"Slot {slot}: invalid chip section offsets")
            continue
        n = int.from_bytes(capk[off:off+2], "big")
        if not 0 <= n <= 256 or off+2+7*n+2 > end:
            issues.append(f"Slot {slot}: truncated or oversized chip section")
            continue
        load_chip_attribute(world, capk, slot, mc)
        image, size = sheets[slot]
        capacity = (image.width//size)*(image.height//size)
        for record in world.records[slot][:n]:
            if record[3] != 1 or record[0] == 0:
                continue
            base, frames, mode = record[0], record[5], record[4]
            needed = frames if mode in (0,1) else 1
            if (frames < 1 or (mode == 1 and frames < 2) or (base & 255)+needed > min(256, capacity)
                    or record[10]):
                issues.append(f"Slot {slot}, tile {base & 255}: unsupported animation bounds/palette")
                continue
            animations[base] = Animation(tuple(record), constants[CONST_SPEED+record[6]])
    return animations, issues


def frame_words(animations, tick):
    # Use the same verified current_frame model as FFOracle. Only positive
    # editor ticks are sampled; the game counter is not simulated.
    constants = bytearray(CONST_SPEED+8)
    world = ChipWorld(1,1,[],frame=int(tick)&0x7fffffff)
    result = {}
    for base, anim in animations.items():
        constants[CONST_SPEED+anim.record[6]] = anim.delay
        world.const = constants
        result[base] = current_frame(world, anim.record)
    return result


class TileAnimationPreview:
    def __init__(self, app):
        self.app = app
        self.animations = {}
        self.issues = []
        self.cells = {}
        self.pending = None
        self.started = monotonic()
        self.previous = {}
        self.blocked = False

    def stop(self):
        if self.pending is not None:
            self.app.after_cancel(self.pending)
            self.pending = None
        self.cells.clear()
        self.previous = {}

    def prepare(self):
        self.stop()
        a = self.app
        try:
            self.animations, self.issues = decode_animations(a.assets,a.current.info,a.render_sheets)
        except (OSError, ValueError, IndexError, KeyError) as exc:
            self.animations, self.issues = {}, [str(exc)]
        self.blocked = False
        self.started = monotonic()
        if not a.animate_tiles.get() or not self.animations:
            self.update_note()
            return
        w,h = a.current.info["w"],a.current.info["h"]
        for y in range(h):
            for x in range(w):
                self.update_cell(x,y)
                if self.blocked:
                    break
            if self.blocked:
                break
        self.update_note()
        self.schedule()

    def update_note(self):
        note = f"{len(self.animations)} animated base tiles"
        if self.issues:
            note += f" · {len(self.issues)} metadata warnings"
        if self.blocked:
            note += " · preview size limit reached"
        elif not self.app.animate_tiles.get():
            note += " · preview off"
        else:
            note += f" · {len(self.cells)} visible-layer animated cells"
        self.app.animation_note.set(note)

    def update_cell(self,x,y):
        if self.blocked or not self.app.animate_tiles.get() or not self.animations:
            return
        a = self.app
        words = tuple(a.project.effective_tile(a.current,layer,x,y)
                      for layer,off in enumerate(a.current.offsets)
                      if off is not None and a.layer_visible(layer))
        if any(word in self.animations for word in words):
            self.cells[x,y] = words
        else:
            self.cells.pop((x,y),None)
        if len(self.cells)>MAX_ANIMATED_CELLS:
            self.cells.clear()
            self.blocked=True

    def schedule(self):
        if self.pending is None and self.cells and not self.blocked and self.app.animate_tiles.get():
            self.pending = self.app.after(100,self.tick)

    def tick(self):
        self.pending=None
        a=self.app
        if not a.current or not a.animate_tiles.get() or self.blocked or not self.cells:
            return
        try:
            # Preview runs on an approximate 30 field ticks/s, sampled at
            # 10 Hz. Native delay values are retained; not a runtime replay.
            if a.winfo_viewable():
                frames=frame_words(self.animations,int((monotonic()-self.started)*30))
                if frames!=self.previous:
                    out=a.map_image.copy()
                    px=a.tile_px
                    composites={}
                    for (x,y),words in self.cells.items():
                        # Composite every visible layer so static overlays
                        # continue to cover the animated tile beneath them.
                        # Rebuild from the static image each sampled frame;
                        # cache repeated layer stacks rather than recrop.
                        resolved=tuple(frames.get(w,w) for w in words)
                        if resolved not in composites:
                            tile=Image.new("RGBA",(px,px),(0,0,0,255))
                            for word in resolved:
                                if not word:
                                    continue
                                if word not in a.tile_cache:
                                    atlas,size=a.render_sheets[word>>8]
                                    n=word&255
                                    cols=atlas.width//size
                                    sx,sy=n%cols*size,n//cols*size
                                    a.tile_cache[word]=atlas.crop((sx,sy,sx+size,sy+size)).resize((px,px),Image.Resampling.NEAREST)
                                tile.alpha_composite(a.tile_cache[word])
                            composites[resolved]=tile
                        out.paste(composites[resolved],(x*px,y*px))
                    a.map_photo.paste(out)
                    self.previous=frames
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.issues.append(str(exc))
            self.blocked=True
            a.map_photo.paste(a.map_image)
            self.update_note()
        self.schedule()
