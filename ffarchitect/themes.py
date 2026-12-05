"""Reversible Tk appearance presets, without recoloring game graphics."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

THEMES = ("Light", "Dark", "Classic")


def apply_theme(root, name):
    if name not in THEMES:
        raise ValueError("Unknown editor theme")
    style = ttk.Style(root)
    available = style.theme_names()
    preferred = "classic" if name == "Classic" else "clam"
    style.theme_use(preferred if preferred in available else style.theme_use())
    dark = name == "Dark"
    bg, fg, field, select = (("#292d32", "#e7e9ed", "#202328", "#42618a") if dark
                             else ("#eeeeee", "#222222", "#ffffff", "#b9d6f2"))
    style.configure(".", background=bg, foreground=fg, fieldbackground=field)
    for widget in ("TEntry", "TCombobox", "TSpinbox", "Treeview"):
        style.configure(widget, fieldbackground=field, foreground=fg)
    style.map("TCombobox", fieldbackground=[("readonly", field)], foreground=[("readonly", fg)])
    style.map("Treeview", background=[("selected", select)], foreground=[("selected", fg)])
    root.configure(background=bg)
    for widget in ("Listbox", "Text", "Entry"):
        for option, value in (("background", field), ("foreground", fg),
                              ("selectBackground", select), ("selectForeground", fg)):
            root.option_add(f"*{widget}.{option}", value, 80)
    root.option_add("*Menu.background", bg, 80)
    root.option_add("*Menu.foreground", fg, 80)

    def visit(widget):
        if isinstance(widget, (tk.Listbox, tk.Text, tk.Entry)) and not isinstance(widget, ttk.Widget):
            widget.configure(background=field, foreground=fg,
                             selectbackground=select, selectforeground=fg)
            if isinstance(widget, (tk.Text, tk.Entry)):
                widget.configure(insertbackground=fg)
        elif isinstance(widget, (tk.Toplevel, tk.Menu)):
            widget.configure(background=bg)
            if isinstance(widget, tk.Menu):
                widget.configure(foreground=fg)
        for child in widget.winfo_children():
            visit(child)
    visit(root)
