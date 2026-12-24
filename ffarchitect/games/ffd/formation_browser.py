"""Read-only formation inspection and bank-scoped selection."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from PIL import ImageTk
from .annotations import display
from .graphics import fit_image
from .formation_draft import FormationDraft, drag_coordinates, MAX_FORM_BYTES
from .formation_layout import preview_member_patch
from ...core.library_store import bounded_bytes
from .asset_gallery import choose_asset


def layout_points(enemies, width=420, height=230, padding=24):
    """Fit native coordinates for inspection, not runtime rendering."""
    if not enemies:
        return []
    xs, ys = [e["x"] for e in enemies], [e["y"] for e in enemies]
    scale = min((width-2*padding)/max(1, max(xs)-min(xs)),
                (height-2*padding)/max(1, max(ys)-min(ys)))
    cx, cy = (max(xs)+min(xs))/2, (max(ys)+min(ys))/2
    return [(round(width/2+(x-cx)*scale), round(height/2+(y-cy)*scale))
            for x, y in zip(xs, ys)]


def native_points(enemies, width=420, height=230, scale=1):
    """Fixed-scale inspection coordinates with an explicit centered origin.

    This is not a claim about the native battle camera or sprite anchors.
    Out-of-viewport points remain outside rather than being silently clamped.
    """
    if scale not in (0.25, 0.5, 1, 2, 4):
        raise ValueError("Unsupported formation preview scale")
    return [(round(width/2+e["x"]*scale), round(height/2+e["y"]*scale))
            for e in enemies]


class FormationBrowser(tk.Toplevel):
    def __init__(self, parent, app, catalogue, current="", select=False):
        super().__init__(parent)
        self.app, self.project = app, app.project
        self.catalogue, self.result = dict(catalogue), None
        self.select_mode = select
        self.draft = None
        self.draft_label = None
        self.draft_undo = []
        self.draft_redo = []
        self.drag_start = None
        self.background_stem = None
        self.background_photo = None
        self.title("Battle formation browser")
        self.transient(parent)
        self.geometry("1000x740")
        self.minsize(650, 420)
        self.rows = {}
        try:
            self.rows = {r.id: r for r in app.context.rows("monsters")}
        except (OSError, ValueError, KeyError, IndexError):
            pass
        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Search encounter names, enemy composition or bank:ID").pack(anchor="w")
        self.query = tk.StringVar()
        search = ttk.Entry(outer, textvariable=self.query)
        search.pack(fill="x", pady=4)
        panes = ttk.Panedwindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes), ttk.Frame(panes)
        panes.add(left, weight=2)
        panes.add(right, weight=3)
        self.listbox = tk.Listbox(left, exportselection=False)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.listbox.pack(fill="both", expand=True)
        self.detail = ttk.Label(right, wraplength=480)
        self.detail.pack(anchor="w")
        controls = ttk.Frame(right)
        controls.pack(fill="x", pady=4)
        self.layout_mode = tk.StringVar(value="Fit members")
        ttk.Label(controls,text="Layout").pack(side="left")
        mode = ttk.Combobox(controls,textvariable=self.layout_mode,
                            values=("Fit members","Native coordinates"),state="readonly",width=19)
        mode.pack(side="left",padx=4)
        mode.bind("<<ComboboxSelected>>",lambda _event:self.draw_layout())
        self.scale = tk.StringVar(value="1")
        ttk.Label(controls,text="Scale").pack(side="left")
        zoom = ttk.Combobox(controls,textvariable=self.scale,
                            values=("0.25","0.5","1","2","4"),state="readonly",width=5)
        zoom.pack(side="left",padx=4)
        zoom.bind("<<ComboboxSelected>>",lambda _event:self.draw_layout())
        self.show_sheets = tk.BooleanVar(value=True)
        ttk.Checkbutton(controls,text="Sheets",variable=self.show_sheets,
                        command=self.draw_layout).pack(side="left")
        bg_controls = ttk.Frame(right)
        bg_controls.pack(fill="x",pady=(0,4))
        ttk.Button(bg_controls,text="Background...",command=self.choose_background).pack(side="left")
        ttk.Button(bg_controls,text="Clear",command=self.clear_background).pack(side="left",padx=4)
        ttk.Button(bg_controls,text="Battle scripts...",command=self.open_scripts).pack(side="left",padx=4)
        if not select:
            ttk.Button(bg_controls,text="Playtest",command=self.playtest).pack(side="left",padx=4)
        self.background_note = tk.StringVar(value="No reference background")
        ttk.Label(bg_controls,textvariable=self.background_note,wraplength=230).pack(side="left")
        self.canvas = tk.Canvas(right, width=420, height=230, background="#252a32")
        self.canvas.pack(anchor="w")
        self.canvas.bind("<Button-1>",self.select_member_at)
        self.canvas.bind("<B1-Motion>",self.drag_preview)
        self.canvas.bind("<ButtonRelease-1>",self.finish_drag)
        self.layout_note = tk.StringVar()
        ttk.Label(right,textvariable=self.layout_note,wraplength=480).pack(anchor="w")
        self.layout_images = []
        self.layout_members = []
        self.thumbnail_cache = {}
        self.sheet_cache = {}
        self.detail_tabs = ttk.Notebook(right)
        self.detail_tabs.pack(fill="both", expand=True)
        members_tab = ttk.Frame(self.detail_tabs)
        self.detail_tabs.add(members_tab, text="Members")
        self.members = ttk.Treeview(members_tab, columns=("enemy", "xy", "flags"), show="headings", height=5)
        for k, title, size in (("enemy", "Enemy [ID]", 210), ("xy", "Native X,Y", 100), ("flags", "Flags", 65)):
            self.members.heading(k, text=title)
            self.members.column(k, width=size)
        self.members.pack(fill="both", expand=True)
        self.build_references_tab()
        # Reserve the footer before the expanding notebook so short windows
        # clip the tables, not the member preview or draft controls.
        footer = ttk.Frame(right)
        footer.pack(side="bottom", fill="x", before=self.detail_tabs)
        self.sheet = ttk.Label(footer, compound="left", wraplength=400)
        self.sheet.pack(fill="x", pady=4)
        self.members.bind("<<TreeviewSelect>>", self.member_preview)
        if not select:
            draft_controls = ttk.Frame(footer)
            draft_controls.pack(fill="x",pady=4)
            for title, action in (("Start draft",self.start_draft),("Edit member...",self.edit_member),
                                  ("Undo",self.undo_draft),("Redo",self.redo_draft),
                                  ("Validate",self.validate_draft_preview),("Discard",self.discard_draft)):
                ttk.Button(draft_controls,text=title,command=action).pack(side="left",padx=2)
            self.draft_note = tk.StringVar(value="Inspection only. Start a temporary draft to edit members.")
            ttk.Label(footer,textvariable=self.draft_note,wraplength=480).pack(anchor="w")
        buttons = ttk.Frame(outer)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Close" if not select else "Cancel", command=self.close).pack(side="right")
        if select:
            self.accept_button = ttk.Button(buttons, text="Select formation", command=self.accept)
            self.accept_button.pack(side="right", padx=6)
            self.bind("<Return>", self.accept)
            self.listbox.bind("<Double-Button-1>", self.accept)
        self.visible = []
        self.listbox.bind("<<ListboxSelect>>", self.show)
        self.query.trace_add("write", lambda *_: self.refresh())
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.bind("<Escape>", lambda _: self.close())
        self.refresh(current)
        search.focus_set()

    def build_references_tab(self):
        """Encoded map references; scanning is explicit because it reads every map."""
        tab = ttk.Frame(self.detail_tabs, padding=4)
        self.detail_tabs.add(tab, text="References")
        bar = ttk.Frame(tab)
        bar.pack(fill="x")
        ttk.Button(bar, text="Scan maps", command=self.scan_references).pack(side="left")
        if not self.select_mode:
            ttk.Button(bar, text="Open in map editor", command=self.open_reference).pack(side="left", padx=4)
        self.reference_status = tk.StringVar(
            value="Not scanned. Reads every indexed map's header and effective events.")
        ttk.Label(bar, textvariable=self.reference_status, wraplength=380).pack(side="left", padx=6)
        self.reference_note = tk.StringVar(value="")
        ttk.Label(tab, textvariable=self.reference_note, wraplength=560).pack(anchor="w")
        self.references = ttk.Treeview(tab, columns=("kind", "map", "where"), show="headings", height=4)
        for k, title, size in (("kind", "Source", 105), ("map", "Map", 170), ("where", "Location", 260)):
            self.references.heading(k, text=title)
            self.references.column(k, width=size)
        self.references.pack(fill="both", expand=True, pady=4)
        if not self.select_mode:
            self.references.bind("<Double-Button-1>", lambda _event: self.open_reference())
        self.reference_rows = []
        self.reference_index = None
        self.bank_constraints = {}

    def scan_references(self):
        from .encounter_references import scan_formation_references
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the formation browser")
            self.configure(cursor="watch")
            self.update_idletasks()
            index = scan_formation_references(self.project)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            self.reference_status.set(f"Scan failed: {exc}")
            return
        finally:
            if self.winfo_exists():
                self.configure(cursor="")
        self.reference_index = index
        known = {(group, ident) for group, ident, _ in self.catalogue.values()}
        missing = len(index.missing_targets(known))
        status = (f"{len(index.references)} encoded references in {index.maps_scanned} maps; "
                  f"{len(index.indirect())} indirect operands unresolved")
        if missing:
            status += f"; {missing} name an absent candidate formation"
        catalogue = {}
        for group, ident, _ in self.catalogue.values():
            catalogue.setdefault(group, set()).add(ident)
        self.bank_constraints = index.bank_constraints(catalogue)
        misfit = sum(not c.fits_pack_bank for c in self.bank_constraints.values())
        if misfit:
            status += f"; {misfit} map(s) fit another story bank better than their pack group"
        if index.failures:
            status += f"; {len(index.failures)} map(s) could not be read"
        self.reference_status.set(status + ".")
        self.show_references()

    def show_references(self):
        from .catalogs import map_label
        from .encounter_references import AREA
        self.references.delete(*self.references.get_children())
        self.reference_rows = []
        label = self.selected()
        if self.reference_index is None or not label:
            self.reference_note.set("")
            return
        group, ident, _ = self.catalogue[label]
        rows = self.reference_index.for_formation(group, ident)
        for i, ref in enumerate(rows):
            try:
                name = map_label(self.app, ref.map_key)
            except (AttributeError, KeyError):
                name = ref.map_key
            self.references.insert("", "end", iid=str(i), values=(ref.kind, name, ref.location))
        self.reference_rows = list(rows)
        indirect = len(self.reference_index.indirect(group))
        note = (f"{len(rows)} direct reference(s). Bank = map pack group (candidate); the engine "
                f"uses the active story, variable 5:0.")
        constraints = getattr(self, "bank_constraints", {}) or {}
        misfits = sorted({ref.map_key for ref in rows
                          if ref.map_key in constraints and not constraints[ref.map_key].fits_pack_bank})
        if misfits:
            c = constraints[misfits[0]]
            note += (f" {len(misfits)} of these maps name formations outside their pack bank "
                     f"(e.g. {misfits[0]}: {c.status}; best banks {', '.join(map(str, c.best))}).")
        if indirect:
            note += f" {indirect} indirect Start battle operand(s) in bank {group} may also select it."
        if not rows:
            note += " None found; this does not prove the formation is unused."
        if any(ref.kind == AREA for ref in rows):
            note += " Area picks are rolled by common event 262 (not simulated)."
        self.reference_note.set(note)

    def open_reference(self):
        selection = self.references.selection()
        if not selection or not self.reference_rows:
            return
        ref = self.reference_rows[int(selection[0])]
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the formation browser")
            self.app.open_formation_reference(self.project, ref)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            messagebox.showerror("Formation reference", str(exc), parent=self)

    def selected(self):
        indices = self.listbox.curselection()
        return self.visible[indices[0]] if indices and indices[0] < len(self.visible) else None

    def refresh(self, current=""):
        from .pickers import matching_labels
        previous = self.selected() or current
        self.visible = matching_labels(self.catalogue, self.query.get())
        self.listbox.delete(0, "end")
        for label in self.visible:
            self.listbox.insert("end", label)
        if self.visible:
            i = self.visible.index(previous) if previous in self.visible else 0
            self.listbox.selection_set(i)
            self.listbox.see(i)
        self.show()

    def name(self, ident):
        row = self.rows.get(ident)
        name = (row.name if row is not None else None) or f"Monster {ident}"
        return display(self.project, f"asset:monsters:{ident}", name) if ident >= 0 else name

    def show(self, _event=None):
        self.drag_start = None
        self.update_draft_note()
        self.canvas.delete("all")
        self.layout_images.clear()
        self.layout_members.clear()
        self.members.delete(*self.members.get_children())
        self.sheet.configure(image="", text="")
        self.sheet.image = None
        label = self.selected()
        self.show_references()
        if self.select_mode:
            self.accept_button.configure(state="normal" if label else "disabled")
        if not label:
            self.detail.configure(text="No matching encounter")
            self.layout_note.set("")
            return
        bank, ident, record = self.catalogue[label]
        enemies = self.current_members(label)
        from .battle_scripts import cached_formation_sweep
        verdict = cached_formation_sweep().get((bank, ident)) if isinstance(bank, int) else None
        self.detail.configure(text=f"{label}\nScript: {record.get('battle_script', '?')} · "
                              f"Auto-battle off flag: {record.get('no_escape', '?')} · "
                              f"Party entry overrides: {len(record.get('entries', ()))}"
                              + (f"\n{verdict.text()}" if verdict else ""))
        for i, e in enumerate(enemies):
            self.members.insert("", "end", iid=str(i), values=(
                f"{i+1}. {self.name(e['enemy_id'])} [{e['enemy_id']}]", f"{e['x']}, {e['y']}", f"0x{e['flags']:02X}"))
        self.draw_layout()
        if enemies:
            self.members.selection_set("0")
            self.member_preview()

    def monster_sheet(self, eid):
        if eid not in self.rows:
            raise ValueError("Monster record unavailable")
        if eid not in self.sheet_cache:
            # Cache only successful bounded previews, not full decoded source sheets.
            row = self.rows[eid]
            image, note = self.app.graphics.database("monsters", row)
            if len(self.sheet_cache) >= 128:
                self.sheet_cache.pop(next(iter(self.sheet_cache)))
            self.sheet_cache[eid] = (fit_image(image,120,100,upscale=False),note)
        return self.sheet_cache[eid]

    def open_scripts(self):
        from .battle_script_viewer import BattleScriptViewer
        from .battle_scripts import formation_scripts
        label = self.selected()
        if not label:
            return
        _, _, record = self.catalogue[label]
        BattleScriptViewer(self, self.app, formation_scripts(record, self.name), f"Battle scripts: {label}")

    def playtest(self):
        label = self.selected()
        if not label or self.app.project is not self.project:
            return
        if self.draft is not None:
            messagebox.showinfo("Formation playtest", "Discard the temporary draft before testing the source formation.",
                                parent=self)
            return
        bank, ident, _ = self.catalogue[label]
        self.app.playtest_formation(bank, ident)

    def choose_background(self):
        try:
            if self.app.project is not self.project:
                raise ValueError("Project changed; reopen the formation browser")
            stem=choose_asset(self,self.app,families={"btlbg"},current=self.background_stem or "",
                              title="Choose illustrative battle background")
            if stem is None:
                return
            image=self.app.graphics.image(stem)
            if image.width*image.height>16*1024*1024:
                raise ValueError("Background exceeds preview bounds")
            shown=fit_image(image,420,230,anchor="center")
            photo=ImageTk.PhotoImage(shown,master=self)
            self.background_stem,self.background_photo=stem,photo
            view=("1× centre-clipped" if shown.info["ffarchitect_clipped"]
                  else f"{shown.info['ffarchitect_scale']}×")
            self.background_note.set(f"Reference: {stem} ({view})")
            self.draw_layout()
        except (OSError,ValueError,KeyError,IndexError,tk.TclError) as exc:
            self.background_note.set(f"Background unavailable: {exc}")

    def clear_background(self):
        self.background_stem=self.background_photo=None
        self.background_note.set("No reference background")
        self.draw_layout()

    def draw_layout(self):
        self.canvas.delete("all")
        self.layout_images.clear()
        self.layout_members.clear()
        label = self.selected()
        if not label:
            self.layout_note.set("")
            return
        enemies = self.current_members(label)
        fixed = self.layout_mode.get() == "Native coordinates"
        width,height = 420,230
        if self.background_photo is not None:
            self.canvas.create_image(width/2,height/2,image=self.background_photo,tags=("background-reference",))
        scale = float(self.scale.get())
        points = native_points(enemies,width,height,scale) if fixed else layout_points(enemies,width,height,padding=48)
        if fixed:
            self.canvas.create_line(width/2,0,width/2,height,fill="#657181",dash=(3,4))
            self.canvas.create_line(0,height/2,width,height/2,fill="#657181",dash=(3,4))
            self.canvas.create_text(width/2+5,height/2-5,text="0,0",anchor="sw",fill="#b9c3cf")
        hidden = missing = 0
        for i,(enemy,(x,y)) in enumerate(zip(enemies,points)):
            if not (0 <= x < width and 0 <= y < height):
                hidden += 1
                continue
            tag = f"member:{i}"
            image_drawn = False
            if self.show_sheets.get():
                try:
                    ident = enemy["enemy_id"]
                    if ident not in self.thumbnail_cache:
                        image,_ = self.monster_sheet(ident)
                        if len(self.thumbnail_cache) >= 128:
                            self.thumbnail_cache.pop(next(iter(self.thumbnail_cache)))
                        self.thumbnail_cache[ident] = ImageTk.PhotoImage(
                            fit_image(image,64,48,upscale=False),master=self)
                    photo = self.thumbnail_cache[ident]
                    self.layout_images.append(photo)
                    self.canvas.create_image(x,y-5,image=photo,tags=(tag,))
                    image_drawn = True
                except (OSError,ValueError,KeyError,IndexError,AttributeError,tk.TclError):
                    missing += 1
            if not image_drawn:
                self.canvas.create_oval(x-11,y-11,x+11,y+11,fill="#506c92",outline="white",tags=(tag,))
            self.canvas.create_text(x,y+21 if image_drawn else y,text=str(i+1),
                                    fill="white",tags=(tag,))
            self.canvas.create_line(x-3,y,x+3,y,fill="#ffdb80",tags=(tag,))
            self.canvas.create_line(x,y-3,x,y+3,fill="#ffdb80",tags=(tag,))
            self.layout_members.append((i,x,y))
        message = (f"Fixed {scale:g}× native coordinates; origin at canvas center." if fixed
                   else "Fitted native coordinates; spacing scales to the member group.")
        message += " Sheets are illustrative thumbnails, not live sprite anchors."
        if hidden:
            message += f" {hidden} member(s) outside viewport."
        if missing:
            message += f" {missing} missing graphic(s)."
        self.layout_note.set(message)
        self.highlight_member()

    def select_member_at(self,event):
        # Prefer the topmost tagged canvas item (overlapping members may share
        # an origin); the member table remains the unambiguous alternative.
        for item in reversed(self.canvas.find_overlapping(event.x-2,event.y-2,event.x+2,event.y+2)):
            for tag in self.canvas.gettags(item):
                if tag.startswith("member:"):
                    ident = tag.split(":",1)[1]
                    self.members.selection_set(ident)
                    self.members.see(ident)
                    self.member_preview()
                    self.drag_start = None
                    if self.active_draft() and self.layout_mode.get() == "Native coordinates":
                        member = self.draft.members[int(ident)]
                        self.drag_start = (self.draft, int(ident), event.x,event.y,
                                           member.x,member.y,float(self.scale.get()))
                    return
        self.drag_start = None

    def current_members(self, label):
        if self.draft is not None and label == self.draft_label:
            return tuple(m.as_record() for m in self.draft.members)
        return self.catalogue[label][2].get("enemies", ())

    def active_draft(self):
        return not self.select_mode and self.draft is not None and self.selected() == self.draft_label

    def update_draft_note(self):
        if self.select_mode:
            return
        if self.draft is None:
            self.draft_note.set("Inspection only. Start a temporary draft to edit members.")
        elif self.active_draft():
            state = "modified" if self.draft.changed else "unchanged"
            self.draft_note.set(f"Session draft ({state}) — numeric edit or drag at fixed scale. No native writes.")
        else:
            self.draft_note.set(f"Draft retained for {self.draft_label}; select it to resume editing.")

    def verify_draft(self):
        if not self.active_draft() or self.app.project is not self.project:
            raise ValueError("Select the active draft in its original project")
        self.draft.verify_source(self.project.source)

    def draft_error(self, exc):
        messagebox.showerror("Formation draft", str(exc), parent=self)

    def start_draft(self):
        try:
            if self.select_mode or self.app.project is not self.project:
                raise ValueError("Open the formation browser in the original project")
            label = self.selected()
            if not label:
                return
            if self.draft is not None:
                if label != self.draft_label:
                    raise ValueError("Discard the existing session draft before starting another")
                return
            bank, ident, record = self.catalogue[label]
            self.draft = FormationDraft.capture(self.project.source,bank,ident,record)
            self.draft_label = label
            self.layout_mode.set("Native coordinates")
            self.update_draft_note()
            self.draw_layout()
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.draft_error(exc)

    def show_member_after_change(self,index):
        self.show()
        if self.members.exists(str(index)):
            self.members.selection_set(str(index))
            self.members.see(str(index))
            self.member_preview()

    def change_member(self,index,x,y,enemy_id):
        self.verify_draft()
        updated = self.draft.change(index,x=x,y=y,enemy_id=enemy_id,available_ids=self.rows)
        if updated == self.draft:
            return
        self.draft_undo.append((self.draft,index))
        self.draft_undo[:] = self.draft_undo[-100:]
        self.draft_redo.clear()
        self.draft = updated
        self.show_member_after_change(index)

    def edit_member(self):
        try:
            self.verify_draft()
            selected = self.members.selection()
            if not selected:
                return
            index = int(selected[0])
            old = self.draft.members[index]
            enemy = simpledialog.askinteger("Formation member","Monster ID (must exist in database):",
                initialvalue=old.enemy_id,minvalue=0,maxvalue=32767,parent=self)
            if enemy is None:
                return
            x = simpledialog.askinteger("Formation member","Native X:",initialvalue=old.x,
                                        minvalue=-32768,maxvalue=32767,parent=self)
            if x is None:
                return
            y = simpledialog.askinteger("Formation member","Native Y:",initialvalue=old.y,
                                        minvalue=-32768,maxvalue=32767,parent=self)
            if y is None:
                return
            self.change_member(index,x,y,enemy)
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.draft_error(exc)

    def drag_preview(self,event):
        if self.drag_start is None:
            return
        draft,index,sx,sy,x,y,scale = self.drag_start
        if draft is not self.draft or not self.active_draft() or self.layout_mode.get() != "Native coordinates" or scale != float(self.scale.get()):
            self.drag_start = None
            self.canvas.delete("drag-preview")
            return
        self.canvas.delete("drag-preview")
        nx,ny = drag_coordinates(x,y,event.x-sx,event.y-sy,scale)
        px,py = native_points(({"x":nx,"y":ny},),scale=scale)[0]
        self.canvas.create_oval(px-12,py-12,px+12,py+12,outline="#ffdb80",
                                dash=(3,2),tags=("drag-preview",))
        self.canvas.create_text(px,py-17,text=f"{nx}, {ny}",fill="#ffdb80",tags=("drag-preview",))

    def finish_drag(self,event):
        start,self.drag_start = self.drag_start,None
        self.canvas.delete("drag-preview")
        if start is None:
            return
        draft,index,sx,sy,x,y,scale = start
        if draft is not self.draft or not self.active_draft() or self.layout_mode.get() != "Native coordinates" or scale != float(self.scale.get()):
            return
        nx,ny = drag_coordinates(x,y,event.x-sx,event.y-sy,scale)
        if (nx,ny) == (x,y):
            return
        try:
            self.change_member(index,nx,ny,draft.members[index].enemy_id)
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.draft_error(exc)

    def draft_history(self, stack, other):
        try:
            self.verify_draft()
            if not stack:
                return
            previous,index = stack.pop()
            other.append((self.draft,index))
            self.draft = previous
            self.show_member_after_change(index)
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.draft_error(exc)

    def undo_draft(self):
        self.draft_history(self.draft_undo,self.draft_redo)

    def redo_draft(self):
        self.draft_history(self.draft_redo,self.draft_undo)

    def validate_draft_preview(self):
        try:
            self.verify_draft()
            raw = bounded_bytes(self.project.source / "form.bin", MAX_FORM_BYTES)
            candidate, ranges, layout = preview_member_patch(raw,self.draft,available_ids=self.rows)
            changed_bytes = sum(a != b for a,b in zip(raw,candidate,strict=True))
            self.draft_note.set(
                f"In-memory validation passed: {len(ranges)} changed member(s), "
                f"{changed_bytes} changed byte(s), record 0x{layout.start:X}–0x{layout.end:X} "
                "(end exclusive). No file written.")
        except (OSError,ValueError,KeyError,IndexError) as exc:
            self.draft_error(exc)

    def discard_draft(self):
        if self.draft is not None and self.draft.changed and not messagebox.askyesno(
                "Discard formation draft?", "Discard temporary formation changes?", parent=self):
            return
        self.draft = self.draft_label = None
        self.draft_undo.clear()
        self.draft_redo.clear()
        self.show()

    def close(self):
        if self.draft is not None and self.draft.changed and not messagebox.askyesno(
                "Discard formation draft?", "Closing discards temporary formation changes. Continue?", parent=self):
            return
        self.destroy()

    def highlight_member(self):
        self.canvas.delete("selection")
        selected = self.members.selection()
        if not selected:
            return
        tag = f"member:{selected[0]}"
        bounds = self.canvas.bbox(tag)
        if bounds:
            x0,y0,x1,y1 = bounds
            self.canvas.create_rectangle(x0-3,y0-3,x1+3,y1+3,outline="#ffdb80",
                                         dash=(3,2),width=2,tags=("selection",))

    def member_preview(self, _event=None):
        label, selected = self.selected(), self.members.selection()
        self.highlight_member()
        self.sheet.configure(image="", text="")
        self.sheet.image = None
        if not label or not selected:
            return
        enemies = self.current_members(label)
        i = int(selected[0])
        if i >= len(enemies):
            return
        eid = enemies[i]["enemy_id"]
        try:
            image, note = self.monster_sheet(eid)
            photo = ImageTk.PhotoImage(image,master=self)
            self.sheet.configure(image=photo,text=note)
            self.sheet.image = photo
        except (OSError, ValueError, KeyError, IndexError, tk.TclError) as exc:
            self.sheet.configure(text=f"Preview unavailable: {exc}")

    def accept(self, _event=None):
        if self.app.project is not self.project:
            self.destroy()
        elif self.select_mode and self.selected():
            self.result = self.selected()
            self.destroy()
        return "break"


def browse_formations(parent, app, catalogue, current="", select=False):
    if not catalogue:
        return None
    dialog = FormationBrowser(parent, app, catalogue, current, select)
    previous = parent.grab_current()
    dialog.wait_visibility()
    dialog.grab_set()
    parent.wait_window(dialog)
    if previous is not None and previous.winfo_exists():
        previous.grab_set()
    return dialog.result
