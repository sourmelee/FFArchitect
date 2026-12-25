"""Searchable database browser backed by FFOracle, with one form per record."""
from __future__ import annotations

import json
import hashlib
import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk

from PIL import ImageTk
from ffd.characters.parser import parse_chara_set_android
from ffd.services.tables import SPECS, _links

from .database_fields import FIELDS, TABLES as FIELD_TABLES, body_offset, source_file
from .graphics import fit_image
from ...core.mask_dialog import open_mask
from ...core.themes import bold_font
from .pickers import choose_into
from .annotations import label as annotation_label
from .records import ADDABLE, WORDS

TABLE_GROUPS = (
    ("Characters", (("characters", "Characters"), ("jobs", "Jobs"))),
    ("Equipment", (("items", "Items and equipment"),)),
    ("Skills", (("magic", "Magic"), ("abilities", "Abilities"), ("commands", "Commands"))),
    ("Battles", (("monsters", "Monsters"),)),
)
TABLES = tuple(table for _, tables in TABLE_GROUPS for table in tables)


def display_name(row, character_names=()):
    if isinstance(row, dict):
        ident = row["id"]
        record = character_names[ident] if 0 <= ident < len(character_names) else {}
        return record.get("en") or row.get("name") or f"Unnamed {ident}"
    return row.name or f"Unnamed {row.id}"


def named_choices(app, table, minimum, maximum):
    if table == "characters":
        raw = app.assets.get("chara_set.dat")
        if raw is None:
            raise ValueError("Missing chara_set.dat")
        rows = parse_chara_set_android(raw)
    else:
        rows = app.context.rows(table)
    if not rows:
        raise ValueError(f"No {table} records available")
    choices = {}
    for row in rows:
        ident = row["id"] if isinstance(row, dict) else row.id
        if minimum <= ident <= maximum:
            choices[annotation_label(getattr(app, "project", None), f"asset:{table}:{ident}", display_name(row, app.character_names), ident)] = ident
    return choices


def choice_value(value, choices):
    if choices is not None and value in choices:
        return choices[value]
    return int(value)


def bind_form_scroll(canvas, widget, focus=False):
    def scroll(event):
        steps = -1 if event.num == 4 else 1 if event.num == 5 else -int(event.delta / 120)
        if steps:
            canvas.yview_scroll(steps * 3, "units")
        return "break"

    def reveal(_event):
        bounds = canvas.bbox("all")
        if not bounds or bounds[3] <= bounds[1]:
            return
        top, bottom = canvas.canvasy(0), canvas.canvasy(canvas.winfo_height())
        y = widget.winfo_rooty() - canvas.winfo_rooty() + top
        end = y + widget.winfo_height()
        if y < top or end > bottom:
            target = y if y < top else end - canvas.winfo_height()
            canvas.yview_moveto(max(0, (target - bounds[1]) / (bounds[3] - bounds[1])))

    widget.bind("<MouseWheel>", scroll)
    widget.bind("<Button-4>", scroll)
    widget.bind("<Button-5>", scroll)
    if focus:
        widget.bind("<FocusIn>", reveal)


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
        self.title("Database")
        self.geometry("1180x760")
        self.minsize(720,480)
        self.views = {}
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.groups = {}
        self.section_groups = {}
        for group, tables in TABLE_GROUPS:
            container = ttk.Frame(self.notebook)
            self.notebook.add(container,text=group)
            tabs = ttk.Notebook(container)
            tabs.pack(fill="both",expand=True,padx=4,pady=4)
            self.groups[group] = (container,tabs)
            for key, _label in tables:
                self.section_groups[key] = group
        for key, label in TABLES:
            tabs = self.groups[self.section_groups[key]][1]
            frame = ttk.Frame(tabs, padding=8)
            tabs.add(frame, text=label)
            search = tk.StringVar()
            header = ttk.Frame(frame)
            header.pack(fill="x")
            ttk.Label(header, text=f"Search {label.lower()} by name or ID").pack(side="left")
            ttk.Entry(header, textvariable=search).pack(side="left", fill="x", expand=True, padx=8)
            ttk.Button(header, text="Clear", command=lambda v=search: v.set("")).pack(side="left")
            summary = tk.StringVar(value="Select this section to load records.")
            ttk.Label(frame, textvariable=summary).pack(anchor="w", pady=4)
            new_button = delete_button = None
            if key in ADDABLE:
                bar = ttk.Frame(frame)
                bar.pack(fill="x", pady=(0, 4))
                new_button = ttk.Button(bar, text=f"New {WORDS[key][0]}...", command=lambda k=key: self.new_record(k))
                new_button.pack(side="left")
                delete_button = ttk.Button(bar, text="Delete", state="disabled", command=lambda k=key: self.delete_record(k))
                delete_button.pack(side="left", padx=4)
                ttk.Label(bar, text="A new one is a copy of the selected one.").pack(side="left", padx=4)
            panes = ttk.Panedwindow(frame, orient="horizontal")
            panes.pack(fill="both", expand=True)
            list_frame = ttk.Frame(panes)
            detail_frame = ttk.Frame(panes)
            panes.add(list_frame, weight=1)
            panes.add(detail_frame, weight=5)
            rows = tk.Listbox(list_frame, exportselection=False)
            scroll = ttk.Scrollbar(list_frame, orient="vertical", command=rows.yview)
            rows.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            rows.pack(fill="both", expand=True)
            raw = tk.BooleanVar(value=False)
            tools = ttk.Frame(detail_frame)
            tools.pack(fill="x")
            raw_check = ttk.Checkbutton(tools, text="Decoded record as text", variable=raw,
                                        command=lambda k=key: self.show_raw(k))
            ttk.Button(tools, text="Where used...", command=lambda k=key: self.show_usages(k)).pack(side="left", padx=(0, 4))
            if key == "monsters":
                ttk.Button(tools, text="What it does in battle...", command=self.open_behaviour).pack(side="left", padx=(0, 4))
            if key in ("magic", "commands", "monsters"):
                ttk.Button(tools, text="Battle script...",
                           command=lambda k=key: self.open_script(k)).pack(side="left")
            preview_row = ttk.Frame(detail_frame)
            preview_row.pack(fill="x")
            preview = ttk.Label(preview_row)
            preview.pack(side="left", padx=4)
            preview_text = tk.StringVar(value="Select a record for its graphic.")
            ttk.Label(preview_row, textvariable=preview_text, wraplength=300).pack(side="left")
            character_choice = None
            character_combo = None
            if key == "jobs":
                character_row = ttk.Frame(detail_frame)
                character_row.pack(fill="x", pady=4)
                ttk.Label(character_row, text="Preview as character").pack(side="left")
                character_choice = tk.StringVar()
                character_combo = ttk.Combobox(character_row, textvariable=character_choice, state="readonly")
                character_combo.pack(side="left", fill="x", expand=True, padx=4)
                character_combo.bind("<<ComboboxSelected>>", lambda _event: self.show_row("jobs"))
            links = tk.Listbox(detail_frame, height=3, exportselection=False)
            ttk.Button(detail_frame, text="Open selected related record",
                       command=lambda k=key: self.open_link(k)).pack(side="bottom", anchor="w")
            links.pack(side="bottom", fill="x")
            heading = tk.StringVar()
            ttk.Label(detail_frame, textvariable=heading, font=bold_font(self),
                      wraplength=620, justify="left").pack(anchor="w", pady=(2, 0))
            text_frame = ttk.Frame(detail_frame)
            text = tk.Text(text_frame, wrap="word", state="disabled", height=8)
            text_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=text_scroll.set)
            text_scroll.pack(side="right", fill="y")
            text.pack(fill="both", expand=True)
            form_frame = ttk.Frame(detail_frame)
            form_frame.pack(fill="both", expand=True)
            self.views[key] = {"new": new_button, "delete": delete_button, "frame": frame, "search": search, "summary": summary, "rows": rows,
                               "heading": heading, "form": None, "form_frame": form_frame, "text_frame": text_frame,
                               "raw_check": raw_check, "shown": None,
                               "text": text, "raw": raw, "data": None, "visible": [],
                               "links": links, "targets": [], "preview": preview, "preview_text": preview_text,
                               "character_choice": character_choice, "character_combo": character_combo}
            search.trace_add("write", lambda *_args, k=key: self.filter_rows(k))
            rows.bind("<<ListboxSelect>>", lambda _event, k=key: self.show_row(k))
        self.battle_tools = {}
        battle_tabs = self.groups["Battles"][1]
        for key, title, note, action in (
            ("formations","Formations","Choose the monsters of every battle, place them, and make new battles.",self.open_formations),
            ("animations","Animations","Inspect battle animation banks, records, sequences, keyframes, sprite parts and preview playback.",self.open_animations),
            ("effects","Effects","Inspect native effect layers, channels, keyframes, interpolation, loops and value records.",self.open_effects),
            ("backgrounds","Backgrounds","Search and preview extracted battle background IDs and variants. No runtime association is inferred.",self.open_backgrounds),
            ("textures","Textures","Search extracted character, monster, background and system image families.",self.open_textures),
        ):
            frame = ttk.Frame(battle_tabs,padding=16)
            battle_tabs.add(frame,text=title)
            self.battle_tools[key] = frame
            self.section_groups[key] = "Battles"
            ttk.Label(frame,text=f"Battle {title.lower()}",font=("TkDefaultFont",14,"bold")).pack(anchor="w",pady=(0,8))
            ttk.Label(frame,text=note,wraplength=550).pack(anchor="w",pady=(0,12))
            ttk.Button(frame,text=f"Open {title.lower()} workspace...",command=action).pack(anchor="w")
            ttk.Label(frame,text="Experimental inspection tools; no native archive writes.",wraplength=550).pack(anchor="w",pady=8)
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab)
        for _,tabs in self.groups.values():
            tabs.bind("<<NotebookTabChanged>>",self.on_tab)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.set_advanced(bool(getattr(parent, "advanced", None) and parent.advanced.get()))
        self.load("characters")

    def set_advanced(self, advanced):
        """Technical detail: byte offsets, confidence labels and the decoded record as text."""
        for key, view in self.views.items():
            if advanced:
                view["raw_check"].pack(side="right")
            else:
                view["raw_check"].pack_forget()
                if view["raw"].get():
                    view["raw"].set(False)
                    self.show_raw(key)
            if view["form"] is not None:
                view["form"].set_advanced(advanced)

    def show_raw(self, key):
        view = self.views[key]
        if view["raw"].get():
            view["form_frame"].pack_forget()
            view["text_frame"].pack(fill="both", expand=True)
        else:
            view["text_frame"].pack_forget()
            view["form_frame"].pack(fill="both", expand=True)
        self.show_row(key)

    def form(self, key):
        view = self.views[key]
        if view["form"] is None:
            from .database_forms import RecordForm
            view["form"] = RecordForm(view["form_frame"], self, key)
            view["form"].pack(fill="both", expand=True)
        return view["form"]

    def has_form_draft(self):
        return any(view["form"] is not None and view["form"].has_draft() for view in self.views.values())

    def fill_form(self, key, row):
        """Load the selected record into the table's form; say why when it cannot be edited."""
        view = self.views[key]
        ident = row["id"] if isinstance(row, dict) else row.id
        form = self.form(key)
        project = self.parent.project
        try:
            filename = source_file(key)
            source = (project.source / filename).read_bytes()
            values = project.database_values(key, ident)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            form.clear(f"This record has no editable fields: {exc}")
            return
        operation = "fixed_character_fields" if filename == "chara_set.dat" else "fixed_database_fields"
        writable = project.android.writable and operation in project.android.operations
        texts = None
        if project.android.writable and "record_texts" in project.android.operations:
            try:
                texts = project.record_text(key, ident)
            except (OSError, ValueError):
                texts = None                      # this source has no names to change
        form.load(ident, values, hashlib.sha256(source).hexdigest(), writable, texts=texts)

    # ---- new records --------------------------------------------------------------------
    def selected_id(self, key):
        view = self.views[key]
        selection = view["rows"].curselection()
        if not selection:
            return None
        row = view["visible"][selection[0]]
        return row["id"] if isinstance(row, dict) else row.id

    def new_record(self, key, answer=None):
        ident, form = self.selected_id(key), self.views[key]["form"]
        if ident is None:
            self.views[key]["summary"].set("Select the record to copy first.")
            return None
        if form is not None and form.has_draft() and not messagebox.askyesno(
                "Unapplied database fields", "Discard unapplied changes to the selected record?", parent=self):
            return None
        if form is not None:
            form.original = None
        made = self.parent.new_record(key, ident, self, answer)
        if made is not None:
            self.select_record(key, made)
        else:
            self.show_row(key)
        return made

    def delete_record(self, key):
        ident = self.selected_id(key)
        if ident is not None and self.is_new(key, ident):
            self.parent.delete_record(key, ident, self)

    def is_new(self, key, ident) -> bool:
        try:
            return key in ADDABLE and self.parent.project.is_new_record(key, ident)
        except (OSError, ValueError):
            return False

    def reload(self):
        """Names or records changed: read the tables again, and show the same records."""
        for key, view in self.views.items():
            shown = self.selected_id(key)
            if view["form"] is not None:
                draft = view["form"].has_draft()
                view["form"].destroy()            # its lists of names are old ones
                view["form"] = None
                if draft:
                    view["summary"].set("Unapplied changes were discarded because names changed.")
            if view["data"] is None:
                continue
            view["data"] = None
            self.load(key)
            for row, record in enumerate(view["visible"]):
                if shown is not None and (record["id"] if isinstance(record, dict) else record.id) == shown:
                    view["rows"].selection_set(row)
                    view["rows"].see(row)
                    self.show_row(key)

    def close(self):
        windows = [window for window in self.parent.database_edit_windows
                   if window.winfo_exists() and window.browser is self]
        if any(window.has_draft() for window in windows) or self.has_form_draft():
            if not messagebox.askyesno("Unapplied database fields",
                                       "Discard unapplied database field changes?", parent=self):
                return
        self.destroy()

    def select_section(self,key):
        container,tabs = self.groups[self.section_groups[key]]
        self.notebook.select(container)
        frame = self.views[key]["frame"] if key in self.views else self.battle_tools[key]
        tabs.select(frame)
        if key in self.views:
            self.load(key)

    def select_record(self, key, ident):
        """Show one record of a table, clearing a search that hides it."""
        self.select_section(key)
        view = self.views[key]
        view["search"].set("")
        for row, record in enumerate(view["visible"]):
            if (record["id"] if isinstance(record, dict) else record.id) == ident:
                view["rows"].selection_clear(0, "end")
                view["rows"].selection_set(row)
                view["rows"].see(row)
                self.show_row(key)
                return True
        raise ValueError(f"Record {ident} is not in this table")

    def show_usages(self, key):
        """Find usages of the selected record."""
        view = self.views[key]
        selection = view["rows"].curselection()
        if selection:
            record = view["visible"][selection[0]]
            self.parent.open_usages((key, record["id"] if isinstance(record, dict) else record.id))

    def on_tab(self, _event=None):
        active = self.notebook.select()
        for container,tabs in self.groups.values():
            if str(container) == active:
                selected = tabs.select()
                for key,view in self.views.items():
                    if str(view["frame"]) == selected:
                        self.load(key)
                        return

    def open_formations(self):
        self.parent.open_battles()

    def browse_source_images(self, families=None):
        from .asset_gallery import choose_asset
        try:
            choose_asset(self,self.parent,families=families,title="Browse extracted source images")
        except (OSError,ValueError,KeyError,IndexError) as exc:
            messagebox.showerror("Source images",str(exc),parent=self)

    def open_backgrounds(self):
        self.browse_source_images({"btlbg"})

    def open_textures(self):
        self.browse_source_images()

    def open_effects(self):
        from .battle_effect_browser import BattleEffectBrowser
        try:
            BattleEffectBrowser(self,self.parent)
        except (OSError,ValueError,KeyError,IndexError) as exc:
            messagebox.showerror("Battle effects",str(exc),parent=self)

    def open_animations(self):
        from .battle_animation_browser import BattleAnimationBrowser
        try:
            BattleAnimationBrowser(self,self.parent)
        except (OSError,ValueError,KeyError,IndexError) as exc:
            messagebox.showerror("Battle animations",str(exc),parent=self)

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
                jobs = self.views["jobs"]
                jobs["characters"] = {
                    f"{row['id']}: {display_name(row, self.parent.character_names)}": row for row in data
                }
                choices = tuple(jobs["characters"])
                jobs["character_combo"].configure(values=choices)
                jobs["character_choice"].set(choices[0] if choices else "")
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
        if view["form"] is not None and not view["form"].has_draft():
            view["heading"].set("")
            view["form"].clear("Select a record.")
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
                rows.insert("end", f"{ident}: {name}{' · new' if self.is_new(key, ident) else ''}")
        view["visible"] = visible
        view["summary"].set(f"{len(visible)} of {len(view['data'])} records")

    def show_row(self, key):
        view = self.views[key]
        selection = view["rows"].curselection()
        view["links"].delete(0, "end")
        view["targets"] = []
        if view["delete"] is not None:
            chosen = self.selected_id(key)
            view["delete"].configure(state="normal" if chosen is not None and self.is_new(key, chosen) else "disabled")
        if not selection:
            self.parent.set_text(view["text"], "")
            view["heading"].set("")
            if view["form"] is not None:
                view["form"].clear("Select a record.")
            view["preview"].configure(image="")
            view["preview"].image = None
            view["preview_text"].set("Select a record for its graphic.")
            return
        row = view["visible"][selection[0]]
        ident = row["id"] if isinstance(row, dict) else row.id
        form = view["form"]
        if form is not None and form.has_draft() and form.ident != ident:
            if not messagebox.askyesno("Unapplied database fields",
                                       "Discard unapplied changes to the previous record?", parent=self):
                previous = next((i for i, other in enumerate(view["visible"])
                                 if (other["id"] if isinstance(other, dict) else other.id) == form.ident), None)
                view["rows"].selection_clear(0, "end")
                if previous is not None:
                    view["rows"].selection_set(previous)
                return
        view["heading"].set(f"{ident}: {display_name(row, self.parent.character_names)}")
        if form is None or not (form.has_draft() and form.ident == ident):
            self.fill_form(key, row)
        try:
            row = self.effective_row(key, row)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.parent.set_text(view["text"], f"Could not load edited record: {exc}")
            view["preview"].configure(image="")
            view["preview"].image = None
            view["preview_text"].set("No preview: source changed or record unavailable.")
            return
        try:
            if key == "jobs":
                character = view.get("characters", {}).get(view["character_choice"].get())
                image, description = self.parent.graphics.database(key, row, character)
            else:
                image, description = self.parent.graphics.database(key, row)
            photo = ImageTk.PhotoImage(fit_image(image, 128, 128), master=view["preview"])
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

    def effective_row(self, key, row):
        project = self.parent.project
        if not project.database_edits:
            return row
        if key == "characters":
            data = project.effective_database_file("chara_set.dat")
            return parse_chara_set_android(data)[row["id"]]
        data = project.effective_database_file("boot_data.dat")
        start = body_offset(data, key, row.id)
        body = data[start:start + FIELD_TABLES[key][1]]
        fields = SPECS[key].decode(body)
        return replace(row, body=body, fields=fields, links=_links(key, fields, {}))

    def edit_fields(self, key):
        view = self.views[key]
        selection = view["rows"].curselection()
        if not selection:
            view["summary"].set("Select a record before editing its fields.")
            return
        row = view["visible"][selection[0]]
        ident = row["id"] if isinstance(row, dict) else row.id
        try:
            path = self.parent.project.source / source_file(key)
            source = path.read_bytes()
            values = self.parent.project.database_values(key, ident)
            if source != path.read_bytes():
                raise ValueError("Source database changed while opening the editor")
            DatabaseFieldsDialog(self, key, ident, display_name(row, self.parent.character_names),
                                 values, hashlib.sha256(source).hexdigest())
        except (OSError, ValueError, KeyError, IndexError) as exc:
            messagebox.showerror("Cannot edit record", str(exc), parent=self)

    def open_behaviour(self):
        view = self.views["monsters"]
        selection = view["rows"].curselection()
        if not selection:
            view["summary"].set("Select a record first.")
            return
        row = view["visible"][selection[0]]
        self.parent.open_behaviours(row["id"] if isinstance(row, dict) else row.id)

    def open_script(self, key):
        from .battle_script_viewer import BattleScriptViewer
        from .battle_scripts import record_script
        view = self.views[key]
        selection = view["rows"].curselection()
        if not selection:
            view["summary"].set("Select a record first.")
            return
        row = view["visible"][selection[0]]
        linked = record_script(key, row.id, bytes(row.body))
        scripts = [(f"{row.name or key} #{row.id}", *linked)] if linked else []
        BattleScriptViewer(self, self.parent, scripts, f"Battle script: {row.name or key} #{row.id}")

    def open_link(self, key):
        view = self.views[key]
        selection = view["links"].curselection()
        if not selection:
            view["summary"].set("Select a related record first.")
            return
        table, ident = view["targets"][selection[0]]
        target = self.views[table]
        self.select_section(table)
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


class DatabaseFieldsDialog(tk.Toplevel):
    def __init__(self, browser, table, ident, name, values, source_hash):
        super().__init__(browser)
        self.browser, self.table, self.ident, self.original = browser, table, ident, values
        self.project = browser.parent.project
        self.source_hash = source_hash
        self.title(f"Edit {table}: {name} (#{ident})")
        self.transient(browser)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Only listed fields are editable; other bytes are preserved.",
                  wraplength=450).pack(anchor="w")
        fields_frame = ttk.Frame(frame)
        fields_frame.pack(fill="both", expand=True, pady=(6, 0))
        canvas = tk.Canvas(fields_frame, width=450, height=350, highlightthickness=0)
        scrollbar = ttk.Scrollbar(fields_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        contents = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=contents, anchor="nw")
        contents.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        bind_form_scroll(canvas, canvas)
        bind_form_scroll(canvas, contents)
        self.values = {}
        self.choices = {}
        references = {}
        unavailable = []
        for i, field in enumerate(FIELDS[table]):
            label = ttk.Label(contents, text=f"{field.label} ({field.minimum}–{field.maximum})")
            label.grid(row=i, column=0, sticky="w", padx=(0, 12), pady=2)
            bind_form_scroll(canvas, label)
            variable = tk.StringVar(value=str(values[i]))
            self.values[i] = variable
            choices = None
            if field.reference:
                try:
                    cache_key = (field.reference, field.minimum, field.maximum)
                    if cache_key not in references:
                        references[cache_key] = named_choices(browser.parent, *cache_key)
                    choices = references[cache_key]
                except (OSError, ValueError, KeyError, IndexError) as exc:
                    if not any(item.startswith(field.reference + ":") for item in unavailable):
                        unavailable.append(f"{field.reference}: {exc}")
                    references[cache_key] = None
                if choices:
                    if "0 = none" in field.label:
                        choices = {"0: None": 0, **{label: number for label, number in choices.items()
                                                   if number != 0}}
                    variable.set(next((label for label, number in choices.items()
                                       if number == values[i]), str(values[i])))
                    control = ttk.Combobox(contents, textvariable=variable, values=tuple(choices), width=28)
                else:
                    control = ttk.Entry(contents, textvariable=variable, width=16)
            else:
                control = ttk.Entry(contents, textvariable=variable, width=16)
            control.grid(row=i, column=1, sticky="ew", pady=2)
            bind_form_scroll(canvas, control, focus=True)
            if field.bit_labels:
                button = ttk.Button(contents, text="Choose...",
                                    command=lambda var=variable, f=field:
                                    open_mask(self, var, f.bit_labels, f.size * 8, f.signed))
                button.grid(row=i, column=2, padx=4)
                bind_form_scroll(canvas, button, focus=True)
            if choices and not field.bit_labels:
                button = ttk.Button(contents, text="Browse...",
                                    command=lambda var=variable, opts=choices, title=field.label:
                                    choose_into(self, title, var, opts))
                button.grid(row=i, column=2, padx=4)
                bind_form_scroll(canvas, button, focus=True)
            self.choices[i] = choices
        if unavailable:
            ttk.Label(frame, text=f"Names unavailable ({'; '.join(unavailable)}); enter an ID.",
                      wraplength=450).pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right", padx=4)
        ttk.Button(buttons, text="Apply", command=self.apply).pack(side="right")
        self.initial_values = {i: variable.get() for i, variable in self.values.items()}
        self.protocol("WM_DELETE_WINDOW", self.close)
        app = browser.parent
        app.database_edit_windows = [window for window in app.database_edit_windows if window.winfo_exists()]
        app.database_edit_windows.append(self)

    def has_draft(self):
        return any(variable.get() != self.initial_values[i] for i, variable in self.values.items())

    def close(self):
        if (not self.has_draft()
                or messagebox.askyesno("Unapplied database fields",
                                       "Discard unapplied database field changes?", parent=self)):
            self.destroy()

    def apply(self):
        try:
            if self.browser.parent.project is not self.project:
                raise ValueError("Project changed since this dialog was opened")
            try:
                new = {i: choice_value(value.get(), self.choices[i]) for i, value in self.values.items()}
            except ValueError as exc:
                raise ValueError("Enter a whole number in each field") from exc
            if new != self.original:
                self.browser.parent.project.set_database_values(
                    self.table, self.ident, new, expected_current=self.original, expected_hash=self.source_hash)
                self.browser.parent.remember(("database", self.table, (self.ident, self.source_hash),
                                              self.original, new))
                self.browser.show_row(self.table)
                self.browser.parent.status.set(f"Updated {self.table} record #{self.ident}")
            self.destroy()
        except (OSError, ValueError, KeyError, IndexError) as exc:
            messagebox.showerror("Cannot apply fields", str(exc), parent=self)
