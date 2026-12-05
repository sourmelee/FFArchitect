"""Read-only, searchable database browser backed by FFOracle."""
from __future__ import annotations

import json
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk
from ffd.characters.parser import parse_chara_set_android

from .graphics import fit_image

TABLES = (
    ("characters", "Characters"), ("jobs", "Jobs"), ("items", "Items"),
    ("magic", "Magic"), ("abilities", "Abilities"), ("commands", "Commands"),
    ("monsters", "Monsters"),
)


def display_name(row, character_names=()):
    if isinstance(row, dict):
        ident = row["id"]
        record = character_names[ident] if 0 <= ident < len(character_names) else {}
        return record.get("en") or row.get("name") or f"Unnamed {ident}"
    return row.name or f"Unnamed {row.id}"


def row_details(row, character_names=()):
    if isinstance(row, dict):
        data = dict(row)
        data["source_name"] = data.pop("name", "")
        data["name"] = display_name(row, character_names)
        return data
    return {"id": row.id, "name": row.name, "source_name": row.jp,
            "description": row.desc, **row.fields}


class DatabaseBrowser(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("Database - read-only")
        self.geometry("900x650")
        self.views = {}
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)
        for key, label in TABLES:
            frame = ttk.Frame(self.notebook, padding=8)
            self.notebook.add(frame, text=label)
            search = tk.StringVar()
            header = ttk.Frame(frame)
            header.pack(fill="x")
            ttk.Label(header, text=f"Search {label.lower()} by name or ID").pack(side="left")
            ttk.Entry(header, textvariable=search).pack(side="left", fill="x", expand=True, padx=8)
            ttk.Button(header, text="Clear", command=lambda v=search: v.set("")).pack(side="left")
            summary = tk.StringVar(value="Select this section to load records.")
            ttk.Label(frame, textvariable=summary).pack(anchor="w", pady=4)
            ttk.Label(frame, text="Select a record to inspect its fields and available related records.").pack(anchor="w")
            panes = ttk.Panedwindow(frame, orient="horizontal")
            panes.pack(fill="both", expand=True)
            list_frame = ttk.Frame(panes)
            detail_frame = ttk.Frame(panes)
            panes.add(list_frame, weight=1)
            panes.add(detail_frame, weight=3)
            rows = tk.Listbox(list_frame, exportselection=False)
            scroll = ttk.Scrollbar(list_frame, orient="vertical", command=rows.yview)
            rows.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            rows.pack(fill="both", expand=True)
            raw = tk.BooleanVar(value=False)
            ttk.Checkbutton(detail_frame, text="Show raw fields (JSON)", variable=raw,
                            command=lambda k=key: self.show_row(k)).pack(anchor="w")
            preview_row = ttk.Frame(detail_frame)
            preview_row.pack(fill="x")
            preview = ttk.Label(preview_row)
            preview.pack(side="left", padx=4)
            preview_text = tk.StringVar(value="Select a record for its graphic.")
            ttk.Label(preview_row, textvariable=preview_text, wraplength=300).pack(side="left")
            links = tk.Listbox(detail_frame, height=3, exportselection=False)
            ttk.Button(detail_frame, text="Open selected related record",
                       command=lambda k=key: self.open_link(k)).pack(side="bottom", anchor="w")
            links.pack(side="bottom", fill="x")
            text = tk.Text(detail_frame, wrap="word", state="disabled")
            text_scroll = ttk.Scrollbar(detail_frame, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=text_scroll.set)
            text_scroll.pack(side="right", fill="y")
            text.pack(fill="both", expand=True)
            self.views[key] = {"frame": frame, "search": search, "summary": summary, "rows": rows,
                               "text": text, "raw": raw, "data": None, "visible": [],
                               "links": links, "targets": [], "preview": preview, "preview_text": preview_text}
            search.trace_add("write", lambda *_args, k=key: self.filter_rows(k))
            rows.bind("<<ListboxSelect>>", lambda _event, k=key: self.show_row(k))
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab)
        self.load("characters")

    def on_tab(self, _event=None):
        selected = self.notebook.select()
        for key, view in self.views.items():
            if str(view["frame"]) == selected:
                self.load(key)
                return

    def load(self, key):
        view = self.views[key]
        if view["data"] is not None:
            return
        try:
            if key == "characters":
                raw = self.parent.assets.get("chara_set.dat")
                if raw is None:
                    raise ValueError("Missing chara_set.dat")
                data = parse_chara_set_android(raw)
                if not data:
                    raise ValueError("No character records could be parsed from chara_set.dat")
            else:
                data = self.parent.context.rows(key)
            view["data"] = data
            self.filter_rows(key)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            view["summary"].set(f"Could not load {key}: {exc}")

    def filter_rows(self, key):
        view = self.views[key]
        rows = view["rows"]
        rows.delete(0, "end")
        self.parent.set_text(view["text"], "")
        view["links"].delete(0, "end")
        view["targets"] = []
        view["preview"].configure(image="")
        view["preview"].image = None
        view["preview_text"].set("Select a record for its graphic.")
        if view["data"] is None:
            return
        query = view["search"].get().strip().casefold()
        visible = []
        for row in view["data"]:
            ident = row["id"] if isinstance(row, dict) else row.id
            name = display_name(row, self.parent.character_names)
            if query in f"{ident} {name}".casefold():
                visible.append(row)
                rows.insert("end", f"{ident}: {name}")
        view["visible"] = visible
        view["summary"].set(f"{len(visible)} of {len(view['data'])} records - read-only")

    def show_row(self, key):
        view = self.views[key]
        selection = view["rows"].curselection()
        view["links"].delete(0, "end")
        view["targets"] = []
        if not selection:
            self.parent.set_text(view["text"], "")
            view["preview"].configure(image="")
            view["preview"].image = None
            view["preview_text"].set("Select a record for its graphic.")
            return
        row = view["visible"][selection[0]]
        try:
            image, description = self.parent.graphics.database(key, row)
            photo = ImageTk.PhotoImage(fit_image(image, 128, 128))
            view["preview"].configure(image=photo)
            view["preview"].image = photo
            view["preview_text"].set(description)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            view["preview"].configure(image="")
            view["preview"].image = None
            view["preview_text"].set(f"No preview: {exc}")
        data = row_details(row, self.parent.character_names)
        if isinstance(row, dict):
            links = []
            if row.get("job", 0) > 0:
                links.append(("starting job", "jobs", row["job"]))
            for label, ident in zip(("right hand", "left hand", "head", "body", "accessory"),
                                    row.get("equipment", ())):
                if ident > 0:
                    links.append((label, "items", ident))
        else:
            links = row.links
        for label, table, ident in links:
            if table in self.views:
                view["links"].insert("end", f"{label} - {table} #{ident}")
                view["targets"].append((table, ident))
        if view["raw"].get():
            if not isinstance(row, dict):
                data["body_hex"] = row.body.hex()
            text = json.dumps(data, indent=2, ensure_ascii=False, default=str)
        else:
            text = "\n\n".join(f"{key.replace('_', ' ').capitalize()}: {format_value(value)}"
                               for key, value in data.items())
        self.parent.set_text(view["text"], text)

    def open_link(self, key):
        view = self.views[key]
        selection = view["links"].curselection()
        if not selection:
            view["summary"].set("Select a related record first.")
            return
        table, ident = view["targets"][selection[0]]
        target = self.views[table]
        self.notebook.select(target["frame"])
        self.load(table)
        if target["data"] is None:
            return
        target["search"].set("")
        for index, row in enumerate(target["visible"]):
            if (row["id"] if isinstance(row, dict) else row.id) == ident:
                target["rows"].selection_clear(0, "end")
                target["rows"].selection_set(index)
                target["rows"].see(index)
                self.show_row(table)
                return
        target["summary"].set(f"Related record #{ident} was not found.")


def format_value(value):
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value) if value is not None else ""
