"""The Final Fantasy Dimensions window: the shared shell with FFD's docks, menus and tools."""
from __future__ import annotations

import copy
import tkinter as tk
from tkinter import ttk

from ffd.services.tables import DataContext
from ffd.text.system_message import parse_system_message_msd

from ... import games
from ...core.map_surface import ZOOM_FACTORS, ChunkedSurface
from ...core.sound_player import SoundPlayer
from ...core.tooltips import Tooltip
from ...shell import Draft, Shell
from .annotation_gui import browse_annotations
from .annotations import entry as annotation_entry
from .authoring_panel import WINDOWS as AUTHORING_WINDOWS, AuthoringPanel
from .brush_panel import BrushPanel
from .event_adding import EventAdding
from .event_panel import EventPanel
from .game_making import GameMaking
from .graphics import Graphics
from .knowledge import Knowledge, fallback_map_name
from .map_editing import MapEditing
from .map_overview import MapOverview
from .map_panel import MapPanel
from .map_tree import MapTree
from .playtest_panel import PlaytestPanel
from .record_editing import ProjectAssets, RecordEditing
from .terrain_overlay import MODES, TerrainOverlay
from .terrain_panel import TerrainPanel
from .tile_animation import TileAnimationPreview
from .tools_panel import ToolsPanel
from .walk_panel import WalkPanel
from .wording import START_HELP


class App(MapPanel, MapEditing, RecordEditing, BrushPanel, EventPanel, EventAdding, ToolsPanel, AuthoringPanel, GameMaking, WalkPanel, TerrainPanel,
          PlaytestPanel, Shell):
    EDIT_TABLES = ("edits", "database_edits", "name_edits", "message_edits", "formation_edits", "annotations", "game_details", "asset_pack", "tileset_edits",
                   "behaviour_edits")

    TOOLBAR = (
        (("open_folder", "Open extracted Android folder", "open_folder"),
         ("open_project", "Open project", "open_project"),
         ("save", "Save project", "save_project")),
        (("undo", "Undo", "undo"), ("redo", "Redo", "redo")),
        ("layer", (("layer_lower", "Lower layer", "lower"), ("layer_upper", "Upper layers", "upper"),
                   ("layer_event", "Events", "event"), ("layer_walk", "Where the party can walk", "walk"))),
        ("tool", (("pencil", "Pencil", "Pencil"), ("rectangle", "Rectangle", "Rectangle"),
                  ("fill", "Fill connected area", "Fill"), ("terrain", "Terrain, with its edges", "Terrain"), ("select", "Select (then copy)", "Select"),
                  ("stamp", "Stamp", "Stamp"), ("inspect", "Inspect map cell (read only)", "Inspect"))),
        ("zoom", (("zoom_1", "Zoom 1\u00d7", 1), ("zoom_2", "Zoom 2\u00d7", 2),
                  ("zoom_3", "Zoom 3\u00d7", 3))),
        (("database", "Database", "open_database"), ("messages", "Messages", "open_messages")),
        (("build", "Build folder", "build"), ("playtest", "Test play", "open_test_play")),
    )

    TOOLBAR_ACTIONS = {"open_project": "open_project", "save": "save_project", "undo": "undo", "redo": "redo",
                       "layer_lower": "layer_lower", "layer_upper": "layer_upper", "layer_event": "layer_event",
                       "layer_walk": "layer_walk",
                       "select": "copy_selection", "stamp": "activate_stamp",
                       "zoom_1": "zoom_1", "zoom_2": "zoom_2", "zoom_3": "zoom_3"}

    WELCOME_STEPS = (
        "Open the folder you extracted from the game's main.obb (the raw files). "
        "FFArchitect fingerprints it: the Android 1.1.9 and 1.2.0 cores enable in-place editing; "
        "any other folder opens read-only.",
        "Targets: retail-1.1.9 and retail-1.2.0 allow length-preserving edits the original game "
        "can load; new events, messages and maps are for FFSeraph; inspect is read-only. "
        "The status bar shows the active target and the evidence behind the current tool.",
        "Your files are never modified. Edits live in an FFArchitect project file, and builds "
        "write a new folder (or a new main.obb) at a location you choose.",
    )

    def __init__(self, workspace_path=None, game=None):
        super().__init__(workspace_path, game if game is not None else games.module("ffd"))

    # ---- state --------------------------------------------------------------
    def init_panels(self, workspace):
        self.current = None
        self.layer_mode = tk.StringVar(value="lower")
        self.playtest_process = None
        self.playtest_cell = None
        self.workspace_modules = dict(workspace.modules)
        self.test_play_paths = dict(workspace.modules.get("ffd", {}))
        self.test_build = None
        self.playtest_executables = {}
        self.playtest_reports = None
        self.playtest_formation_assets = None
        self.photos = []
        self.layer = tk.StringVar()
        self.slot = tk.StringVar(value="0")
        self.selected_tile = 1
        self.tile_number = tk.StringVar(value="1")
        self.tile_tool = tk.StringVar(value="Pencil")
        self.show_grid = tk.BooleanVar(value=workspace.show_grid)
        self.animate_tiles = tk.BooleanVar(value=False)
        self.overlay_mode = tk.StringVar(value="None")
        self.overlay_note = tk.StringVar()
        self.terrain_overlay = TerrainOverlay(self)
        self.animation_note = tk.StringVar(value="Select a map to inspect animated tiles")
        self.tile_animation = TileAnimationPreview(self)
        self.rectangle_start = None
        self.tile_selection = None
        self.tile_brush = None
        self.layer_brush_source = self.brush_marks = None
        self.saved_structure = None
        self.brush_metadata = None
        self.saved_brush = None
        self.palette_drag = None
        self.palette_brush_mode = tk.BooleanVar(value=False)
        self.brush_mirror_x = tk.BooleanVar(value=False)
        self.brush_mirror_y = tk.BooleanVar(value=False)
        self.brush_skip_empty = tk.BooleanVar(value=False)
        self.brush_note = tk.StringVar(value="No tile clipboard")
        self.favorites_only = tk.BooleanVar(value=False)
        self.map_back = []
        self.map_forward = []
        self.hidden_layers = set()
        self.solo_layer = tk.BooleanVar(value=False)
        self.show_overview = tk.BooleanVar(value=workspace.show_overview)
        self.grouped_maps = tk.BooleanVar(value=workspace.grouped_maps)
        self.event_x = tk.StringVar()
        self.event_y = tk.StringVar()
        self.trigger_choice = tk.StringVar()
        self.trigger_values = {}
        # Whole-number zoom of the map's native tile size (1x, 2x, 3x).
        self.zoom_factor = workspace.zoom
        self.tile_px = 16 * workspace.zoom          # replaced by native size x factor on render
        self.zoom = tk.StringVar(value=f"{workspace.zoom}\u00d7")
        self.cursor = tk.StringVar(value="")
        self.events = []
        self.shown_event_index = None
        self.map_names = {}
        self.game_map_names = ()
        self.knowledge = None
        self.character_names = []
        self.database_window = None
        self.database_edit_windows = []
        self.message_windows = []
        self.command_windows = []
        self.command_clipboard = None
        self.script_clipboard = None        # (event_script.Fragment, map key)
        self.event_clipboard = None         # event_records.EventCopy
        self.property_windows = []
        self.verification_window = None
        self.dialogue_window = None
        self._usage_scanner = None
        self._namer = None
        self.sound_player = SoundPlayer()
        self.show_event_sprites = tk.BooleanVar(value=workspace.show_event_sprites)
        self.event_photos = []
        self.event_sprite_note = tk.StringVar(value="")

    def panels_ready(self, workspace):
        self.toggle_map_view()
        self.toggle_overview()
        for variable in (self.tile_tool, self.layer, self.slot):
            variable.trace_add("write", lambda *_: self.cancel_rectangle())
        self.layer.trace_add("write", lambda *_: self.clear_tile_selection())
        self.layer.trace_add("write", lambda *_: self.terrain_overlay.schedule())
        self.slot.trace_add("write", lambda *_: self.cancel_palette_drag())
        self.tile_tool.trace_add("write", lambda *_: self.canvas.delete("stamp-footprint"))

    def panel_settings(self):
        return {"grouped_maps": self.grouped_maps.get(), "show_overview": self.show_overview.get(),
                "show_grid": self.show_grid.get(), "show_event_sprites": self.show_event_sprites.get(),
                "zoom": self.zoom_factor,
                "modules": {**self.workspace_modules, "ffd": self.test_play_paths}}

    def reset_panels(self, defaults):
        self.grouped_maps.set(defaults.grouped_maps)
        self.show_overview.set(defaults.show_overview)
        self.show_grid.set(defaults.show_grid)
        self.show_event_sprites.set(defaults.show_event_sprites)
        self.zoom.set(f"{defaults.zoom}\u00d7")
        self.change_zoom()
        self.toggle_map_view()
        self.toggle_overview()
        self.draw_grid()
        self.draw_event_markers()

    # ---- docks --------------------------------------------------------------
    def build_left(self, panes):
        self.palette_dock = None
        if self.layout == "rpgmaker":
            # RPG Maker-style left dock: tile palette above the map browser.
            left_dock = ttk.Panedwindow(panes, orient="vertical", width=540)
            self.palette_dock = ttk.LabelFrame(left_dock, text="Tile palette", padding=2)
            left = ttk.Frame(left_dock)
            left_dock.add(self.palette_dock, weight=1)
            left_dock.add(left, weight=1)
        else:
            left_dock = left = ttk.Frame(panes, width=220)
        ttk.Label(left, text="Maps - search name or bank:pack:map").pack(anchor="w")
        self.filter = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.filter)
        entry.pack(fill="x")
        self.filter.trace_add("write", lambda *_: self.fill_maps())
        map_tools = ttk.Frame(left)
        map_tools.pack(fill="x")
        ttk.Button(map_tools, text="Name / notes...", command=self.annotate_map).pack(side="left", padx=2)
        ttk.Button(map_tools, text="Where used...", command=self.map_usages).pack(side="left", padx=2)
        ttk.Button(map_tools, text="★", width=3, command=self.toggle_map_favorite).pack(side="left")
        map_tools = ttk.Frame(left)
        map_tools.pack(fill="x", pady=(2, 0))
        ttk.Button(map_tools, text="New map...", command=self.new_map).pack(side="left", padx=2)
        ttk.Button(map_tools, text="Properties...", command=self.edit_map_properties).pack(side="left", padx=2)
        ttk.Checkbutton(left, text="Favorites only", variable=self.favorites_only,
                        command=self.fill_maps).pack(anchor="w")
        map_nav = ttk.Frame(left)
        map_nav.pack(fill="x")
        self.back_button = ttk.Button(map_nav, text="← Back", command=lambda: self.navigate_history(True))
        self.back_button.pack(side="left", padx=2)
        self.forward_button = ttk.Button(map_nav, text="Forward →", command=lambda: self.navigate_history(False))
        self.forward_button.pack(side="left", padx=2)
        self.update_map_history()
        ttk.Checkbutton(left, text="Group by chapter", variable=self.grouped_maps,
                        command=self.toggle_map_view).pack(anchor="w")
        self.map_view_container = ttk.Frame(left)
        self.map_view_container.pack(fill="both", expand=True)
        map_frame = ttk.Frame(self.map_view_container)
        self.map_list_frame = map_frame
        map_frame.pack(fill="both", expand=True)
        self.maps = tk.Listbox(map_frame, exportselection=False)
        map_scroll = ttk.Scrollbar(map_frame, orient="vertical", command=self.maps.yview)
        self.maps.configure(yscrollcommand=map_scroll.set)
        map_scroll.pack(side="right", fill="y")
        self.maps.pack(side="left", fill="both", expand=True)
        self.maps.bind("<<ListboxSelect>>", self.select_map)
        self.maps.bind("<Button-3>", self.map_menu)
        self.map_tree = MapTree(self.map_view_container, self)
        self.map_tree.tree.bind("<Button-3>", self.map_menu)
        self.tree_hint = ttk.Label(self.map_view_container, text="Double-click or Enter to open", wraplength=200)
        self.overview = MapOverview(left, self)
        self.overview.pack(side="bottom", fill="x", pady=4)
        return left_dock

    def build_center(self, map_area):
        controls = ttk.Frame(map_area)
        controls.pack(fill="x")
        ttk.Label(controls, text="Layer").pack(side="left")
        self.layers = ttk.Combobox(controls, textvariable=self.layer, width=5, state="readonly")
        self.layers.pack(side="left", padx=4)
        self.layers.bind("<<ComboboxSelected>>", self.layer_selected)
        ttk.Button(controls, text="Layers...", command=self.open_layer_visibility).pack(side="left", padx=2)
        ttk.Checkbutton(controls, text="Solo", variable=self.solo_layer,
                        command=self.refresh_layer_view).pack(side="left")
        ttk.Label(controls, text="Sheet slot").pack(side="left")
        self.slots = ttk.Combobox(controls, textvariable=self.slot, values=("0", "1"), width=4, state="readonly")
        self.slots.pack(side="left", padx=4)
        self.slots.bind("<<ComboboxSelected>>", lambda _: self.show_palette())
        ttk.Label(controls, text="Zoom").pack(side="left", padx=(8, 0))
        zoom = ttk.Combobox(controls, textvariable=self.zoom, values=tuple(f"{f}\u00d7" for f in ZOOM_FACTORS),
                            width=5, state="readonly")
        zoom.pack(side="left", padx=4)
        zoom.bind("<<ComboboxSelected>>", self.change_zoom)
        frame = ttk.Frame(map_area)
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, background="#252525")
        ys = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=self.canvas.xview)
        self.surface = ChunkedSurface(self.canvas)
        def scroll_changed(scrollbar, first, last):
            scrollbar.set(first, last)
            self.overview.viewport()
            self.surface.schedule()
        self.canvas.configure(yscrollcommand=lambda a, b: scroll_changed(ys, a, b),
                              xscrollcommand=lambda a, b: scroll_changed(xs, a, b))
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.canvas.bind("<Button-1>", self.canvas_click)
        self.canvas.bind("<B1-Motion>", self.canvas_drag)
        self.canvas.bind("<Configure>", lambda _event: self.surface.schedule(), add="+")
        self.canvas.bind("<ButtonRelease-1>", self.canvas_release)
        self.canvas.bind("<Double-Button-1>", self.canvas_double_click)
        self.canvas.bind("<Button-3>", self.canvas_pick)
        self.canvas.bind("<Button-2>", lambda event: self.canvas.scan_mark(event.x, event.y))
        self.canvas.bind("<B2-Motion>", lambda event: self.canvas.scan_dragto(event.x, event.y, gain=1))
        self.canvas.bind("<Motion>", self.canvas_motion)
        self.canvas.bind("<Leave>", self.leave_map)
        self.canvas.bind("<MouseWheel>", self.scroll_map)
        self.canvas.bind("<Shift-MouseWheel>", self.scroll_map_horizontal)
        self.canvas.bind("<Button-4>", lambda _: self.canvas.yview_scroll(-3, "units"))
        self.canvas.bind("<Button-5>", lambda _: self.canvas.yview_scroll(3, "units"))

    def build_right(self, panes):
        right = ttk.Frame(panes, width=380)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        palette = ttk.Frame(self.tabs)
        events = ttk.Frame(self.tabs)
        walk = ttk.Frame(self.tabs)
        self.palette_tab, self.event_tab, self.walk_tab, self.walk_shown = palette, events, walk, False
        self.tabs.add(palette, text="Tiles")
        self.tabs.add(events, text="Events")
        self.tabs.add(walk, text="Walking")
        self.tabs.bind("<<NotebookTabChanged>>", self.change_tab)
        self.build_tiles_tab(palette)
        self.build_events_tab(events)
        self.build_walk_tab(walk)
        return right

    def build_tiles_tab(self, palette):
        self.tile_label = ttk.Label(palette, text="Select a map.")
        self.tile_label.pack(anchor="w")
        tile_controls = ttk.Frame(palette)
        tile_controls.pack(fill="x")
        ttk.Label(tile_controls, text="Tile ID").pack(side="left")
        ttk.Spinbox(tile_controls, textvariable=self.tile_number, from_=0, to=255, width=5).pack(side="left", padx=4)
        ttk.Button(tile_controls, text="Select tile", command=self.select_tile_number).pack(side="left")
        ttk.Button(palette, text="What tiles do...", command=self.open_tilesets).pack(anchor="w")
        tools = ttk.LabelFrame(palette, text="Map tool")
        tools.pack(fill="x", pady=4)
        tool_row = ttk.Frame(tools)
        tool_row.pack(fill="x")
        ttk.Radiobutton(tool_row, text="Pencil", variable=self.tile_tool, value="Pencil").pack(side="left", padx=4)
        ttk.Radiobutton(tool_row, text="Rectangle", variable=self.tile_tool, value="Rectangle").pack(side="left", padx=4)
        ttk.Radiobutton(tools, text="Fill connected area", variable=self.tile_tool, value="Fill").pack(anchor="w", padx=4)
        self.build_terrain_tool(tools)
        ttk.Radiobutton(tools, text="Inspect map cell (read only)", variable=self.tile_tool, value="Inspect").pack(anchor="w", padx=4)
        brush_row = ttk.Frame(tools)
        brush_row.pack(fill="x")
        ttk.Radiobutton(brush_row, text="Select", variable=self.tile_tool, value="Select").pack(side="left", padx=4)
        ttk.Radiobutton(brush_row, text="Stamp", variable=self.tile_tool, value="Stamp").pack(side="left", padx=4)
        ttk.Button(brush_row, text="Copy", command=self.copy_tile_selection).pack(side="left", padx=2)
        ttk.Button(brush_row, text="Clear", command=self.clear_tile_selection).pack(side="left", padx=2)
        ttk.Label(tools, text="Saved brushes and structures are in the Tools menu.",
                  wraplength=320).pack(anchor="w", padx=4)
        options = ttk.Frame(tools)
        options.pack(fill="x")
        ttk.Checkbutton(options, text="Mirror X", variable=self.brush_mirror_x).pack(side="left")
        ttk.Checkbutton(options, text="Mirror Y", variable=self.brush_mirror_y).pack(side="left")
        ttk.Checkbutton(options, text="Skip empty", variable=self.brush_skip_empty).pack(side="left")
        ttk.Label(tools, textvariable=self.brush_note, wraplength=320).pack(anchor="w", padx=4)
        ttk.Checkbutton(tools, text="Show tile grid", variable=self.show_grid, command=self.draw_grid).pack(anchor="w", padx=4)
        ttk.Checkbutton(tools, text="Preview animated tiles", variable=self.animate_tiles, command=self.toggle_tile_animation).pack(anchor="w", padx=4)
        ttk.Label(tools, textvariable=self.animation_note, wraplength=320).pack(anchor="w", padx=4)
        overlay_row = ttk.Frame(tools)
        overlay_row.pack(fill="x")
        ttk.Label(overlay_row, text="Overlay").pack(side="left", padx=4)
        overlay_select = ttk.Combobox(overlay_row, textvariable=self.overlay_mode, values=MODES, state="readonly", width=12)
        overlay_select.pack(side="left")
        overlay_select.bind("<<ComboboxSelected>>", lambda _: self.terrain_overlay.refresh())
        ttk.Label(tools, textvariable=self.overlay_note, wraplength=320).pack(anchor="w", padx=4)
        palette_home = self.palette_dock or palette
        ttk.Label(palette_home, text="Drag Select, Ctrl+C to copy, Ctrl+V to activate Stamp, then click to paste. Right-click picks a tile; Escape cancels selection.",
                  wraplength=520 if self.palette_dock else 320).pack(anchor="w")
        # Tiles at native size (whole-number scale only); scroll for the rest.
        self.palette_cell = 16
        palette_frame = ttk.Frame(palette_home)
        palette_frame.pack(anchor="nw")
        self.palette_canvas = tk.Canvas(palette_frame, width=256, height=256, background="#111",
                                        highlightthickness=0, scrollregion=(0, 0, 256, 256))
        palette_scroll = ttk.Scrollbar(palette_frame, orient="vertical", command=self.palette_canvas.yview)
        self.palette_canvas.configure(yscrollcommand=palette_scroll.set)
        self.palette_canvas.grid(row=0, column=0, sticky="nw")
        palette_scroll.grid(row=0, column=1, sticky="ns")
        self.palette_canvas.bind("<MouseWheel>", lambda e: (self.palette_canvas.yview_scroll(
            -2 if e.delta > 0 else 2, "units"), "break")[1])
        ttk.Checkbutton(palette_home, text="Drag a rectangular palette brush", variable=self.palette_brush_mode,
                        command=self.cancel_palette_drag).pack(anchor="w", before=palette_frame)
        self.palette_canvas.bind("<Button-1>", self.palette_press)
        self.palette_canvas.bind("<B1-Motion>", self.palette_motion)
        self.palette_canvas.bind("<ButtonRelease-1>", self.palette_release)

    def build_events_tab(self, events):
        self.event_list = tk.Listbox(events, height=12, exportselection=False)
        self.event_list.pack(fill="x")
        self.event_list.bind("<<ListboxSelect>>", self.show_event)
        self.event_list.bind("<Double-Button-1>", lambda _: self.open_event_window())
        event_nav = ttk.Frame(events)
        event_nav.pack(fill="x")
        ttk.Button(event_nav, text="Find event...", command=self.find_event).pack(side="left", padx=2)
        ttk.Button(event_nav, text="Locate on map", command=self.locate_event).pack(side="left", padx=2)
        ttk.Button(event_nav, text="Name...", command=self.annotate_event).pack(side="left", padx=2)
        actions, more = ttk.Frame(events), ttk.Frame(events)
        actions.pack(fill="x", pady=(2, 0))
        more.pack(fill="x", pady=(2, 4))
        ttk.Button(actions, text="Edit event...", command=self.open_event_window).pack(side="left", padx=2)
        self.event_buttons = {}
        for key, text, command, hint in (
                ("new", "New...", self.choose_new_event, "A new event at the tile last pointed at; "
                 "or right-click a tile of the map"),
                ("duplicate", "Duplicate", self.duplicate_event, "A copy of the selected event beside it"),
                ("copy", "Copy", self.copy_event, "Copy the selected event; paste it with a right-click on a tile, "
                 "also on another map"),
                ("paste", "Paste", self.paste_event, "Put the copied event at the tile last pointed at"),
                ("delete", "Delete", self.delete_event, "Take the selected event off the map")):
            row = actions if key in ("new", "duplicate") else more
            self.event_buttons[key] = button = ttk.Button(row, text=text, command=command)
            button.pack(side="left", padx=2)
            Tooltip(button, hint)
        ttk.Checkbutton(events, text="Show actor graphics on map", variable=self.show_event_sprites,
                        command=self.draw_event_markers).pack(anchor="w")
        ttk.Label(events, textvariable=self.event_sprite_note, wraplength=320).pack(anchor="w")
        sprite_row = ttk.Frame(events)
        sprite_row.pack(fill="x")
        self.event_preview = ttk.Label(sprite_row)
        self.event_preview.pack(side="left", padx=4)
        self.event_preview_text = tk.StringVar(value="Select an event.")
        ttk.Label(sprite_row, textvariable=self.event_preview_text, wraplength=220).pack(side="left")
        ttk.Button(events, text="Change character sprite...", command=self.open_sprite).pack(anchor="w")
        event_controls = ttk.Frame(events)
        event_controls.pack(fill="x", pady=4)
        ttk.Label(event_controls, text="Position X").pack(side="left")
        ttk.Entry(event_controls, textvariable=self.event_x, width=5).pack(side="left", padx=3)
        ttk.Label(event_controls, text="Y").pack(side="left")
        ttk.Entry(event_controls, textvariable=self.event_y, width=5).pack(side="left", padx=3)
        ttk.Button(event_controls, text="Move event", command=self.move_event).pack(side="left", padx=4)
        ttk.Label(events, text="Right-click a map tile for a new event, to paste one or to move the selected "
                  "event there. Middle-drag pans the map.", wraplength=320).pack(anchor="w")
        ttk.Label(events, text="Moving an event also moves its trigger rectangle and actor spawn; story logic may change.",
                  wraplength=320).pack(anchor="w")
        trigger_controls = ttk.LabelFrame(events, text="When does this event start?")
        trigger_controls.pack(fill="x", pady=4)
        self.trigger_combo = ttk.Combobox(trigger_controls, textvariable=self.trigger_choice, state="readonly")
        self.trigger_combo.pack(fill="x", padx=4, pady=4)
        ttk.Button(trigger_controls, text="Apply trigger", command=self.apply_trigger).pack(anchor="w", padx=4)
        self.trigger_help = tk.StringVar()
        ttk.Label(trigger_controls, textvariable=self.trigger_help, wraplength=310).pack(anchor="w", padx=4)
        self.trigger_choice.trace_add("write", lambda *_: self.trigger_help.set(
            START_HELP.get(getattr(self, "trigger_values", {}).get(self.trigger_choice.get()), "")))
        ttk.Label(trigger_controls, text="Events that start by themselves or in the background can repeat. Walk-into starts need a character event. Changes may break story logic.",
                  wraplength=310).pack(anchor="w", padx=4, pady=4)
        ttk.Button(events, text="Appearance conditions...", command=self.open_appearance).pack(anchor="w", pady=4)
        ttk.Button(events, text="Movement settings...", command=self.open_movement).pack(anchor="w", pady=4)
        ttk.Button(events, text="Event commands...", command=self.open_commands).pack(anchor="w", pady=4)
        self.event_text = tk.Text(events, wrap="word", height=25)
        self.event_text.pack(fill="both", expand=True)
        self.event_text.config(state="disabled")

    # ---- menus --------------------------------------------------------------
    def edit_menu_items(self, edit_menu, add):
        edit_menu.add_separator()
        add(edit_menu, "Copy selected tiles", self.copy_tile_selection)
        add(edit_menu, "Copy visible layers", self.copy_visible_layers)
        add(edit_menu, "Clear tile selection", self.clear_tile_selection)

    def game_menus(self, menu, add):
        menus = []
        mode_menu = tk.Menu(menu, tearoff=False)
        for value, label in (("lower", "Lower layer"), ("upper", "Upper layers"), ("event", "Events"),
                             ("walk", "Walking")):
            mode_menu.add_radiobutton(label=label, variable=self.layer_mode, value=value,
                                      command=lambda v=value: self.set_layer_mode(v))
            self.menu_shortcuts.append((mode_menu, label, f"layer_{value}"))
        menus.append(("Mode", mode_menu))

        draw_menu = tk.Menu(menu, tearoff=False)
        for value, label in (("Pencil", "Pencil"), ("Rectangle", "Rectangle"), ("Fill", "Fill connected area"), ("Terrain", "Terrain, with its edges"),
                             ("Select", "Select"), ("Stamp", "Stamp"), ("Inspect", "Inspect map cell (read only)")):
            draw_menu.add_radiobutton(label=label, variable=self.tile_tool, value=value,
                                      command=self.toolbar_tool_chosen)
        draw_menu.add_separator()
        draw_menu.add_checkbutton(label="Mirror stamp left to right", variable=self.brush_mirror_x)
        draw_menu.add_checkbutton(label="Mirror stamp top to bottom", variable=self.brush_mirror_y)
        draw_menu.add_checkbutton(label="Stamp skips empty tiles", variable=self.brush_skip_empty)
        draw_menu.add_separator()
        draw_menu.add_checkbutton(label="Show tile grid", variable=self.show_grid, command=self.draw_grid)
        draw_menu.add_checkbutton(label="Preview animated tiles", variable=self.animate_tiles,
                                  command=self.toggle_tile_animation)
        menus.append(("Draw", draw_menu))

        scale_menu = tk.Menu(menu, tearoff=False)
        for factor in ZOOM_FACTORS:
            add(scale_menu, f"{factor}\u00d7", lambda f=factor: self.set_zoom(f), f"zoom_{factor}")
        menus.append(("Scale", scale_menu))

        tools_menu = tk.Menu(menu, tearoff=False)
        add(tools_menu, "Database...", self.open_database)
        add(tools_menu, "Messages...", self.open_messages)
        add(tools_menu, "Shops...", self.open_shops)
        add(tools_menu, "Random encounters...", self.open_encounters)
        add(tools_menu, "Battles...", self.open_battles)
        add(tools_menu, "What monsters do in battle...", self.open_behaviours)
        add(tools_menu, "Tilesets...", self.open_tilesets)
        tools_menu.add_separator()
        add(tools_menu, "Search everything...", self.open_search, "search")
        add(tools_menu, "Find usages...", self.open_usages)
        add(tools_menu, "Switches and variables...", self.open_switches)
        add(tools_menu, "Sound test...", self.open_sound_test)
        add(tools_menu, "Pictures and sounds...", self.open_own_assets)
        tools_menu.add_separator()
        add(tools_menu, "Search all story dialogue...", self.open_dialogue_search)
        add(tools_menu, "Names and notes...", lambda: browse_annotations(self) if self.project else None)
        tools_menu.add_separator()
        brushes = tk.Menu(tools_menu, tearoff=False)
        add(brushes, "Save brush...", self.save_current_brush)
        add(brushes, "Brush library...", self.open_brush_library)
        add(brushes, "Rename or move...", self.rename_saved_brush)
        add(brushes, "Duplicate...", self.duplicate_saved_brush)
        add(brushes, "Delete...", self.delete_saved_brush)
        brushes.add_separator()
        add(brushes, "Import brushes...", self.import_saved_brushes)
        add(brushes, "Export brushes...", self.export_saved_brushes)
        tools_menu.add_cascade(label="Brushes", menu=brushes)
        structures = tk.Menu(tools_menu, tearoff=False)
        add(structures, "Copy visible layers", self.copy_visible_layers)
        add(structures, "Structure library...", self.open_structure_library)
        add(structures, "Manage structures...", self.manage_structure_library)
        tools_menu.add_cascade(label="Structures", menu=structures)
        tools_menu.add_separator()
        add(tools_menu, "Compare...", self.open_comparison)
        add(tools_menu, "Check edited maps...", self.check_edits)
        add(tools_menu, "Check all map events...", self.check_all_maps)
        menus.append(("Tools", tools_menu))

        game_menu = tk.Menu(menu, tearoff=False)
        add(game_menu, "New game...", self.edit_new_game)
        game_menu.add_separator()
        add(game_menu, "Test play...", self.open_test_play, "test_play")
        add(game_menu, "Walk the selected map in FFSeraph (no events)...", self.preview)
        add(game_menu, "Stop FFSeraph", self.stop_playtest)
        game_menu.add_separator()
        add(game_menu, "Make a game file...", self.make_game_file)
        add(game_menu, "Add to FFSeraph", self.add_to_ffseraph)
        game_menu.add_separator()
        add(game_menu, "Build folder...", self.build)
        menus.append(("Game", game_menu))
        return menus

    def view_menu_items(self, view_menu):
        view_menu.add_checkbutton(label="Map tree by chapter", variable=self.grouped_maps, command=self.toggle_map_view)
        view_menu.add_checkbutton(label="Favorite maps only", variable=self.favorites_only, command=self.fill_maps)
        view_menu.add_checkbutton(label="Map overview", variable=self.show_overview, command=self.toggle_overview)

    def research_items(self, research, add):
        add(research, "Compare Android asset fingerprints...", self.compare_android_assets)
        add(research, "Run FFDeus tile regression...", self.open_verification)
        add(research, "Experimental dialogue authoring...", self.open_dialogue_authoring)

    def toolbar_choices(self, kind):
        if kind == "layer":
            return self.layer_mode, str, self.set_layer_mode
        if kind == "tool":
            return self.tile_tool, str, lambda _value: self.toolbar_tool_chosen()
        return self.zoom, lambda value: f"{value}\u00d7", lambda _value: self.change_zoom()

    def shortcut_commands(self):
        return {
            **super().shortcut_commands(),
            "copy_selection": self.copy_tile_selection, "activate_stamp": self.activate_stamp,
            "search": self.open_search, "test_play": self.open_test_play,
            "layer_lower": lambda: self.set_layer_mode("lower"),
            "layer_upper": lambda: self.set_layer_mode("upper"),
            "layer_event": lambda: self.set_layer_mode("event"),
            "layer_walk": lambda: self.set_layer_mode("walk"),
            **{f"zoom_{f}": (lambda f=f: self.set_zoom(f)) for f in ZOOM_FACTORS},
        }

    def escape(self, event=None):
        return self.escape_rectangle(event)

    def about_lines(self):
        from ffd import __version__ as oracle
        return [f"FFOracle {oracle}"]

    def advanced_changed(self):
        """The raw event listing, and technical detail in the open windows."""
        if self.advanced.get():
            self.event_text.pack(fill="both", expand=True)
        else:
            self.event_text.pack_forget()
        if self.grouped_maps.get():
            self.map_tree.refresh()
        for window in (self.database_window, self.tool_window("event"), self.tool_window("battles")):
            if window is not None and window.winfo_exists() and hasattr(window, "set_advanced"):
                window.set_advanced(self.advanced.get())

    # ---- start panel --------------------------------------------------------
    def place_welcome(self):
        return self.canvas

    def welcome_shown(self, frame):
        self.canvas.create_window(16, 16, window=frame, anchor="nw", tags="welcome")

    def welcome_hidden(self):
        self.canvas.delete("welcome")

    # ---- project ------------------------------------------------------------
    def drafts(self, saving=False):
        def drafted(name):
            windows = [window for window in getattr(self, name) if window.winfo_exists()]
            setattr(self, name, windows)
            return any(window.has_draft() for window in windows
                       if not saving or window.project is self.project)

        found = []
        if saving and self.event_form_draft():
            found.append(Draft("Unapplied event properties", "", "event property edits"))
        if drafted("database_edit_windows"):
            found.append(Draft("Unapplied database fields", "Discard unapplied database field changes?",
                               "database edits"))
        if drafted("message_windows"):
            found.append(Draft("Unapplied message", "Discard unapplied message changes?", "message edits"))
        if drafted("command_windows"):
            found.append(Draft("Unapplied command", "Command drafts are not saved. Closing discards them; after "
                               "switching projects open drafts cannot be applied. Continue?", "command edits"))
        if drafted("property_windows"):
            found.append(Draft("Unapplied event properties", "Event property drafts are not saved. Closing discards "
                               "them; after switching projects open drafts cannot be applied. Continue?",
                               "event property edits"))
        if not saving and (self.event_form_draft() or self.rectangle_start is not None):
            found.append(Draft("Unapplied map or event changes",
                               "Discard unapplied event properties or the in-progress rectangle?", ""))
        return found

    @staticmethod
    def names_in(assets):
        """(database records, map names, character names) of a source."""
        raw = assets.get("system_message.msd") or assets.get("system_message.dat")
        names = parse_system_message_msd(raw) if raw else {}
        return (DataContext(assets), [" ".join(record.get("en", "").split()) for record in names.get("MapName", [])],
                names.get("Character", []))

    def read_records(self):
        """Read the records and names of the open project again."""
        self.context, self.game_map_names, self.character_names = self.names_in(self.assets)

    def prepare_project(self, project):
        assets = ProjectAssets(project)
        context, map_names, character_names = self.names_in(assets)
        map_labels = {}
        for key, ident in project.map_name_ids().items():
            if 0 < ident < len(map_names) and map_names[ident]:
                map_labels[key] = map_names[ident]
        knowledge = Knowledge(project.source, context)
        for key, ref in project.maps.items():
            map_labels.setdefault(key, fallback_map_name(ref.map_id))
        return assets, context, map_labels, character_names, knowledge, map_names, bool(map_names and character_names)

    def close_panels(self):
        self.playtest_cell = None
        self.drop_test_build()
        self.cancel_rectangle()
        if self.database_window is not None and self.database_window.winfo_exists():
            self.database_window.destroy()
        self.database_window = None
        for key in ("usages", "sounds", "search", "test-play", "compare", "own-assets", "tilesets", *AUTHORING_WINDOWS):
            if (window := self.tool_window(key)) is not None:
                window.destroy()
        for window in self.message_windows:
            if window.winfo_exists():
                window.destroy()
        self.message_windows.clear()
        self.tile_animation.stop()
        self.terrain_overlay.clear()
        self.overlay_note.set("")
        self.tile_animation.animations = {}
        self.animation_note.set("Select a map to inspect animated tiles")
        self.current = None

    def show_project(self, prepared):
        project = self.project
        assets, context, map_labels, character_names, knowledge, self.game_map_names, named = prepared
        self.knowledge = knowledge
        self.command_clipboard = self.script_clipboard = self.event_clipboard = None
        self.clear_tile_selection()
        self.cancel_palette_drag()
        self.tile_brush = None
        self.layer_brush_source = self.brush_marks = None
        self.saved_structure = None
        self.brush_metadata = None
        self.saved_brush = None
        self.brush_note.set("No tile clipboard")
        if self.tile_tool.get() == "Stamp":
            self.tile_tool.set("Pencil")
        self.map_back.clear()
        self.map_forward.clear()
        self.hidden_layers.clear()
        self.solo_layer.set(False)
        self.overview.clear()
        self.map_tree.reset()
        self.update_map_history()
        self.compatibility_status.set(
            ("Matched Android core — fixed-field editing"
             + ("" if "fixed_character_fields" in project.android.operations else "; character data read-only"))
            if project.android.writable
            else "INSPECTION ONLY — Android release unverified")
        self.log_source(project)
        self.assets, self.context = assets, context
        self.graphics = Graphics(assets)
        self.map_names, self.character_names = map_labels, character_names
        self.canvas.delete("all")
        self.event_photos = []
        self.events = []
        self.shown_event_index = None
        if (window := self.tool_window("event")) is not None:
            window.destroy()
        self.event_list.delete(0, "end")
        self.event_preview.configure(image="")
        self.event_preview.image = None
        self.event_preview_text.set("Select an event.")
        self.event_sprite_note.set("")
        self.set_text(self.event_text, "")
        self.event_x.set("")
        self.event_y.set("")
        self.trigger_choice.set("")
        self.trigger_combo.configure(values=())
        self.palette_canvas.delete("all")
        self.fill_maps()
        note = "" if named else "; some localized names unavailable"
        self.status.set(f"{len(project.maps)} map contexts; {len(project.edits)} edited maps{note}")

    def restore(self, kind, key, location, old, new, reverse):
        value = old if reverse else new
        if kind == "tile":
            self.project.paint(key, *location, value)
        elif kind == "multilayer stamp":
            self.project.paint_layers(key, ((layer, x, y, before if reverse else after)
                                           for layer, x, y, before, after in old),
                                      expected_hash=location[0], expected_index_hash=location[1],
                                      expected_current={(layer, x, y): after if reverse else before
                                                        for layer, x, y, before, after in old})
            if new:                                 # the marks that came with a structure
                self.restore_marks(key, *new, reverse)
        elif kind in ("fill", "rectangle"):
            self.project.paint_many(key, location[0],
                                    ((x, y, before if reverse else after) for x, y, before, after in old))
        elif kind == "marks":
            self.restore_marks(key, location[0], old, reverse)
        elif kind == "event":
            self.project.move_event(key, location[0], *value)
        elif kind == "trigger":
            self.project.set_trigger(key, location[0], value)
        elif kind == "command sequence":
            self.project.set_commands(key, location[0],
                ((index, before if reverse else after, after if reverse else before)
                 for index, before, after in old), expected_hash=location[1], expected_index_hash=location[2])
        elif kind == "command":
            self.project.set_command(key, location[0], location[1], value, expected_hash=location[2],
                                     expected_current=new if reverse else old, replace=True)
        elif kind == "commands":
            if self.project.edits.get(key) != (new if reverse else old):
                raise ValueError("The map changed since this history entry")
            self.project.edits.pop(key, None)
            if value is not None:
                self.project.edits[key] = copy.deepcopy(value)
        elif kind == "maps":
            self.restore_maps(*((new, old) if reverse else (old, new)))
        elif kind == "records":
            if self.record_state() != (new if reverse else old):
                raise ValueError("The database changed since this history entry")
            self.set_record_state(value)
        elif kind == "events":
            if self.event_state(key) != (new if reverse else old):
                raise ValueError("The map changed since this history entry")
            self.set_event_state(key, value)
        elif kind == "sprite":
            self.project.set_event_sprite(key, location[0], *value, expected_hash=location[1],
                                          expected_current=new if reverse else old)
        elif kind == "appearance":
            self.project.set_appearance(key, location[0], value, expected_hash=location[1],
                                        expected_current=new if reverse else old)
        elif kind == "movement":
            self.project.set_movement(key, location[0], value, expected_hash=location[1],
                                      expected_current=new if reverse else old)
        elif kind == "database":
            self.project.set_database_values(key, location[0], value,
                                             expected_current=new if reverse else old, expected_hash=location[1])
        elif kind == "message":
            self.project.set_message(key, location[0], value, expected_hash=location[1],
                                     expected_current=new if reverse else old)
        elif kind == "messages":
            if self.message_state(key) != (new if reverse else old):
                raise ValueError("The messages changed since this history entry")
            self.project.message_edits.pop(f"msg{key}.msd", None)
            if value is not None:
                self.project.message_edits[f"msg{key}.msd"] = copy.deepcopy(value)
        elif kind == "annotation":
            if annotation_entry(self.project, key) != (new if reverse else old):
                raise ValueError("Annotation changed since this history entry")
            self.project.set_annotation(key, value)
        elif kind == "compared":
            from .comparison import edit_tables, set_edit_tables
            if edit_tables(self.project) != (new if reverse else old):
                raise ValueError("The project changed since this history entry")
            set_edit_tables(self.project, value)
        elif self.restore_authored(kind, key, location, old, new, reverse):
            pass
        else:
            raise ValueError(f"Unknown history action: {kind}")

    def restored(self, kind, key):
        if kind in ("records", "compared"):
            self.records_changed()
        if kind in ("maps", "compared"):
            self.maps_changed(self.restored_maps if kind == "maps" else tuple(self.project.maps))
        if kind in ("maps", "marks"):
            return
        if kind == "events":
            self.events_changed(key)
        if kind in ("messages", "message", "compared"):
            if kind != "message":
                self.messages_changed()
            for window in self.message_windows:
                if window.winfo_exists():
                    window.refresh()
        if self.current and (self.current.ref.key == key or kind == "compared"):
            selection = self.event_list.curselection()
            selected = selection[0] if selection else None
            self.render_map()
            self.load_events(selected)
        if kind in ("annotation", "compared"):
            self.refresh_annotations()
        if kind == "compared" and (window := self.tool_window("tilesets")) is not None:
            window.show()
        self.authored(kind, key)

    def mark_edited(self):
        super().mark_edited()
        if (window := self.tool_window("compare")) is not None:
            window.later()

    # ---- closing ------------------------------------------------------------
    def can_close(self):
        if (self.verification_window is not None and self.verification_window.winfo_exists()
                and self.verification_window.busy):
            self.verification_window.close()
            return False
        return not (self.dialogue_window is not None and self.dialogue_window.winfo_exists()
                    and not self.dialogue_window.can_discard())

    def stop_panels(self):
        if getattr(self, "sound_player", None) is not None:
            self.sound_player.close()
        if getattr(self, "playtest_process", None) is not None:
            self.stop_playtest()
        if getattr(self, "test_build", None) is not None:
            self.drop_test_build()
        if hasattr(self, "tile_animation"):
            self.tile_animation.stop()
        if hasattr(self, "terrain_overlay") and hasattr(self, "canvas"):
            self.terrain_overlay.clear()
