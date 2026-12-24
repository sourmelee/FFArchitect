"""Read-only animated chip preview using FFOracle's native metadata and clock."""
from __future__ import annotations

from dataclasses import dataclass
from time import monotonic
from PIL import Image
import tkinter as tk
from ...core.map_render import chunk_key, chunk_bounds
from ffd.field.chips import ChipWorld, current_frame, CONST_SPEED
from .chip_properties import chip_records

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
    if len(constants) < CONST_SPEED + 8:
        return {}, ["Truncated field constants"]
    animations, issues = {}, []
    for slot in (0, 1):
        mc = info[f"mc_id_slot{slot}"]
        if mc < 0:
            continue
        if sheets.get(slot) is None:
            issues.append(f"Slot {slot}: missing sheet")
            continue
        try:
            records = chip_records(capk, mc, slot)
        except ValueError as exc:
            issues.append(f"Slot {slot}: {exc}")
            continue
        image, size = sheets[slot]
        capacity = (image.width//size)*(image.height//size)
        for record in records:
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
        self.chunks = {}
        self.dirty = set()
        self.pending = None
        self.started = monotonic()
        self.previous = {}
        self.blocked = False
        self.block_reason = ""

    def stop(self):
        if self.pending is not None:
            self.app.after_cancel(self.pending)
            self.pending = None
        self.cells.clear()
        self.chunks.clear()
        self.dirty.clear()
        self.previous = {}

    def prepare(self, snapshot=None):
        self.stop()
        a = self.app
        try:
            self.animations, self.issues = decode_animations(a.assets,a.current.info,a.render_sheets)
        except (OSError, ValueError, IndexError, KeyError) as exc:
            self.animations, self.issues = {}, [str(exc)]
        self.blocked = False
        self.block_reason = ""
        self.started = monotonic()
        if not a.animate_tiles.get() or not self.animations:
            self.update_note()
            return
        snapshot = snapshot if snapshot is not None else a.project.tile_snapshot(a.current)
        w,h = snapshot.width,snapshot.height
        for y in range(h):
            for x in range(w):
                self.update_cell(x,y,snapshot)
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
            note += " · " + self.block_reason
        elif not self.app.animate_tiles.get():
            note += " · preview off"
        else:
            note += f" · {len(self.cells)} visible-layer animated cells"
        self.app.animation_note.set(note)

    def update_cell(self,x,y,snapshot=None):
        if self.blocked or not self.app.animate_tiles.get() or not self.animations:
            return
        a = self.app
        snapshot = snapshot if snapshot is not None else a.project.tile_snapshot(a.current)
        words = tuple(snapshot.tile(layer,x,y)
                      for layer,off in enumerate(a.current.offsets)
                      if off is not None and a.layer_visible(layer))
        pos=(x,y)
        chunk=chunk_key(x,y)
        if any(word in self.animations for word in words):
            self.cells[pos] = words
            self.chunks.setdefault(chunk,set()).add(pos)
            self.dirty.add(pos)
        elif pos in self.cells:
            self.cells.pop(pos)
            self.chunks[chunk].discard(pos)
            if not self.chunks[chunk]:
                del self.chunks[chunk]
            self.dirty.discard(pos)
        if len(self.cells)>MAX_ANIMATED_CELLS:
            self.cells.clear()
            self.chunks.clear()
            self.dirty.clear()
            self.blocked=True
            self.block_reason="preview size limit reached"

    def schedule(self):
        if self.pending is None and self.cells and not self.blocked and self.app.animate_tiles.get():
            self.pending = self.app.after(33,self.tick)

    def tick(self):
        self.pending=None
        a=self.app
        if not a.current or not a.animate_tiles.get() or self.blocked or not self.cells:
            return
        try:
            # Sample approximately every native editor tick; late UI
            # callbacks may still skip frames. This is not a runtime replay.
            if a.winfo_viewable():
                frames=frame_words(self.animations,int((monotonic()-self.started)*30))
                changed={word for word,frame in frames.items()
                         if frame!=self.previous.get(word,word)}
                dirty_chunks={chunk_key(*pos) for pos in self.dirty}
                if changed:
                    dirty_chunks.update(chunk_key(*pos) for pos,words in self.cells.items()
                                        if any(word in changed for word in words))
                px=a.tile_px
                w,h=a.current.info["w"],a.current.info["h"]
                composites={}
                for chunk in sorted(dirty_chunks):
                    if chunk not in self.chunks:
                        continue
                    x0,y0,x1,y1=chunk_bounds(chunk,w,h)
                    base=a.surface.base(chunk)
                    if base is None:
                        continue    # not on screen; shown static until realized
                    out=base.copy()
                    for x,y in self.chunks[chunk]:
                        resolved=tuple(frames.get(word,word) for word in self.cells[x,y])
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
                        out.paste(composites[resolved],((x-x0)*px,(y-y0)*px))
                    a.surface.upload(chunk,out)
                self.previous=frames
                self.dirty.clear()
        except (OSError,ValueError,KeyError,IndexError,tk.TclError) as exc:
            self.issues.append(str(exc))
            self.blocked=True
            self.block_reason="preview unavailable"
            a.surface.restore()
            self.update_note()
        self.schedule()
