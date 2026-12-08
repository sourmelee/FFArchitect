"""Minimal hover tooltips for Tk widgets."""
from __future__ import annotations

import tkinter as tk

DELAY_MS = 500


class Tooltip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.window = None
        self.pending = None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, _event=None):
        self.cancel()
        self.pending = self.widget.after(DELAY_MS, self.show)

    def cancel(self):
        if self.pending is not None:
            try:
                self.widget.after_cancel(self.pending)
            except tk.TclError:
                pass
            self.pending = None

    def show(self):
        self.pending = None
        if self.window is not None or not self.widget.winfo_exists():
            return
        x = self.widget.winfo_rootx() + 4
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        self.window.wm_geometry(f"+{x}+{y}")
        text = self.text() if callable(self.text) else self.text
        tk.Label(self.window, text=text, background="#ffffe0", foreground="#000000",
                 relief="solid", borderwidth=1, padx=4, pady=1).pack()

    def hide(self, _event=None):
        self.cancel()
        if self.window is not None:
            self.window.destroy()
            self.window = None
