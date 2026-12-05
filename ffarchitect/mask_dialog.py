"""Named bit selection while preserving unlisted bits."""
import tkinter as tk
from tkinter import messagebox, ttk


class MaskDialog(tk.Toplevel):
    def __init__(self, parent, variable, labels, bits, signed=False):
        value = int(variable.get())
        minimum = -(1 << (bits - 1)) if signed else 0
        maximum = (1 << (bits - int(signed))) - 1
        if not minimum <= value <= maximum:
            raise ValueError(f"Mask must be {minimum}–{maximum}")
        super().__init__(parent)
        self.title("Choose effects")
        self.transient(parent)
        self.variable, self.bits, self.signed = variable, bits, signed
        self.initial_value = value
        self.original = value & ((1 << bits) - 1)
        self.flags = {}
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Unlisted bits are preserved.").grid(row=0, column=0, columnspan=4, sticky="w")
        for i, label in enumerate(labels):
            if not label:
                continue
            var = tk.BooleanVar(value=bool(self.original & (1 << i)))
            self.flags[i] = var
            ttk.Checkbutton(frame, text=label, variable=var).grid(row=1 + i // 4, column=i % 4, sticky="w", padx=4)
        row = ttk.Frame(frame)
        row.grid(row=2 + (len(labels) - 1) // 4, column=0, columnspan=4, sticky="e", pady=(8, 0))
        ttk.Button(row, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(row, text="Apply", command=self.apply).pack(side="right")

    def apply(self):
        try:
            if int(self.variable.get()) != self.initial_value:
                raise ValueError("The mask changed since this window was opened")
        except ValueError as exc:
            messagebox.showerror("Cannot choose effects", str(exc), parent=self)
            return
        value = self.original
        for bit, enabled in self.flags.items():
            value = (value | (1 << bit)) if enabled.get() else (value & ~(1 << bit))
        if self.signed and value & (1 << (self.bits - 1)):
            value -= 1 << self.bits
        self.variable.set(str(value))
        self.destroy()


def open_mask(parent, variable, labels, bits, signed=False):
    try:
        MaskDialog(parent, variable, labels, bits, signed)
    except ValueError as exc:
        messagebox.showerror("Cannot choose effects", str(exc), parent=parent)
