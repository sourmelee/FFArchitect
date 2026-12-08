"""Output panel: a session log of status messages and errors under the map."""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

MAX_LINES = 500
COLOURS = {"info": None, "warning": "#b8860b", "error": "#c0392b"}


class OutputPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text="Output").pack(side="left", padx=4)
        ttk.Button(header, text="Clear", command=self.clear).pack(side="right", padx=2)
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.text = tk.Text(body, height=5, wrap="word", state="disabled", borderwidth=0)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        for kind, colour in COLOURS.items():
            if colour:
                self.text.tag_configure(kind, foreground=colour)
        self.last = None
        self.entries = []          # (kind, message), oldest first; mirrors the text

    def add(self, kind, message):
        message = " ".join(str(message).split())
        if not message or (kind, message) == self.last:
            return
        if kind not in COLOURS:
            raise ValueError("Unknown output kind")
        self.last = (kind, message)
        self.entries.append(self.last)
        prefix = "" if kind == "info" else f"{kind.capitalize()}: "
        line = f"{time.strftime('%H:%M:%S')}  {prefix}{message}\n"
        self.text.configure(state="normal")
        self.text.insert("end", line, (kind,))
        if len(self.entries) > MAX_LINES:
            del self.entries[0]
            self.text.delete("1.0", "2.0")
        self.text.configure(state="disabled")
        self.text.see("end")

    def clear(self):
        self.entries.clear()
        self.last = None
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
