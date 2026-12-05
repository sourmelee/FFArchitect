"""Static map-only passage and terrain overlay; no runtime actor simulation."""
from __future__ import annotations

from dataclasses import dataclass
from PIL import Image, ImageDraw, ImageTk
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


def layer_cells(project, assets, m, layer):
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
    snapshot=project.tile_snapshot(m)
    w,h=snapshot.width,snapshot.height
    result=[]
    for y in range(h):
        for x in range(w):
            word=snapshot.tile(layer,x,y)
            rows=records.get(word>>8,())
            if (word&255)>=len(rows):
                result.append(None)
                continue
            row=rows[word&255]
            flags,_=effective_flags(row,cell_attribute(m,layer,x,y))
            result.append(Cell(row[1],flags,(row[7],row[8])))
    return result,warnings


def terrain_color(terrain):
    ident,variant=terrain
    # Stable categorical colors, not a decoded terrain-type classification.
    n=ident*37+variant*17
    return (65+n%150,65+(n*3+47)%150,65+(n*7+89)%150,125)


def overlay_image(cells,w,h,px,mode,wrap_x=False,wrap_y=False):
    image=Image.new("RGBA",(w*px,h*px))
    draw=ImageDraw.Draw(image)
    cache={}
    for y in range(h):
        for x in range(w):
            cell=cells[y*w+x]
            left,top=x*px,y*px
            if mode=="Passage":
                states=tuple(passage(cells,w,h,x,y,d,wrap_x,wrap_y) for d in range(4))
                if states not in cache:
                    tile=Image.new("RGBA",(px,px))
                    pen=ImageDraw.Draw(tile)
                    mid=px//2
                    for d,(a,b) in enumerate((( (mid,0),(mid,max(1,mid-2))),
                                              ((mid,px-1),(mid,min(px-2,mid+2))),
                                              ((0,mid),(max(1,mid-2),mid)),
                                              ((px-1,mid),(min(px-2,mid+2),mid)))):
                        color=(155,155,165,240) if states[d] is None else (65,230,130,240) if states[d] else (255,85,85,240)
                        pen.line((a,b),fill=color,width=max(1,px//8))
                    cache[states]=tile
                image.paste(cache[states],(left,top))
            elif mode in ("Terrain","Effects"):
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
                draw.rectangle((left,top,left+px-1,top+px-1),fill=color)
    return image


class TerrainOverlay:
    def __init__(self,app):
        self.app=app
        self.photo=None
        self.pending=None

    def clear(self):
        if self.pending is not None:
            self.app.after_cancel(self.pending)
            self.pending=None
        self.app.canvas.delete("terrain-overlay")
        self.photo=None

    def schedule(self):
        if self.app.overlay_mode.get()!="None" and self.pending is None:
            self.pending=self.app.after_idle(self.refresh)

    def refresh(self):
        self.clear()
        a=self.app
        mode=a.overlay_mode.get()
        if mode=="None" or not a.current or not a.layer.get():
            a.overlay_note.set("")
            return
        try:
            layer=int(a.layer.get())
            m=a.current
            if not a.layer_visible(layer):
                a.overlay_note.set("Overlay unavailable: selected layer is hidden.")
                return
            w,h=m.info["w"],m.info["h"]
            if w*h*a.tile_px**2>16_000_000:
                raise ValueError("Overlay exceeds pixel limit")
            cells,warnings=layer_cells(a.project,a.assets,m,layer)
            header=26+7*layer
            wrap_x,wrap_y=bool(m.raw[header+5]),bool(m.raw[header+6])
            image=overlay_image(cells,w,h,a.tile_px,mode,wrap_x,wrap_y)
            self.photo=ImageTk.PhotoImage(image,master=a.canvas)
            item=a.canvas.create_image(0,0,image=self.photo,anchor="nw",tags="terrain-overlay")
            a.canvas.tag_raise(item,"map-image")
            unknown=sum(c is None or c.flags is None for c in cells)
            legend={"Passage":"Green open / red blocked / gray unknown (map-only edges)",
                    "Terrain":"Colors distinguish chip battle-background ID/variant, not terrain type",
                    "Effects":"Red damage / blue water or wading / amber counter / purple draw or visibility / gray other"}
            a.overlay_note.set(f"Layer {layer} · {unknown} unknown cells · {len(warnings)} metadata warnings. {legend[mode]}")
        except (OSError,ValueError,KeyError,IndexError) as exc:
            a.overlay_note.set(f"Overlay unavailable: {exc}")
