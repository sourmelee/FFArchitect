"""Explicit event references viewer, not a complete control-flow analysis."""
from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk

from .event_commands import name
from .event_references import event_call, local_branch_references

PAGE_SIZE = 24


@dataclass(frozen=True)
class Edge:
    source: int
    destination: int
    kind: str
    offset: int
    valid: bool
    ends: bool = False           # destination == block count: the script ends


def explicit_edges(packets):
    """Explicit branch edges; a destination equal to the block count ends the script."""
    return tuple(Edge(i, ref.destination_block, ref.kind, ref.operand_offset,
                      0 <= ref.destination_block <= len(packets),
                      ref.destination_block == len(packets))
                 for i, packet in enumerate(packets)
                 for ref in local_branch_references(packet))


def changed_edges(packets, preview):
    """(removed, added) edges of the previewed block: ``preview`` = (index, original packet)."""
    if preview is None:
        return (), ()
    index, original = preview
    before = [e for e in explicit_edges([*packets[:index], original, *packets[index + 1:]]) if e.source == index]
    after = [e for e in explicit_edges(packets) if e.source == index]
    return (tuple(e for e in before if e not in after), tuple(e for e in after if e not in before))


def call_summary(packet):
    call = event_call(packet)
    if call is None:
        return "Unrecognized call layout" if packet and packet[0] == 0x66 else ""
    def operand(value):
        return f"bank-2 variable {value.value}" if value.indirect else str(value.value)
    return (f"Call event {operand(call.event)}, start block {operand(call.start_block)} "
            "(runtime target unresolved)")


class FlowDialog(tk.Toplevel):
    def __init__(self, parent, packets, current=None, preview=None):
        super().__init__(parent)
        self.preview = preview
        self.removed, self.added = changed_edges(tuple(packets), preview)
        self.title("Branch preview — draft not applied" if preview else "Event references — explicit branches")
        self.transient(parent)
        self.geometry("1040x720")
        self.minsize(650, 400)
        self.packets = tuple(packets)
        self.edges = explicit_edges(self.packets)
        self.page = (current or 0) // PAGE_SIZE
        self.selected = None
        self.result = None
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Explicit encoded local branches only. Vertical order is packet order, "
                  "not a sequential execution edge. Calls and implicit/unknown paths are unresolved.",
                  wraplength=950).pack(anchor="w")
        if preview:
            change = "; ".join([f"was → {e.destination}" for e in self.removed] +
                               [f"now → {'end' if e.ends else e.destination}" for e in self.added])
            ttk.Label(outer, text=f"Preview of block {preview[0]}'s unapplied draft ({change or 'no branch change'}). "
                      "Green: new destination · grey dashed: previous destination.",
                      wraplength=950).pack(anchor="w")
        nav = ttk.Frame(outer)
        nav.pack(fill="x", pady=6)
        self.prev = ttk.Button(nav, text="← Previous", command=lambda: self.move_page(-1))
        self.prev.pack(side="left")
        self.next = ttk.Button(nav, text="Next →", command=lambda: self.move_page(1))
        self.next.pack(side="left", padx=4)
        self.page_note = ttk.Label(nav)
        self.page_note.pack(side="left", padx=8)
        ttk.Label(nav, text="Block").pack(side="left")
        self.jump = ttk.Entry(nav, width=8)
        self.jump.pack(side="left", padx=4)
        self.jump.bind("<Return>", self.jump_to)
        ttk.Button(nav, text="Locate", command=self.jump_to).pack(side="left")
        self.status = ttk.Label(outer, wraplength=900)
        self.status.pack(anchor="w")
        panes = ttk.Panedwindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes), ttk.Frame(panes)
        panes.add(left, weight=3)
        panes.add(right, weight=2)
        self.canvas = tk.Canvas(left, background="#242932", width=565, highlightthickness=0)
        ys = ttk.Scrollbar(left, orient="vertical", command=self.canvas.yview)
        xs = ttk.Scrollbar(left, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        ttk.Label(right, text="Selected block and explicit references").pack(anchor="w")
        self.detail = ttk.Label(right, wraplength=360, justify="left")
        self.detail.pack(anchor="w", pady=5)
        self.refs = ttk.Treeview(right, columns=("direction", "block", "kind"), show="headings", height=12)
        for key, title, size in (("direction", "Direction", 75), ("block", "Block", 60), ("kind", "Reference", 150)):
            self.refs.heading(key, text=title)
            self.refs.column(key, width=size)
        rs = ttk.Scrollbar(right, orient="vertical", command=self.refs.yview)
        self.refs.configure(yscrollcommand=rs.set)
        rs.pack(side="right", fill="y")
        self.refs.pack(fill="both", expand=True)
        self.ref_targets = {}
        self.refs.bind("<Double-Button-1>", self.follow_reference)
        ttk.Button(right, text="Locate selected reference", command=self.follow_reference).pack(anchor="w", pady=4)
        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=4)
        ttk.Label(bottom, text="Blue: forward · Amber: backward/self · Violet: ends the script · "
                  "Red: outside range · Dashed: another page").pack(side="left")
        ttk.Button(bottom, text="Close", command=self.destroy).pack(side="right")
        self.open_button = ttk.Button(bottom, text="Open selected command", command=self.accept, state="disabled")
        self.open_button.pack(side="right", padx=5)
        self.bind("<Escape>", lambda _: self.destroy())
        self.render()
        if current is not None and 0 <= current < len(self.packets):
            self.locate(current)

    def range(self):
        start = self.page * PAGE_SIZE
        return start, min(len(self.packets), start + PAGE_SIZE)

    def move_page(self, delta):
        if 0 <= self.page + delta < max(1, (len(self.packets)+PAGE_SIZE-1)//PAGE_SIZE):
            self.page += delta
            self.render()

    def jump_to(self, _event=None):
        try:
            target = int(self.jump.get())
            if not 0 <= target < len(self.packets):
                raise ValueError()
        except ValueError:
            self.status.configure(text="Enter an existing block number.")
            return "break"
        self.locate(target)
        return "break"

    def locate(self, index):
        if not 0 <= index < len(self.packets):
            return
        if index // PAGE_SIZE != self.page:
            self.page = index // PAGE_SIZE
            self.render()
        self.select(index)
        start, end = self.range()
        self.canvas.yview_moveto(max(0, (index-start)*52-90)/max(1, (end-start)*52+32))

    def render(self):
        self.canvas.delete("all")
        start, end = self.range()
        pages = max(1, (len(self.packets)+PAGE_SIZE-1)//PAGE_SIZE)
        self.page_note.configure(text=f"Page {self.page+1}/{pages} · blocks {start}–{end-1}" if end else "No blocks")
        self.prev.configure(state="normal" if self.page else "disabled")
        self.next.configure(state="normal" if self.page+1 < pages else "disabled")
        self.status.configure(text=f"{len(self.packets)} blocks · {len(self.edges)} explicit references · "
                              f"{sum(e.ends for e in self.edges)} end the script · "
                              f"{sum(not e.valid for e in self.edges)} out-of-range destinations")
        self.canvas.configure(scrollregion=(0, 0, 680, max(100, (end-start)*52+32)))
        self.canvas.yview_moveto(0)
        # One lane per visible edge modulo a fixed lane budget; the details
        # table retains all references even when diagram lines overlap.
        visible = [e for e in self.edges if start <= e.source < end]
        visible += [e for e in self.removed if start <= e.source < end]
        for n, edge in enumerate(visible):
            sy = (edge.source-start)*52+34
            lane = 365 + (n % 8)*18
            if edge in self.removed:
                dash_color = "#8a8f98"
                if edge.valid and not edge.ends and start <= edge.destination < end:
                    dy = (edge.destination-start)*52+34
                    self.canvas.create_line(330,sy,lane,sy,lane,dy,330,dy,fill=dash_color,width=2,
                                            dash=(3,3),arrow="last")
                else:
                    self.canvas.create_line(330,sy,lane,sy,fill=dash_color,width=2,dash=(3,3),arrow="last")
                    self.canvas.create_text(lane+5,sy,text=f"was → {edge.destination}",anchor="w",fill=dash_color)
                continue
            color = ("#7fd88f" if edge in self.added else "#ef7777" if not edge.valid
                     else "#b7a3e8" if edge.ends else "#f2bc68" if edge.destination <= edge.source else "#82c7ee")
            if edge.ends:
                self.canvas.create_line(330,sy,lane,sy, fill=color,width=2,arrow="last")
                self.canvas.create_text(lane+5,sy,text="→ end",anchor="w",fill=color)
                continue
            if edge.valid and start <= edge.destination < end:
                dy = (edge.destination-start)*52+34
                if edge.source == edge.destination:
                    self.canvas.create_line(330,sy, lane,sy, lane,sy-19, 330,sy-19,
                                            fill=color, width=2, arrow="last")
                else:
                    self.canvas.create_line(330,sy,lane,sy,lane,dy,330,dy,
                                            fill=color,width=2,arrow="last")
            else:
                self.canvas.create_line(330,sy,lane,sy, fill=color,width=2,dash=(4,3),arrow="last")
                self.canvas.create_text(lane+5,sy,text=f"→ {edge.destination}",anchor="w",fill=color)
        for i in range(start, end):
            y = (i-start)*52+14
            tag = f"block-{i}"
            self.canvas.create_rectangle(12,y,330,y+40,fill="#414d60",outline="#8593a6",tags=(tag,"node"))
            title = name(self.packets[i])
            if call_summary(self.packets[i]):
                title += " [call]"
            self.canvas.create_text(22,y+20,text=f"{i}: {title[:43]}",fill="white",anchor="w",tags=tag)
            self.canvas.tag_bind(tag,"<Button-1>",lambda _, index=i:self.select(index))
            self.canvas.tag_bind(tag,"<Double-Button-1>",lambda _, index=i:self.open_index(index))
        self.select(start if start < end else None)

    def select(self, index):
        self.selected = index
        self.refs.delete(*self.refs.get_children())
        self.ref_targets.clear()
        for item in self.canvas.find_withtag("node"):
            self.canvas.itemconfigure(item, outline="#8593a6", width=1)
        self.open_button.configure(state="normal" if index is not None else "disabled")
        if index is None:
            self.detail.configure(text="No blocks")
            return
        for item in self.canvas.find_withtag(f"block-{index}"):
            if self.canvas.type(item) == "rectangle":
                self.canvas.itemconfigure(item,outline="#65e5ff",width=2)
        self.jump.delete(0,"end")
        self.jump.insert(0,str(index))
        packet = self.packets[index]
        self.detail.configure(text=f"Block {index}: {name(packet)}\nRaw: {packet.hex(' ') or '(empty)'}"
                              + ("\n"+call_summary(packet) if call_summary(packet) else ""))
        for e in self.edges:
            rows = []
            if e.source == index:
                rows.append(("Outgoing", "end" if e.ends else e.destination, e.kind, e.valid))
            if e.valid and not e.ends and e.destination == index:
                rows.append(("Incoming", e.source, e.kind, True))
            for direction, target, kind, valid in rows:
                iid = self.refs.insert("", "end", values=(direction, target, kind + ("" if valid else " (invalid)")))
                if valid and target != "end":
                    self.ref_targets[iid] = target

    def follow_reference(self, _event=None):
        selection = self.refs.selection()
        if selection and selection[0] in self.ref_targets:
            self.locate(self.ref_targets[selection[0]])

    def open_index(self, index):
        self.select(index)
        self.accept()

    def accept(self):
        if self.selected is not None:
            self.result = self.selected
            self.destroy()


def choose_flow_block(parent, packets, current=None, preview=None):
    dialog = FlowDialog(parent, packets, current, preview=preview)
    previous = parent.grab_current()
    dialog.wait_visibility()
    dialog.grab_set()
    parent.wait_window(dialog)
    if previous is not None and previous.winfo_exists():
        previous.grab_set()
    return dialog.result
