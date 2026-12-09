"""Read-only battle-script viewer (FFOracle disassembly, FFSeraph support notes)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .battle_scripts import cached_battle_support, make_namer, script_listing


def script_names(app) -> dict:
    """Names for the disassembler: magic, command abilities, items, monsters, characters."""
    names = {}
    for kind, table in (("magic", "magic"), ("ability", "commands"), ("item", "items"), ("monster", "monsters")):
        try:
            names[kind] = {row.id: row.name for row in app.context.rows(table)}
        except (OSError, ValueError, KeyError, IndexError, AttributeError):
            names[kind] = {}
    names["chara"] = dict(enumerate(getattr(app, "character_names", ()) or ()))
    return names


class BattleScriptViewer(tk.Toplevel):
    """``scripts``: [(label, bank, script ID), ...]."""

    def __init__(self, parent, app, scripts, title="Battle scripts"):
        super().__init__(parent)
        self.app, self.scripts = app, list(scripts)
        self.title(title)
        self.transient(parent)
        self.geometry("900x640")
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        bar = ttk.Frame(outer)
        bar.pack(fill="x")
        ttk.Label(bar, text="Script").pack(side="left")
        self.choice = tk.StringVar()
        combo = ttk.Combobox(bar, textvariable=self.choice, state="readonly",
                             values=[f"{label} [bank {bank}]" for label, bank, _ in self.scripts])
        combo.pack(side="left", fill="x", expand=True, padx=6)
        combo.bind("<<ComboboxSelected>>", lambda _e: self.show())
        ttk.Label(outer, text="Read-only FFOracle disassembly. Nothing here changes bsc.dat.").pack(anchor="w", pady=4)
        self.text = tk.Text(outer, wrap="none", font=("TkFixedFont", 10), state="disabled")
        ys = ttk.Scrollbar(outer, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(outer, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(fill="both", expand=True)
        ttk.Button(outer, text="Close", command=self.destroy).pack(anchor="e", pady=4)
        self.namer = make_namer(script_names(app))
        if self.scripts:
            combo.current(0)
            self.show()
        else:
            self.put("No battle script is linked to this record.")

    def put(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")

    def show(self):
        index = [f"{label} [bank {bank}]" for label, bank, _ in self.scripts].index(self.choice.get())
        _, bank, ident = self.scripts[index]
        raw = self.app.assets.get("bsc.dat")
        if raw is None:
            self.put("bsc.dat is not in the loaded game data.")
            return
        try:
            self.put(script_listing(raw, bank, ident, cached_battle_support(), self.namer))
        except (ImportError, ValueError, IndexError, KeyError) as exc:
            self.put(f"Could not disassemble bank {bank} script {ident}: {exc}")
