"""Read-only bank/record/sequence/key inspector for native battle animations."""
from __future__ import annotations

import struct
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk, ImageChops
from ffd.characters.parser import parse_chara_set_android
from ffd.effects.archive import AnmRecord
from ffd.effects.anime import AnimeData
from .asset_gallery import choose_asset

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


def own_character_choices(rows, record_id):
    """Bank 0 own-model records, not the runtime job/status model selection."""
    choices = {}
    for row in rows:
        try:
            if row["f189"] != record_id:
                continue
            model,palette=row["f186"],row["f187"]
            if not 0<=model<32768 or not 0<=palette<=255:
                continue
            label=f"{row['id']}: {row.get('name') or 'Character'} — fldchr{model}_{palette}"
            choices[label]=(model,palette)
        except (KeyError,TypeError):
            continue
    return choices


def viewport_image(image,origin,scale,width=320,height=220):
    """Fixed origin and integer scale across keys, clipping without recentering.

    Only whole-number nearest-neighbour zoom is offered; fractional zoom-out
    would drop or duplicate source pixels.
    """
    if scale not in (1,2,3,4):
        raise ValueError("Invalid preview scale")
    if not 1<=width<=1024 or not 1<=height<=1024:
        raise ValueError("Invalid preview dimensions")
    x,y=origin
    left,top=round(width/2+x*scale),round(height/2+y*scale)
    right,bottom=round(width/2+(x+image.width)*scale),round(height/2+(y+image.height)*scale)
    right,bottom=max(left+1,right),max(top+1,bottom)
    out=Image.new("RGBA",(width,height))
    # Sample only the visible area to avoid allocating oversized scaled frames.
    a,b,c,d=max(0,left),max(0,top),min(width,right),min(height,bottom)
    if a<c and b<d:
        resized=image.transform((c-a,d-b),Image.Transform.AFFINE,
            (image.width/(right-left),0,(a-left)*image.width/(right-left),
             0,image.height/(bottom-top),(b-top)*image.height/(bottom-top)),
            resample=Image.Resampling.NEAREST)
        out.alpha_composite(resized,(a,b))
    return out, (left<0 or top<0 or right>width or bottom>height)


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
    """Compose explicitly bound texture slots; retain signed native origin."""
    sheets = sheet if isinstance(sheet,dict) else {0:sheet}
    duration,parts = key_parts(record,index)
    pieces=[]
    pixels=0
    for part in parts:
        sprite,dx,dy,_,_,orient,color,rotation = part
        if not 0<=sprite<len(record.sprites):
            raise ValueError("Missing sprite reference")
        texture,x,y,w,h = record.sprites[sprite]
        if not 0<=texture<len(record.bindings) or texture not in sheets:
            raise ValueError(f"Texture slot {texture} is not bound")
        if orient not in (0,1,2,3) or rotation!=0:
            raise ValueError("Unsupported orientation or rotation; inspect raw parts instead")
        pixels+=w*h
        if w<=0 or h<=0 or w*h>4*1024*1024 or pixels>8*1024*1024:
            raise ValueError("Sprite regions exceed preview bounds")
        image=graphics.crop(sheets[texture],x,y,w,h).convert("RGBA")
        if color!=b"\xff"*4:
            # Native stored A,B,G,R; channel multiplication rounds down.
            image=ImageChops.multiply(image,Image.new("RGBA",image.size,tuple(reversed(color))))
        if orient&1:
            image=image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if orient&2:
            image=image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        pieces.append((dx,dy,image))
    if not pieces:
        return Image.new("RGBA",(1,1)),(0,0)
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
        self.rendered_key=None
        self.manual_bindings={}
        self.character_binding=None
        self.character_options={}
        self.preview_scale=tk.StringVar(value="1")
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
        ttk.Label(row,text="Texture slot").pack(side="left")
        self.slot=tk.StringVar(value="0")
        self.slot_box=ttk.Combobox(row,textvariable=self.slot,values=("0",),state="readonly",width=4)
        self.slot_box.pack(side="left",padx=3)
        self.slot_box.bind("<<ComboboxSelected>>",self.select_slot)
        ttk.Label(row,text="Sheet stem").pack(side="left")
        self.sheet=tk.StringVar()
        ttk.Entry(row,textvariable=self.sheet).pack(side="left",fill="x",expand=True,padx=4)
        ttk.Button(row,text="Browse...",command=self.browse_sheet).pack(side="left",padx=3)
        ttk.Button(row,text="Bind / Preview",command=self.bind_sheet).pack(side="left")
        ttk.Button(row,text="Clear",command=self.clear_binding).pack(side="left")
        choices=ttk.Frame(right)
        choices.pack(fill="x",pady=3)
        ttk.Label(choices,text="Own character (bank 0)").pack(side="left")
        self.character_choice=tk.StringVar()
        self.character_box=ttk.Combobox(choices,textvariable=self.character_choice,state="readonly")
        self.character_box.pack(side="left",fill="x",expand=True,padx=4)
        self.character_box.bind("<<ComboboxSelected>>",self.bind_character)
        ttk.Label(choices,text="Zoom").pack(side="left")
        zoom=ttk.Combobox(choices,textvariable=self.preview_scale,values=("1","2","3","4"),state="readonly",width=4)
        zoom.pack(side="left")
        zoom.bind("<<ComboboxSelected>>",lambda _:self.show_key())
        self.preview=tk.Canvas(right,width=320,height=220,background="#252a32",highlightthickness=0)
        self.preview.pack(anchor="w",pady=4)
        self.preview.image=None
        self.preview_note=tk.StringVar()
        ttk.Label(right,textvariable=self.preview_note,wraplength=520).pack(anchor="w")
        self.details=tk.Text(right,wrap="word",state="disabled")
        self.details.pack(fill="both",expand=True)
        ttk.Label(outer,text="Read-only. Native key/loop sampling; adjustable preview clock, not a live game. Explicit texture slots or matching own-character context; unsupported transforms are explicit.",wraplength=820).pack(anchor="w")
        ttk.Button(outer,text="Close",command=self.destroy).pack(anchor="e")
        self.boxes[0].configure(values=tuple(range(len(archive.banks)-1)))
        if len(archive.banks)>1:
            self.bank_value.set("0")
            self.select_bank()

    def clear(self):
        self.pause()
        self.rendered_key=None
        self.frame_value.set(0)
        self.frame_note.set("")
        self.timeline.configure(to=1)
        self.keys.delete(0,"end")
        self.key_indices=()
        self.preview.delete("all")
        self.preview.image=None
        self.preview_note.set("")
        self.details.configure(state="normal")
        self.details.delete("1.0","end")
        self.details.configure(state="disabled")

    def select_bank(self,_event=None):
        self.clear()
        self.record=None
        self.model=None
        self.manual_bindings.clear()
        self.character_binding=None
        self.character_options={}
        self.character_choice.set("")
        self.character_box.configure(values=())
        self.slot_box.configure(values=())
        self.sheet.set("")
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
        self.manual_bindings.clear()
        self.character_binding=None
        self.character_options={}
        self.character_choice.set("")
        self.character_box.configure(values=())
        self.slot.set("0")
        self.slot_box.configure(values=())
        self.sheet.set("")
        self.sequence_value.set("")
        self.boxes[2].configure(values=())
        try:
            bank,index=int(self.bank_value.get()),int(self.record_value.get())
            self.record=self.archive.record(bank,index)
            self.model=AnimeData(self.archive.record_bytes(bank,index))
            self.slot_box.configure(values=tuple(range(len(self.record.bindings))))
            if bank==0 and self.record.bindings:
                raw=self.app.assets.get("chara_set.dat")
                if raw:
                    try:
                        self.character_options=own_character_choices(parse_chara_set_android(raw),index)
                    except (ValueError,IndexError,struct.error,KeyError,TypeError):
                        self.character_options={}
                self.character_box.configure(values=tuple(self.character_options))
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
            if selected != (index,) or self.rendered_key != key:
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

    def select_slot(self,_event=None):
        self.sheet.set(self.manual_bindings.get(int(self.slot.get()),""))

    def browse_sheet(self):
        self.pause()
        try:
            if self.record is None or not 0<=int(self.slot.get())<len(self.record.bindings):
                raise ValueError("Select an available texture slot first")
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the inspector")
            stem=choose_asset(self,self.app,current=self.sheet.get(),title="Choose manual texture binding")
            if stem is not None:
                self.sheet.set(stem)
                self.bind_sheet()
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.preview_note.set(str(exc))

    def bind_sheet(self):
        try:
            self.pause()
            slot=int(self.slot.get())
            stem=self.sheet.get().strip()
            import re
            if (self.record is None or not 0<=slot<len(self.record.bindings)
                    or not re.fullmatch(r"[A-Za-z0-9_]{1,80}",stem)
                    or self.app.project is not self.project):
                raise ValueError("Invalid texture slot, sheet stem or project")
            self.app.graphics.image(stem)
            self.manual_bindings[slot]=stem
            if slot==0:
                self.character_binding=None
                self.character_choice.set("")
            self.show_key()
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.preview_note.set(str(exc))

    def clear_binding(self):
        self.pause()
        slot=int(self.slot.get())
        self.manual_bindings.pop(slot,None)
        if slot==0:
            self.character_binding=None
            self.character_choice.set("")
        self.sheet.set("")
        self.show_key()

    def bind_character(self,_event=None):
        self.pause()
        selected=self.character_options.get(self.character_choice.get())
        if selected is None or self.app.project is not self.project:
            return
        try:
            _,stem=self.app.graphics.character_sheet(*selected)
            self.manual_bindings[0]=stem
            self.character_binding=stem
            self.slot.set("0")
            self.select_slot()
            self.show_key()
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.preview_note.set(str(exc))

    def show_key(self,_event=None):
        self.rendered_key=None
        self.preview.delete("all")
        self.preview.image=None
        self.preview_note.set("")
        self.details.configure(state="normal")
        self.details.delete("1.0","end")
        try:
            selected=self.keys.curselection()
            if not selected or self.record is None:
                return
            index=self.key_indices[selected[0]]
            self.rendered_key=index
            duration,parts=key_parts(self.record,index)
            seq=self.record.anims[int(self.sequence_value.get())]
            lines=[f"Native key {index}; duration {duration}; {len(parts)} parts",
                   f"Loop records: {self.record.loops[seq[3]:seq[3]+seq[2]]}"]
            for i,part in enumerate(parts):
                sprite=part[0]
                region=self.record.sprites[sprite] if 0<=sprite<len(self.record.sprites) else "missing"
                lines.append(f"Part {i}: sprite {sprite}; region {region}; offset {part[1:3]}; orientation {part[5]}; color {part[6].hex()}; rotation {part[7]}")
            self.details.insert("1.0","\n".join(lines))
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the inspector")
            if self.manual_bindings:
                used={self.record.sprites[part[0]][0] for part in parts
                      if 0<=part[0]<len(self.record.sprites)}
                sheets={slot:self.app.graphics.image(self.manual_bindings[slot])
                        for slot in used if slot in self.manual_bindings}
                image,origin=render_key(self.app.graphics,self.record,index,sheets)
                rendered,clipped=viewport_image(image,origin,int(self.preview_scale.get()))
                photo=ImageTk.PhotoImage(rendered,master=self)
                self.preview.create_image(0,0,image=photo,anchor="nw")
                self.preview.image=photo
                self.preview.create_line(154,110,166,110,fill="#ffdb80")
                self.preview.create_line(160,104,160,116,fill="#ffdb80")
                mode="Own-character slot 0 + manual slots" if self.character_binding else "Manual bindings"
                self.preview_note.set(f"{mode}: {self.manual_bindings}; native top-left offset {origin}"
                                      + ("; clipped by viewport" if clipped else ""))
            else:
                self.preview_note.set("Bind a sheet per texture slot, or choose a matching own-character record in bank 0.")
        except (OSError,ValueError,KeyError,IndexError,tk.TclError) as exc:
            self.preview_note.set(f"Preview unavailable: {exc}")
        finally:
            self.details.configure(state="disabled")
