"""Read-only native battle effect record, layer, track and key inspection."""
from __future__ import annotations

import struct
import tkinter as tk
from tkinter import ttk
from ffd.effects.archive import EfcRecord, EFC_CONTENT, EFC_CHANNEL, EFC_STRIDES
from .battle_animation_browser import BattleArchive


def read_effect(archive, bank, ident):
    data = archive.record_bytes(bank,ident)
    if len(data)<96:
        raise ValueError("Truncated effect header")
    sec=struct.unpack_from("<24i",data)
    if sec[0]<96 or sec[-1]+4>len(data) or any(a>b for a,b in zip(sec,sec[1:])):
        raise ValueError("Invalid effect section offsets")
    if sec[0]+8>sec[1]:
        raise ValueError("Truncated effect duration/layer header")
    duration,nlayers=struct.unpack_from("<2i",data,sec[0])
    if not 0<=nlayers<=4096 or sec[1]+16*nlayers>sec[2]:
        raise ValueError("Invalid effect layer count")
    if any(sec[i+1]-sec[i]>1024*1024 for i in range(2,23)):
        raise ValueError("Oversized effect section")
    variants=struct.unpack_from("<i",data,sec[23])[0]
    if not 0<=variants<=4096 or sec[23]+4+36*variants>len(data):
        raise ValueError("Invalid effect variants")
    try:
        return EfcRecord.parse(data)
    except (struct.error,IndexError,ValueError,OverflowError) as exc:
        raise ValueError(f"Effect record decode failed: {exc}") from exc


def checked_range(start,count,length):
    if not 0<=count<=8192 or (count and (start<0 or start+count>length)):
        raise ValueError("Invalid effect table reference")
    return tuple(range(start,start+count)) if count else ()


def layer_tracks(record, layer):
    if not 0<=layer<len(record.layers):
        raise ValueError("Unknown effect layer")
    row=record.layers[layer]
    return checked_range(row[5],row[4],len(record.tracks))


def track_keys(record, track):
    if not 0<=track<len(record.tracks):
        raise ValueError("Unknown effect track")
    row=record.tracks[track]
    return checked_range(row[2],row[1],len(record.keys))


def value_bytes(record, layer, ordinal, key):
    """Native channel is the track's ordinal, not its stored channel ID."""
    tracks=layer_tracks(record,layer)
    if not 0<=ordinal<len(tracks) or key not in track_keys(record,tracks[ordinal]):
        raise ValueError("Key does not belong to selected track")
    section=(EFC_CONTENT.get(record.layers[layer][1]) if ordinal==0 else EFC_CHANNEL.get(ordinal))
    index=record.keys[key][2]
    if section is None:
        return None,None
    stride=EFC_STRIDES[section]
    raw=record.values.get(section,b"")
    if not 0<=index<len(raw)//stride:
        raise ValueError("Effect value index is out of range")
    return section,raw[index*stride:(index+1)*stride]


MAX_TIMELINE_TRACKS = 64
MAX_TIMELINE_KEYS = 4096


def timeline_rows(record, layer):
    """Bound visual work, keep native track/key identities, and share one axis."""
    tracks=layer_tracks(record,layer)
    if len(tracks)>MAX_TIMELINE_TRACKS:
        raise ValueError("Too many tracks for the multi-channel timeline")
    rows=[]
    total=0
    low,high=0,max(1,record.duration)
    for ordinal,track in enumerate(tracks):
        keys=track_keys(record,track)
        total+=len(keys)
        if total>MAX_TIMELINE_KEYS:
            raise ValueError("Too many keys for the multi-channel timeline")
        points=tuple((key,*record.keys[key]) for key in keys)
        for key,frame,interpolation,value in points:
            low=min(low,frame)
            high=max(high,frame)
        rows.append((ordinal,track,points))
    return (low,high),tuple(rows)


class BattleEffectBrowser(tk.Toplevel):
    def __init__(self,parent,app):
        archive=BattleArchive(app.assets.get("btlefc_sp.dat"))
        super().__init__(parent)
        self.archive=archive
        self.record=None
        self.track_indices=()
        self.key_indices=()
        self.title("Battle effects — native inspection")
        self.geometry("950x680")
        outer=ttk.Frame(self,padding=10)
        outer.pack(fill="both",expand=True)
        header=ttk.Frame(outer)
        header.pack(fill="x")
        self.bank_value=tk.StringVar()
        self.record_value=tk.StringVar()
        self.boxes=[]
        for title,var,callback in (("Bank",self.bank_value,self.select_bank),
                                   ("Record",self.record_value,self.select_record)):
            ttk.Label(header,text=title).pack(side="left",padx=4)
            combo=ttk.Combobox(header,textvariable=var,state="readonly",width=10)
            combo.pack(side="left",padx=4)
            combo.bind("<<ComboboxSelected>>",callback)
            self.boxes.append(combo)
        self.note=tk.StringVar()
        ttk.Label(outer,textvariable=self.note,wraplength=860).pack(anchor="w",pady=6)
        panes=ttk.Panedwindow(outer,orient="horizontal")
        panes.pack(fill="both",expand=True)
        self.lists=[]
        for title,callback in (("Layers",self.select_layer),("Tracks",self.select_track),("Keys",self.select_key)):
            frame=ttk.Frame(panes)
            panes.add(frame,weight=1)
            ttk.Label(frame,text=title).pack(anchor="w")
            widget=tk.Listbox(frame,exportselection=False)
            scroll=ttk.Scrollbar(frame,orient="vertical",command=widget.yview)
            widget.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right",fill="y")
            widget.pack(fill="both",expand=True)
            widget.bind("<<ListboxSelect>>",callback)
            self.lists.append(widget)
        timeline_controls=ttk.Frame(outer)
        timeline_controls.pack(fill="x")
        self.all_tracks=tk.BooleanVar(value=True)
        ttk.Checkbutton(timeline_controls,text="All channels in selected layer",variable=self.all_tracks,
                        command=self.draw_timeline).pack(side="left")
        self.timeline_status=tk.StringVar()
        ttk.Label(timeline_controls,textvariable=self.timeline_status).pack(side="left",padx=8)
        timeline_frame=ttk.Frame(outer)
        timeline_frame.pack(fill="x",pady=6)
        self.timeline=tk.Canvas(timeline_frame,height=180,background="#252a32",highlightthickness=0)
        timeline_scroll=ttk.Scrollbar(timeline_frame,orient="vertical",command=self.timeline.yview)
        timeline_scroll.pack(side="right",fill="y")
        self.timeline.configure(yscrollcommand=timeline_scroll.set)
        self.timeline.pack(side="left",fill="x",expand=True)
        self.timeline_hits=[]
        self.timeline.bind("<Configure>",lambda _:self.draw_timeline())
        self.timeline.bind("<Button-1>",self.select_timeline_key)
        self.detail=tk.StringVar()
        ttk.Label(outer,textvariable=self.detail,wraplength=860,justify="left").pack(anchor="w",pady=6)
        ttk.Label(outer,text="Read-only native effect structure. Track position determines channel; stored channel ID is shown for inspection. No runtime rendering or writes.",wraplength=860).pack(anchor="w")
        ttk.Button(outer,text="Close",command=self.destroy).pack(anchor="e")
        self.boxes[0].configure(values=tuple(range(len(archive.banks)-1)))
        if len(archive.banks)>1:
            self.bank_value.set("0")
            self.select_bank()

    @staticmethod
    def selected(widget):
        values=widget.curselection()
        return values[0] if values else None

    def clear_from(self,index):
        for widget in self.lists[index:]:
            widget.delete(0,"end")
        if index<=1:
            self.track_indices=()
        if index<=2:
            self.key_indices=()
        self.detail.set("")
        self.draw_timeline()

    def select_bank(self,_event=None):
        self.record=None
        self.clear_from(0)
        self.boxes[1].configure(values=())
        self.record_value.set("")
        try:
            _,entries=self.archive.bank(int(self.bank_value.get()))
            self.boxes[1].configure(values=tuple(range(len(entries)-1)))
            if len(entries)>1:
                self.record_value.set("0")
                self.select_record()
            else:
                self.note.set("Empty effect bank")
        except (ValueError,IndexError) as exc:
            self.note.set(str(exc))

    def select_record(self,_event=None):
        self.record=None
        self.clear_from(0)
        try:
            self.record=read_effect(self.archive,int(self.bank_value.get()),int(self.record_value.get()))
            r=self.record
            self.note.set(f"Duration {r.duration} · {len(r.layers)} layers · {len(r.tracks)} track slots · {r.variant_count} variants")
            for i,layer in enumerate(r.layers):
                self.lists[0].insert("end",f"{i}: type {layer[0]}, kind {layer[1]}")
            if r.layers:
                self.lists[0].selection_set(0)
                self.select_layer()
        except (ValueError,IndexError) as exc:
            self.note.set(str(exc))

    def select_layer(self,_event=None):
        self.clear_from(1)
        layer=self.selected(self.lists[0])
        if self.record is None or layer is None:
            return
        try:
            self.track_indices=layer_tracks(self.record,layer)
            for ordinal,index in enumerate(self.track_indices):
                track=self.record.tracks[index]
                self.lists[1].insert("end",f"Channel {ordinal} · stored {track[0]} · #{index}")
            if self.track_indices:
                self.lists[1].selection_set(0)
                self.select_track()
            else:
                self.detail.set(f"Layer {layer}: {self.record.layers[layer]}")
        except (ValueError,IndexError) as exc:
            self.detail.set(str(exc))

    def select_track(self,_event=None):
        self.clear_from(2)
        ordinal=self.selected(self.lists[1])
        if self.record is None or ordinal is None:
            return
        try:
            track=self.track_indices[ordinal]
            self.key_indices=track_keys(self.record,track)
            row=self.record.tracks[track]
            checked_range(row[4],row[3],len(self.record.loops))
            for index in self.key_indices:
                frame,interp,value=self.record.keys[index]
                self.lists[2].insert("end",f"#{index} · frame {frame} · value {value}")
            if self.key_indices:
                self.lists[2].selection_set(0)
                self.select_key()
            else:
                self.detail.set(f"Track {track}: {row}")
            self.draw_timeline()
        except (ValueError,IndexError) as exc:
            self.detail.set(str(exc))

    def select_key(self,_event=None):
        layer,ordinal,selected=(self.selected(widget) for widget in self.lists)
        if self.record is None or None in (layer,ordinal,selected):
            return
        try:
            key=self.key_indices[selected]
            frame,interp,value=self.record.keys[key]
            track=self.record.tracks[self.track_indices[ordinal]]
            loops=[self.record.loops[i] for i in checked_range(track[4],track[3],len(self.record.loops))]
            section,data=value_bytes(self.record,layer,ordinal,key)
            mode={0:"step",1:"linear"}.get(interp,"unknown")
            self.detail.set(f"Layer {layer} · track {self.track_indices[ordinal]} · channel {ordinal}\n"
                            f"Key {key}: frame {frame}, interpolation {interp} ({mode}), value {value}\n"
                            f"Loops: {loops}\n"
                            + (f"Value section {section}: {data.hex(' ')}" if data is not None else "No supported value-section mapping"))
        except (ValueError,IndexError) as exc:
            self.detail.set(str(exc))
        self.draw_timeline()

    def timeline_points(self):
        if self.record is None or not self.key_indices:
            return ()
        frames=[self.record.keys[i][0] for i in self.key_indices]
        low=min(0,min(frames))
        high=max(1,self.record.duration,max(frames))
        width=max(48,self.timeline.winfo_width())
        return tuple((24+(width-48)*(frame-low)/(high-low),frame) for frame in frames)

    def draw_timeline(self):
        self.timeline.delete("all")
        self.timeline_hits=[]
        self.timeline_status.set("")
        self.timeline.configure(scrollregion=(0,0,max(1,self.timeline.winfo_width()),180))
        if self.all_tracks.get():
            self.draw_all_tracks()
            return
        points=self.timeline_points()
        if not points:
            return
        width=max(48,self.timeline.winfo_width())
        self.timeline.create_line(24,38,width-24,38,fill="#a0a9b5")
        selected=self.selected(self.lists[2])
        for i,(x,frame) in enumerate(points):
            color="#ffdb80" if selected==i else "#8ab8e0"
            self.timeline.create_polygon(x,31,x+5,38,x,45,x-5,38,fill=color)
            if selected==i:
                self.timeline.create_text(x,59,text=str(frame),fill=color)

    def draw_all_tracks(self):
        layer=self.selected(self.lists[0])
        if self.record is None or layer is None:
            return
        try:
            (low,high),rows=timeline_rows(self.record,layer)
        except ValueError as exc:
            self.timeline_status.set(str(exc)+"; switch to single-channel view.")
            return
        width=max(160,self.timeline.winfo_width())
        left,right=84,width-22
        height=max(180,32+26*len(rows))
        self.timeline.configure(scrollregion=(0,0,width,height))
        self.timeline_status.set(f"{len(rows)} channels · native frames {low}–{high}")
        for i in range(5):
            frame=round(low+(high-low)*i/4)
            x=left+(right-left)*(frame-low)/(high-low)
            self.timeline.create_text(x,12,text=str(frame),fill="#b9c3cf")
            self.timeline.create_line(x,24,x,height,fill="#414b58")
        active=self.selected(self.lists[1])
        selected=self.selected(self.lists[2])
        for ordinal,track,points in rows:
            y=34+26*ordinal
            self.timeline.create_text(8,y,text=f"Channel {ordinal}",anchor="w",fill="#e1e7ef")
            self.timeline.create_line(left,y,right,y,fill="#687587")
            for pos,(key,frame,interp,value) in enumerate(points):
                x=left+(right-left)*(frame-low)/(high-low)
                color="#ffdb80" if (ordinal,pos)==(active,selected) else "#8ab8e0"
                self.timeline.create_polygon(x,y-5,x+5,y,x,y+5,x-5,y,fill=color)
                self.timeline_hits.append((ordinal,pos,x,y))

    def select_timeline_key(self,event):
        if self.all_tracks.get():
            if not self.timeline_hits:
                return
            x,y=self.timeline.canvasx(event.x),self.timeline.canvasy(event.y)
            candidates=[hit for hit in self.timeline_hits if abs(hit[3]-y)<=12]
            if not candidates:
                return
            ordinal,pos,px,py=min(candidates,key=lambda hit:abs(hit[2]-x))
            if abs(px-x)>12:
                return
            tracks=self.lists[1]
            tracks.selection_clear(0,"end")
            tracks.selection_set(ordinal)
            tracks.see(ordinal)
            self.select_track()
            widget=self.lists[2]
            if pos<len(self.key_indices):
                widget.selection_clear(0,"end")
                widget.selection_set(pos)
                widget.see(pos)
                self.select_key()
            return
        points=self.timeline_points()
        if not points:
            return
        index=min(range(len(points)),key=lambda i:abs(points[i][0]-event.x))
        widget=self.lists[2]
        widget.selection_clear(0,"end")
        widget.selection_set(index)
        widget.see(index)
        self.select_key()
