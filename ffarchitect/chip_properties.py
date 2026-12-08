"""Read-only native chip metadata and cell attribute inspection."""
from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from ffd.field.chips import ChipWorld, load_chip_attribute, EFFECT_TO_FLAGS, CONST_SPEED

FLAGS = {
    0x1: "Blocked destination", 0x2: "Force passage",
    0x4: "Select layer 0", 0x8: "Select layer 1",
    0x10: "Damage floor", 0x20: "Counter interaction",
    0x40: "Hide actor", 0x80: "Draw weight 4",
    0x100: "Wading", 0x200: "NPC movement restriction",
    0x400: "Water battle background", 0x800: "Select layer 2",
    0x1000: "Draw weight 7", 0x2000: "Draw weight 1",
}


def chip_records(capk, mc, slot):
    """Bound the table and section before invoking FFOracle's native decoder."""
    if not capk or len(capk) < 8:
        raise ValueError("Missing or truncated capk.dat")
    count = int.from_bytes(capk[:4], "little")
    if not 1 <= count <= 4096 or 4*(count+2) > len(capk):
        raise ValueError("Invalid chip section table")
    if not 0 <= mc < count or slot not in (0,1):
        raise ValueError("Tileset chip section unavailable")
    off = int.from_bytes(capk[4+4*mc:8+4*mc], "little")
    end = int.from_bytes(capk[8+4*mc:12+4*mc], "little")
    if not 4*(count+2) <= off < end <= len(capk) or off+2 > end:
        raise ValueError("Invalid chip section offsets")
    n = int.from_bytes(capk[off:off+2], "big")
    if not 0 <= n <= 256 or off+2+7*n+2 > end:
        raise ValueError("Truncated or oversized chip section")
    world = ChipWorld(1,1,[])
    load_chip_attribute(world,capk,slot,mc)
    return tuple(tuple(r) for r in world.records[slot][:n])


def flag_names(flags):
    result = [name for bit,name in FLAGS.items() if flags & bit]
    unknown = flags & ~sum(FLAGS)
    if unknown:
        result.append(f"Unclassified bits 0x{unknown:X}")
    return ", ".join(result) or "None"


def cell_attribute(m, layer, x, y):
    """The effect plane (flag_b) follows the optional attribute plane (flag_a)."""
    offset = m.cell_offset(layer,x,y)
    _, plane_a, plane_b = m.info["layer_flags"][layer]
    n = m.info["w"]*m.info["h"]
    if not plane_b:
        return None
    pos = m.offsets[layer]+(2+bool(plane_a))*n+(offset-m.offsets[layer])//2
    if pos >= len(m.raw) or pos >= int.from_bytes(m.raw[:4],"big")+4:
        raise ValueError("Truncated cell attribute plane")
    return m.raw[pos]


def effective_flags(record, attribute):
    if attribute is None:
        return record[2], "Chip record"
    if not 0 <= attribute < len(EFFECT_TO_FLAGS):
        # Retail value 158 is documented as zero for the original Android
        # executable, but arbitrary out-of-table reads are not portable.
        return None, f"Out-of-table attribute {attribute}; unresolved"
    override = EFFECT_TO_FLAGS[attribute]
    return (override,"Cell attribute override") if override else (record[2],"Chip record (zero override)")


def describe(record, constants=None, attribute=None):
    flags, source = effective_flags(record,attribute)
    delay = constants[CONST_SPEED+record[6]] if constants and len(constants)>CONST_SPEED+record[6] else None
    return [
        ("Direction bits (raw)", " · ".join(f"{d}: {'open' if record[1] & (1<<i) else 'closed'}"
                                          for i,d in enumerate(("Up","Down","Left","Right")))),
        ("Base flags", f"0x{record[2]:06X} — {flag_names(record[2])}"),
        ("Cell attribute", "None" if attribute is None else str(attribute)),
        ("Effective flags", f"0x{flags:06X} — {flag_names(flags)}" if flags is not None else "Unknown"),
        ("Flag source", source),
        ("Animation", ("loop","ping-pong","fixed","fixed")[record[4]] if record[3] else "Static"),
        ("Frame count", str(record[5])),
        ("Speed index / delay", f"{record[6]} / {delay if delay is not None else 'unknown'} ticks"),
        ("Palette animation bit", str(record[10])),
        ("Terrain battle background", str(record[7])),
        ("Background variant", "15 (map default)" if record[8]==15 else str(record[8])),
        ("Minimap color class", str(record[9])),
    ]


@dataclass(frozen=True)
class ChipInspection:
    slot: int
    mc: int
    variant: int
    tile: int
    record: tuple | None
    attribute: int | None
    location: str


def inspect_chip(app, word, cell=None):
    m=app.current
    slot,tile=word>>8,word&255
    if slot not in (0,1):
        raise ValueError("Unsupported chip slot")
    mc,variant=m.info[f"mc_id_slot{slot}"],m.info[f"variant_slot{slot}"]
    records=chip_records(app.assets.get("capk.dat"),mc,slot)
    attribute=cell_attribute(m,*cell) if cell is not None else None
    location=f"Layer {cell[0]} · ({cell[1]}, {cell[2]})" if cell else "Palette selection (base properties)"
    return ChipInspection(slot,mc,variant,tile,records[tile] if tile<len(records) else None,attribute,location)


class ChipInspector(tk.Toplevel):
    def __init__(self,parent,inspection,sheet,constants):
        super().__init__(parent)
        self.title("Native tile properties — read only")
        self.transient(parent)
        self.geometry("760x570")
        self.minsize(480,380)
        f=ttk.Frame(self,padding=10)
        f.pack(fill="both",expand=True)
        i=inspection
        ttk.Label(f,text=f"Tileset mc{i.mc}, variant {i.variant} · slot {i.slot} · tile {i.tile}").pack(anchor="w")
        ttk.Label(f,text=i.location).pack(anchor="w")
        if sheet:
            atlas,size=sheet
            cols=atlas.width//size
            if cols and (i.tile//cols+1)*size<=atlas.height:
                x,y=i.tile%cols*size,i.tile//cols*size
                factor=max(1,80//size)          # whole-number scale only (32 px chips: 2x)
                image=atlas.crop((x,y,x+size,y+size)).resize((size*factor,size*factor),Image.Resampling.NEAREST)
                self.photo=ImageTk.PhotoImage(image,master=self)
                ttk.Label(f,image=self.photo).pack(anchor="w",pady=4)
        if i.slot==0 and i.tile==0:
            ttk.Label(f,text="Word 0 clears graphics in FFArchitect; native chip 0 may still have gameplay attributes.",
                      wraplength=680).pack(anchor="w")
        self.rows=ttk.Treeview(f,columns=("property","value"),show="headings",height=12)
        self.rows.heading("property",text="Native property")
        self.rows.heading("value",text="Value")
        self.rows.column("property",width=190,stretch=False)
        self.rows.column("value",width=520)
        # The table belongs to f; horizontal scroll preserves long flag descriptions.
        sx=ttk.Scrollbar(f,orient="horizontal",command=self.rows.xview)
        self.rows.configure(xscrollcommand=sx.set)
        sx.pack(side="bottom",fill="x")
        self.rows.pack(fill="both",expand=True,pady=4)
        for key,value in describe(i.record,constants,i.attribute) if i.record else [("Metadata","No decoded record for this tile")]:
            self.rows.insert("","end",values=(key,value))
        ttk.Label(f,text="Direction bits are not a complete movement verdict. Neighboring tiles, "
                  "attribute overrides, events and actor state can alter passage. No data is edited.",
                  wraplength=680).pack(anchor="w",pady=4)
        ttk.Button(f,text="Close",command=self.destroy).pack(anchor="e")
        self.bind("<Escape>",lambda _:self.destroy())
