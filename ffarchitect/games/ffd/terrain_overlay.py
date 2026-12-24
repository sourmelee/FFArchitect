"""Static map-only passage and terrain overlay; no runtime actor simulation."""
from __future__ import annotations

from dataclasses import dataclass
from PIL import Image, ImageDraw, ImageTk
import tkinter as tk
from ...core.map_render import upload_region
from .chip_properties import chip_records, cell_attribute, effective_flags

MODES = ("None", "Passage", "Terrain", "Effects")
STEPS = ((0,-1),(0,1),(-1,0),(1,0))


@dataclass(frozen=True)
class Cell:
    directions: int
    flags: int | None
    terrain: tuple[int,int]


def directional_pass(a, b, direction):
    """FFSeraph fieldDirectionalPass, conservatively retaining unknowns."""
    if a is None or b is None or a.flags is None or b.flags is None:
        return None
    if b.flags & 2:
        return True
    if b.flags & 1:
        return False
    bits = 15 if a.flags & 2 else a.directions
    return bool((bits >> direction)&1 and (b.directions >> (direction^1))&1)


def passage(cells, w, h, x, y, direction, wrap_x=False, wrap_y=False):
    dx,dy=STEPS[direction]
    tx,ty=x+dx,y+dy
    if wrap_x:
        tx%=w
    if wrap_y:
        ty%=h
    if not (0<=tx<w and 0<=ty<h):
        return False
    a,b=cells[y*w+x],cells[ty*w+tx]
    if tx==x and ty==y:
        return None if b is None or b.flags is None else (b.flags&3)!=1
    # Match fieldDirectionToward after wrapping, not the input direction.
    resolved = (0 if ty < y else 1) if tx == x else (2 if tx < x else 3)
    return directional_pass(a,b,resolved)


def layer_records(assets, m):
    records={}
    warnings=[]
    raw=assets.get("capk.dat")
    for slot in (0,1):
        mc=m.info[f"mc_id_slot{slot}"]
        if mc<0:
            continue
        try:
            records[slot]=chip_records(raw,mc,slot)
        except ValueError as exc:
            warnings.append(f"Slot {slot}: {exc}")
    return records,warnings


def cell_at(snapshot, m, layer, x, y, records):
    word=snapshot.tile(layer,x,y)
    rows=records.get(word>>8,())
    if (word&255)>=len(rows):
        return None
    row=rows[word&255]
    flags,_=effective_flags(row,cell_attribute(m,layer,x,y))
    return Cell(row[1],flags,(row[7],row[8]))


def layer_cells(project, assets, m, layer):
    records,warnings=layer_records(assets,m)
    snapshot=project.tile_snapshot(m)
    return [cell_at(snapshot,m,layer,x,y,records)
            for y in range(snapshot.height) for x in range(snapshot.width)],warnings


def terrain_color(terrain):
    ident,variant=terrain
    # Stable categorical colors, not a decoded terrain-type classification.
    n=ident*37+variant*17
    return (65+n%150,65+(n*3+47)%150,65+(n*7+89)%150,125)


def affected_cells(changed,w,h,mode,wrap_x=False,wrap_y=False):
    """Only edited tiles and their cardinal neighbors can change edges."""
    result=set(changed)
    if mode=="Passage":
        for x,y in changed:
            for dx,dy in STEPS:
                tx,ty=x+dx,y+dy
                if wrap_x:
                    tx%=w
                if wrap_y:
                    ty%=h
                if 0<=tx<w and 0<=ty<h:
                    result.add((tx,ty))
    return result


def overlay_tile(cells,w,h,x,y,px,mode,wrap_x,wrap_y,cache):
    cell=cells[y*w+x]
    if mode=="Passage":
        states=tuple(passage(cells,w,h,x,y,d,wrap_x,wrap_y) for d in range(4))
        if states not in cache:
            tile=Image.new("RGBA",(px,px))
            pen=ImageDraw.Draw(tile)
            mid=px//2
            for d,(a,b) in enumerate((((mid,0),(mid,max(1,mid-2))),
                                      ((mid,px-1),(mid,min(px-2,mid+2))),
                                      ((0,mid),(max(1,mid-2),mid)),
                                      ((px-1,mid),(min(px-2,mid+2),mid)))):
                color=(155,155,165,240) if states[d] is None else (65,230,130,240) if states[d] else (255,85,85,240)
                pen.line((a,b),fill=color,width=max(1,px//8))
            cache[states]=tile
        return cache[states]
    if cell is None or cell.flags is None:
        color=(145,145,155,125)
    elif mode=="Terrain":
        color=terrain_color(cell.terrain)
    else:
        flags=cell.flags
        color=((255,100,75,145) if flags&0x10 else
               (75,160,245,145) if flags&0x500 else
               (235,190,75,145) if flags&0x20 else
               (180,100,235,145) if flags&0x30c0 else
               (130,130,130,110) if flags else (0,0,0,0))
    if color not in cache:
        cache[color]=Image.new("RGBA",(px,px),color)
    return cache[color]


def overlay_image(cells,w,h,px,mode,wrap_x=False,wrap_y=False):
    image=Image.new("RGBA",(w*px,h*px))
    cache={}
    for y in range(h):
        for x in range(w):
            image.paste(overlay_tile(cells,w,h,x,y,px,mode,wrap_x,wrap_y,cache),(x*px,y*px))
    return image


class TerrainOverlay:
    def __init__(self,app):
        self.app=app
        self.photo=None
        self.pending=None
        self.state=None
        self.cells=[]
        self.records={}
        self.warnings=[]
        self.dirty=set()
        self.full=False
        self.unknown=0

    def clear(self):
        if self.pending is not None:
            self.app.after_cancel(self.pending)
            self.pending=None
        self.app.canvas.delete("terrain-overlay")
        self.photo=None
        self.state=None
        self.cells=[]
        self.records={}
        self.warnings=[]
        self.dirty.clear()
        self.full=False
        self.unknown=0

    def key(self):
        a=self.app
        if a.overlay_mode.get()=="None" or not a.current or not a.layer.get():
            return None
        layer=int(a.layer.get())
        if not a.layer_visible(layer):
            return None
        return (id(a.project),id(a.current),layer,a.tile_px,a.overlay_mode.get())

    def schedule(self):
        if self.app.overlay_mode.get()!="None":
            self.full=True
            self.dirty.clear()
            if self.pending is None:
                self.pending=self.app.after_idle(self.flush)

    def queue_cell(self,x,y):
        if self.app.overlay_mode.get()=="None":
            return
        if self.state is None or self.state!=self.key():
            self.schedule()
            return
        if not self.full:
            self.dirty.add((x,y))
        if self.pending is None:
            self.pending=self.app.after_idle(self.flush)

    def flush(self):
        self.pending=None
        dirty=set(self.dirty)
        full=self.full
        self.dirty.clear()
        self.full=False
        if full or self.state is None or self.state!=self.key() or len(dirty)>256:
            self.refresh()
        elif dirty:
            self.update_cells(dirty)

    def wrap(self,layer):
        raw=self.app.current.raw
        header=26+7*layer
        return bool(raw[header+5]),bool(raw[header+6])

    def update_note(self):
        layer,_,mode=self.state[2:]
        legend={"Passage":"Green open / red blocked / gray unknown (map-only edges)",
                "Terrain":"Colors distinguish chip battle-background ID/variant, not terrain type",
                "Effects":"Red damage / blue water or wading / amber counter / purple draw or visibility / gray other"}
        self.app.overlay_note.set(f"Layer {layer} · {self.unknown} unknown cells · {len(self.warnings)} metadata warnings. {legend[mode]}")

    @staticmethod
    def unresolved(cell):
        return cell is None or cell.flags is None

    def update_cells(self,changed):
        a=self.app
        try:
            if self.state is None or self.state!=self.key():
                self.refresh()
                return
            m=a.current
            layer,px,mode=self.state[2:]
            snapshot=a.project.tile_snapshot(m)
            w,h=snapshot.width,snapshot.height
            wx,wy=self.wrap(layer)
            changed={(x,y) for x,y in changed if 0<=x<w and 0<=y<h}
            for x,y in changed:
                pos=y*w+x
                new=cell_at(snapshot,m,layer,x,y,self.records)
                self.unknown+=int(self.unresolved(new))-int(self.unresolved(self.cells[pos]))
                self.cells[pos]=new
            cache={}
            for x,y in sorted(affected_cells(changed,w,h,mode,wx,wy)):
                image=overlay_tile(self.cells,w,h,x,y,px,mode,wx,wy,cache)
                upload_region(self.photo,image,x*px,y*px,a.canvas)
            self.update_note()
        except (OSError,ValueError,KeyError,IndexError,tk.TclError) as exc:
            self.clear()
            a.overlay_note.set(f"Overlay unavailable: {exc}")

    def refresh(self):
        self.clear()
        a=self.app
        mode=a.overlay_mode.get()
        if mode=="None" or not a.current or not a.layer.get():
            a.overlay_note.set("")
            return
        try:
            state=self.key()
            if state is None:
                a.overlay_note.set("Overlay unavailable: selected layer is hidden.")
                return
            layer,px,_=state[2:]
            m=a.current
            w,h=m.info["w"],m.info["h"]
            if w*h*px**2>16_000_000:
                raise ValueError("Overlay exceeds pixel limit")
            self.records,self.warnings=layer_records(a.assets,m)
            snapshot=a.project.tile_snapshot(m)
            self.cells=[cell_at(snapshot,m,layer,x,y,self.records) for y in range(h) for x in range(w)]
            wx,wy=self.wrap(layer)
            image=overlay_image(self.cells,w,h,px,mode,wx,wy)
            self.photo=ImageTk.PhotoImage(image,master=a.canvas)
            item=a.canvas.create_image(0,0,image=self.photo,anchor="nw",tags="terrain-overlay")
            a.canvas.tag_raise(item,"map-image")
            self.state=state
            self.unknown=sum(self.unresolved(c) for c in self.cells)
            self.update_note()
        except (OSError,ValueError,KeyError,IndexError,tk.TclError) as exc:
            self.clear()
            a.overlay_note.set(f"Overlay unavailable: {exc}")
