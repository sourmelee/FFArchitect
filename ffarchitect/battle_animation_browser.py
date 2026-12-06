"""Read-only bank/record/sequence/key inspector for native battle animations."""
from __future__ import annotations

import struct
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from ffd.effects.archive import AnmRecord
from ffd.effects.anime import AnimeData
from .graphics import fit_image

MAX_BYTES = 64 * 1024 * 1024


class BattleArchive:
    """Bound record reads before passing native data to FFOracle's decoder."""
    def __init__(self, raw):
        if not raw or len(raw)>MAX_BYTES:
            raise ValueError("Missing or oversized battle animation archive")
        self.raw = bytes(raw)
        self.banks = self.table(self.raw,1024)
        self.entries = {}

    @staticmethod
    def table(raw, maximum):
        if len(raw)<8:
            raise ValueError("Truncated animation offset table")
        count = struct.unpack_from("<i",raw)[0]
        if not 0 <= count <= maximum or 4*(count+2)>len(raw):
            raise ValueError("Invalid animation table count")
        offsets = struct.unpack_from(f"<{count+1}i",raw,4)
        if not 4*(count+2) <= offsets[-1] <= len(raw):
            raise ValueError("Invalid animation table end")
        if any(not 4*(count+2) <= x < offsets[-1] for x in offsets[:-1]):
            raise ValueError("Invalid animation record offset")
        return offsets

    def bank(self,index):
        if not 0 <= index < len(self.banks)-1:
            raise ValueError("Unknown animation bank")
        if index not in self.entries:
            start = self.banks[index]
            stop = min(x for x in self.banks if x>start)
            data = self.raw[start:stop]
            self.entries[index] = (start,self.table(data,4096))
        return self.entries[index]

    def record_bytes(self,bank,index):
        start,offsets = self.bank(bank)
        if not 0 <= index < len(offsets)-1:
            raise ValueError("Unknown animation record")
        pos = offsets[index]
        stop = min(x for x in offsets if x>pos)
        return self.raw[start+pos:start+stop]

    def record(self,bank,index):
        data = self.record_bytes(bank,index)
        if len(data)<24:
            raise ValueError("Truncated animation record")
        sections = struct.unpack_from("<6i",data)
        if sections[0]<24 or sections[-1]>len(data) or any(a>b for a,b in zip(sections,sections[1:])):
            raise ValueError("Invalid animation sections")
        if sections[0]+8>sections[1]:
            raise ValueError("Truncated animation header")
        na,ns,ni = struct.unpack_from("<Ihh",data,sections[0])
        if (na>4096 or not 0<=ns<=32767 or not 0<=ni<=1024
                or sections[0]+8+4*ni>sections[1] or sections[1]+10*ns>sections[2]
                or na != (sections[3]-sections[2])//16
                or any(n>262144 for n in (sections[3]-sections[2],sections[4]-sections[3],sections[5]-sections[4]))
                or len(data)-sections[5]>4*1024*1024):
            raise ValueError("Invalid or oversized animation record")
        try:
            return AnmRecord.parse(data,0,len(data))
        except (struct.error,IndexError,ValueError,OverflowError) as exc:
            raise ValueError(f"Animation record decode failed: {exc}") from exc


def sequence_keys(record,index):
    if not 0<=index<len(record.anims):
        raise ValueError("Unknown animation sequence")
    count,first,nloops,loop_start = record.anims[index]
    if not 0<=count<=4096 or first<0 or first+count>len(record.keys):
        raise ValueError("Invalid animation key range")
    if nloops<0 or (nloops and (loop_start<0 or loop_start+nloops>len(record.loops))):
        raise ValueError("Invalid animation loop range")
    return tuple(range(first,first+count))


def key_parts(record,index):
    if not 0<=index<len(record.keys):
        raise ValueError("Unknown animation key")
    duration,count,first = record.keys[index]
    if not 0<=count<=1024 or first<0 or first+count>len(record.parts):
        raise ValueError("Invalid animation part range")
    return duration,tuple(record.parts[first:first+count])


def timeline_key(model,record,sequence,frame):
    """Use FFOracle's native timing model after bounded range checks."""
    keys = sequence_keys(record,sequence)
    if not keys:
        raise ValueError("Sequence has no keys")
    if type(frame) is not int or not 0<=frame<=1000000:
        raise ValueError("Preview frame must be 0–1000000")
    wrapped = model.loop_frame(sequence,frame)
    return keys[model.key_index(sequence,wrapped)],wrapped


def timeline_extent(record,sequence):
    keys = sequence_keys(record,sequence)
    count,first,nloops,loop_start=record.anims[sequence]
    durations = [max(0,record.keys[k][0]) for k in keys]
    loops = record.loops[loop_start:loop_start+nloops] if nloops else ()
    # The visible preview window covers the initial sequence and declared
    # finite limits. Infinite loops can be scrubbed repeatedly in this window.
    return min(1000000,max([1,sum(durations),*(max(start,end,limit)+1 for start,end,limit in loops)]))


def render_key(graphics,record,index,sheet):
    """Manual single-sheet preview; do not infer native texture binding."""
    duration,parts = key_parts(record,index)
    pieces=[]
    for part in parts:
        sprite,dx,dy,_,_,orient,color,rotation = part
        if not 0<=sprite<len(record.sprites):
            raise ValueError("Missing sprite reference")
        texture,x,y,w,h = record.sprites[sprite]
        if texture!=0 or orient not in (0,1,2,3) or color!=b"\xff"*4 or rotation!=0:
            raise ValueError("Unsupported texture or transform; inspect raw parts instead")
        image=graphics.crop(sheet,x,y,w,h).convert("RGBA")
        if orient&1:
            image=image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if orient&2:
            image=image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        pieces.append((dx,dy,image))
    if not pieces:
        raise ValueError("Empty frame")
    x0=min(x for x,y,img in pieces)
    y0=min(y for x,y,img in pieces)
    x1=max(x+img.width for x,y,img in pieces)
    y1=max(y+img.height for x,y,img in pieces)
    if x1-x0>2048 or y1-y0>2048:
        raise ValueError("Frame exceeds preview bounds")
    out=Image.new("RGBA",(x1-x0,y1-y0))
    for x,y,img in pieces:
        out.alpha_composite(img,(x-x0,y-y0))
    return out,(x0,y0)


class BattleAnimationBrowser(tk.Toplevel):
    def __init__(self,parent,app):
        archive=BattleArchive(app.assets.get("btlanm_sp.dat"))
        super().__init__(parent)
        self.app,self.project,self.archive=app,app.project,archive
        self.record=None
        self.model=None
        self.key_indices=()
        self.play_job=None
        self.frame_value=tk.IntVar(value=0)
        self.rate=tk.StringVar(value="30")
        self.repeat=tk.BooleanVar(value=False)
        self.frame_note=tk.StringVar()
        self.extent=1
        self.title("Battle animations — native inspection")
        self.geometry("900x650")
        outer=ttk.Frame(self,padding=10)
        outer.pack(fill="both",expand=True)
        selectors=ttk.Frame(outer)
        selectors.pack(fill="x")
        self.bank_value=tk.StringVar()
        self.record_value=tk.StringVar()
        self.sequence_value=tk.StringVar()
        self.boxes=[]
        for title,var,callback in (("Bank",self.bank_value,self.select_bank),
                                   ("Record",self.record_value,self.select_record),
                                   ("Sequence",self.sequence_value,self.select_sequence)):
            ttk.Label(selectors,text=title).pack(side="left",padx=4)
            combo=ttk.Combobox(selectors,textvariable=var,state="readonly",width=9)
            combo.pack(side="left",padx=4)
            combo.bind("<<ComboboxSelected>>",callback)
            self.boxes.append(combo)
        self.note=tk.StringVar()
        ttk.Label(outer,textvariable=self.note,wraplength=820).pack(anchor="w",pady=6)
        timing=ttk.Frame(outer)
        timing.pack(fill="x",pady=4)
        ttk.Button(timing,text="Play",command=self.play).pack(side="left")
        ttk.Button(timing,text="Pause",command=self.pause).pack(side="left",padx=3)
        ttk.Button(timing,text="Reset",command=lambda:self.seek(0)).pack(side="left")
        ttk.Button(timing,text="−1",command=lambda:self.seek(self.frame_value.get()-1)).pack(side="left",padx=3)
        ttk.Button(timing,text="+1",command=lambda:self.seek(self.frame_value.get()+1)).pack(side="left")
        ttk.Label(timing,text="Preview ticks/s").pack(side="left",padx=5)
        ttk.Combobox(timing,textvariable=self.rate,values=("5","10","15","30","60"),state="readonly",width=4).pack(side="left")
        ttk.Checkbutton(timing,text="Repeat preview window",variable=self.repeat).pack(side="left",padx=5)
        self.timeline=ttk.Scale(outer,from_=0,to=1,variable=self.frame_value,command=self.scrub)
        self.timeline.pack(fill="x")
        ttk.Label(outer,textvariable=self.frame_note).pack(anchor="w")
        panes=ttk.Panedwindow(outer,orient="horizontal")
        panes.pack(fill="both",expand=True)
        left,right=ttk.Frame(panes),ttk.Frame(panes)
        panes.add(left,weight=1)
        panes.add(right,weight=3)
        self.keys=tk.Listbox(left,exportselection=False)
        scroll=ttk.Scrollbar(left,orient="vertical",command=self.keys.yview)
        self.keys.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.keys.pack(fill="both",expand=True)
        self.keys.bind("<<ListboxSelect>>",self.show_key)
        row=ttk.Frame(right)
        row.pack(fill="x")
        ttk.Label(row,text="Manual sheet stem").pack(side="left")
        self.sheet=tk.StringVar()
        ttk.Entry(row,textvariable=self.sheet).pack(side="left",fill="x",expand=True,padx=4)
        ttk.Button(row,text="Preview",command=self.show_key).pack(side="left")
        self.preview=ttk.Label(right)
        self.preview.pack(anchor="w",pady=4)
        self.preview_note=tk.StringVar()
        ttk.Label(right,textvariable=self.preview_note,wraplength=520).pack(anchor="w")
        self.details=tk.Text(right,wrap="word",state="disabled")
        self.details.pack(fill="both",expand=True)
        ttk.Label(outer,text="Read-only. Native key/loop sampling; adjustable preview clock, not a live game. Manual sheet binding; unsupported transforms are explicit.",wraplength=820).pack(anchor="w")
        ttk.Button(outer,text="Close",command=self.destroy).pack(anchor="e")
        self.boxes[0].configure(values=tuple(range(len(archive.banks)-1)))
        if len(archive.banks)>1:
            self.bank_value.set("0")
            self.select_bank()

    def clear(self):
        self.pause()
        self.frame_value.set(0)
        self.frame_note.set("")
        self.timeline.configure(to=1)
        self.keys.delete(0,"end")
        self.key_indices=()
        self.preview.configure(image="")
        self.preview.image=None
        self.preview_note.set("")
        self.details.configure(state="normal")
        self.details.delete("1.0","end")
        self.details.configure(state="disabled")

    def select_bank(self,_event=None):
        self.clear()
        self.record=None
        self.model=None
        self.record_value.set("")
        self.sequence_value.set("")
        self.boxes[1].configure(values=())
        self.boxes[2].configure(values=())
        try:
            _,entries=self.archive.bank(int(self.bank_value.get()))
            self.boxes[1].configure(values=tuple(range(len(entries)-1)))
            if len(entries)>1:
                self.record_value.set("0")
                self.select_record()
            else:
                self.note.set("Empty animation bank")
        except (ValueError,IndexError) as exc:
            self.note.set(str(exc))

    def select_record(self,_event=None):
        self.clear()
        self.record=None
        self.model=None
        self.sequence_value.set("")
        self.boxes[2].configure(values=())
        try:
            bank,index=int(self.bank_value.get()),int(self.record_value.get())
            self.record=self.archive.record(bank,index)
            self.model=AnimeData(self.archive.record_bytes(bank,index))
            self.boxes[2].configure(values=tuple(range(len(self.record.anims))))
            if self.record.anims:
                self.sequence_value.set("0")
                self.select_sequence()
            else:
                self.note.set("No animation sequences")
        except (ValueError,IndexError) as exc:
            self.note.set(str(exc))

    def select_sequence(self,_event=None):
        self.clear()
        if self.record is None:
            return
        try:
            index=int(self.sequence_value.get())
            self.key_indices=sequence_keys(self.record,index)
            self.extent=timeline_extent(self.record,index)
            self.timeline.configure(to=self.extent)
            count,first,nloops,loop_start=self.record.anims[index]
            self.note.set(f"{count} keys from {first}; {nloops} native loops; {len(self.record.sprites)} sprites; bindings {self.record.bindings}")
            for key in self.key_indices:
                self.keys.insert("end",f"Key {key} — duration {self.record.keys[key][0]}")
            if self.key_indices:
                self.seek(0)
        except (ValueError,IndexError) as exc:
            self.note.set(str(exc))

    def seek(self,frame):
        self.pause()
        self.sample(frame)

    def scrub(self,value):
        self.seek(round(float(value)))

    def sample(self,frame):
        if self.model is None or self.record is None or not self.key_indices:
            return
        frame=max(0,min(self.extent,int(frame)))
        self.frame_value.set(frame)
        try:
            key,wrapped=timeline_key(self.model,self.record,int(self.sequence_value.get()),frame)
            self.frame_note.set(f"Preview tick {frame} / {self.extent} · native loop frame {wrapped} · key {key}")
            index=self.key_indices.index(key)
            selected=self.keys.curselection()
            if selected != (index,):
                self.keys.selection_clear(0,"end")
                self.keys.selection_set(index)
                self.keys.see(index)
            self.show_key()
            return True
        except (ValueError,IndexError,struct.error) as exc:
            self.frame_note.set(str(exc))
            self.pause()
            return False

    def play(self):
        if self.play_job is not None or not self.key_indices:
            return
        if self.frame_value.get()>=self.extent:
            self.sample(0)
        self.play_job=self.after(max(1,round(1000/int(self.rate.get()))),self.advance)

    def advance(self):
        self.play_job=None
        if self.app.project is not self.project:
            self.frame_note.set("Project changed; reopen the inspector")
            return
        frame=self.frame_value.get()+1
        if frame>self.extent:
            if not self.repeat.get():
                return
            frame=0
        if self.sample(frame):
            self.play_job=self.after(max(1,round(1000/int(self.rate.get()))),self.advance)

    def pause(self):
        if self.play_job is not None:
            self.after_cancel(self.play_job)
            self.play_job=None

    def destroy(self):
        self.pause()
        super().destroy()

    def show_key(self,_event=None):
        self.preview.configure(image="")
        self.preview.image=None
        self.preview_note.set("")
        self.details.configure(state="normal")
        self.details.delete("1.0","end")
        try:
            selected=self.keys.curselection()
            if not selected or self.record is None:
                return
            index=self.key_indices[selected[0]]
            duration,parts=key_parts(self.record,index)
            seq=self.record.anims[int(self.sequence_value.get())]
            lines=[f"Native key {index}; duration {duration}; {len(parts)} parts",
                   f"Loop records: {self.record.loops[seq[3]:seq[3]+seq[2]]}"]
            for i,part in enumerate(parts):
                sprite=part[0]
                region=self.record.sprites[sprite] if 0<=sprite<len(self.record.sprites) else "missing"
                lines.append(f"Part {i}: sprite {sprite}; region {region}; offset {part[1:3]}; orientation {part[5]}; color {part[6].hex()}; rotation {part[7]}")
            self.details.insert("1.0","\n".join(lines))
            stem=self.sheet.get().strip()
            if stem:
                import re
                if not re.fullmatch(r"[A-Za-z0-9_]{1,80}",stem) or self.app.project is not self.project:
                    raise ValueError("Invalid sheet stem or project changed")
                image,origin=render_key(self.app.graphics,self.record,index,self.app.graphics.image(stem))
                photo=ImageTk.PhotoImage(fit_image(image,320,220),master=self)
                self.preview.configure(image=photo)
                self.preview.image=photo
                self.preview_note.set(f"Manual sheet {stem}; native top-left offset {origin}")
            else:
                self.preview_note.set("Enter an extracted sheet stem to inspect supported single-texture parts.")
        except (OSError,ValueError,KeyError,IndexError,tk.TclError) as exc:
            self.preview_note.set(f"Preview unavailable: {exc}")
        finally:
            self.details.configure(state="disabled")
