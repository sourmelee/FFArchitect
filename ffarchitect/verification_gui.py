"""Tk verification front end; worker threads never access Tk objects."""
from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .verification_runner import TileRunConfig, run_tile_scenario, check_tile_environment
from .verification_profile import load_profile, save_profile, SUFFIX


FIELDS = (
    ("source", "Extracted original assets", True),
    ("original_obb", "Original OBB", False),
    ("checkout", "FFDeus checkout", True),
    ("python", "FFDeus Python interpreter", False),
    ("library", "Original ARM64 library", False),
    ("resources", "Original raw resources", True),
    ("native_graphics", "Native graphics bridge", False),
    ("input_bridge", "Native input bridge", False),
    ("control_script", "First-slot control replay", False),
    ("initial_save_dir", "Prepared test saves", True),
    ("output_parent", "Private output parent (outside checkouts)", True),
)


class VerificationDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.title("Verification runner — FFDeus")
        self.geometry("990x760")
        self.minsize(760, 660)
        self.busy = False
        self.cancel_event = threading.Event()
        self.events = queue.Queue()
        self.summary = None
        self.inputs = {}
        self.controls = []
        self.protocol("WM_DELETE_WINDOW", self.close)

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text="Original-engine tile regression: map 0:0:1, layer 0, (66,81), 32 → 0",
                  font=("TkDefaultFont", 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(frame, text="Builds a fresh isolated test project (not the open editor project), "
                  "then runs the original, unchanged repack and modified OBB. "
                  "FFSeraph, FFLmod and retail-device tests are not run here.",
                  wraplength=720).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 8))
        for row, (name, label, directory) in enumerate(FIELDS, 2):
            var = tk.StringVar()
            self.inputs[name] = var
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            entry = ttk.Entry(frame, textvariable=var)
            entry.grid(row=row, column=1, sticky="ew", pady=2)
            button = ttk.Button(frame, text="Browse…", command=lambda n=name, d=directory: self.browse(n, d))
            button.grid(row=row, column=2, padx=(6, 0), pady=2)
            self.controls.extend((entry, button))
        if getattr(app, "project", None) is not None:
            self.inputs["source"].set(str(app.project.source))
        row = len(FIELDS) + 2
        ttk.Label(frame, text="Timeout per replay (seconds)").grid(row=row, column=0, sticky="w", pady=2)
        self.timeout = tk.StringVar(value="600")
        timeout_entry = ttk.Entry(frame, textvariable=self.timeout, width=12)
        timeout_entry.grid(row=row, column=1, sticky="w")
        self.controls.append(timeout_entry)
        row += 1
        buttons = ttk.Frame(frame)
        buttons.grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
        self.start_button = ttk.Button(buttons, text="Run tile regression", command=self.start)
        self.start_button.pack(side="left")
        self.check_button = ttk.Button(buttons, text="Check setup", command=lambda: self.start(check_only=True))
        self.check_button.pack(side="left", padx=6)
        self.controls.append(self.check_button)
        self.cancel_button = ttk.Button(buttons, text="Stop after current phase", command=self.cancel,
                                        state="disabled")
        self.cancel_button.pack(side="left", padx=6)
        self.copy_button = ttk.Button(buttons, text="Copy shareable summary", command=self.copy_summary,
                                      state="disabled")
        self.copy_button.pack(side="left")
        self.load_button = ttk.Button(buttons, text="Load profile", command=self.load_profile)
        self.load_button.pack(side="left", padx=(6, 0))
        self.save_button = ttk.Button(buttons, text="Save new profile", command=self.save_profile)
        self.save_button.pack(side="left", padx=(6, 0))
        self.controls.extend((self.load_button, self.save_button))
        self.status = tk.StringVar(value="Ready. Select prepared test saves, not personal live saves.")
        ttk.Label(frame, textvariable=self.status, wraplength=720).grid(
            row=row + 1, column=0, columnspan=3, sticky="w", pady=(0, 6))
        output = ttk.Frame(frame)
        output.grid(row=row + 2, column=0, columnspan=3, sticky="nsew")
        frame.rowconfigure(row + 2, weight=1)
        self.output = tk.Text(output, height=10, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(output, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.output.pack(side="left", fill="both", expand=True)

    def browse(self, name, directory):
        chooser = filedialog.askdirectory if directory else filedialog.askopenfilename
        selected = chooser(parent=self, title="Select " + name.replace("_", " "))
        if selected:
            self.inputs[name].set(selected)
            if name == "checkout":
                self.fill_checkout_defaults(Path(selected))

    def fill_checkout_defaults(self, checkout):
        candidates = {
            "python": (checkout / ".venv/Scripts/python.exe", checkout / ".venv/bin/python"),
            "library": (checkout.parent / "libjniproxy.so",),
            "original_obb": (checkout.parent / "main.obb",),
            "resources": (checkout / "local/resources",),
            "native_graphics": (checkout / "build/Release/ffdeus_graphics_bridge.dll",),
            "input_bridge": (checkout / "build/Release/ffdeus_input_bridge.dll",),
            "control_script": (checkout / "tests/fixtures/load_first_slot_controls.json",),
        }
        for name, choices in candidates.items():
            if not self.inputs[name].get():
                for path in choices:
                    if path.exists():
                        self.inputs[name].set(str(path))
                        break

    def set_output(self, value):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", value)
        self.output.configure(state="disabled")

    def config(self):
        values = {name: var.get().strip() for name, var in self.inputs.items()}
        if not all(values.values()):
            raise ValueError("All input and output paths must be selected.")
        return TileRunConfig(**{name: Path(value) for name, value in values.items()},
                             timeout=float(self.timeout.get()))

    def load_profile(self):
        path = filedialog.askopenfilename(parent=self, title="Load private verification profile",
                                          filetypes=[("Verification profiles", "*" + SUFFIX)])
        if not path:
            return
        try:
            config = load_profile(Path(path))
            for name, var in self.inputs.items():
                var.set(str(getattr(config, name)))
            self.timeout.set(str(config.timeout))
            self.status.set("Profile loaded. Review the paths and check setup before running.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Verification profile", str(exc), parent=self)

    def save_profile(self):
        try:
            config = self.config()
            path = filedialog.asksaveasfilename(parent=self, title="Save a NEW private verification profile",
                                                defaultextension=SUFFIX,
                                                filetypes=[("Verification profiles", "*" + SUFFIX)])
            if path:
                save_profile(Path(path), config)
                self.status.set("Private profile saved. Do not share or commit it; it contains local paths.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Verification profile", str(exc), parent=self)

    def start(self, check_only=False):
        if self.busy:
            return
        try:
            config = self.config()
        except ValueError as exc:
            messagebox.showerror("Verification", str(exc), parent=self)
            return
        if not check_only and not messagebox.askyesno(
                "Run isolated verification?",
                "Close the source game first. Use the prepared test-save pair, not a live personal save. "
                "This runs three bounded FFDeus processes and creates two full private OBB copies. "
                "Nothing is installed or uploaded. Continue?", parent=self):
            return
        self.busy = True
        self.summary = None
        self.cancel_event.clear()
        for control in self.controls:
            control.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="disabled" if check_only else "normal")
        self.copy_button.configure(state="disabled")
        self.set_output("")
        self.status.set("Checking prerequisites…" if check_only else "Preparing isolated scenario…")
        try:
            messages, cancel = self.events, self.cancel_event

            def work():
                try:
                    if check_only:
                        messages.put(("preflight", check_tile_environment(config)))
                    else:
                        result = run_tile_scenario(config, progress=lambda s: messages.put(("phase", s)),
                                                   cancelled=cancel.is_set)
                        messages.put(("result", result))
                except Exception as exc:
                    messages.put(("error", f"{type(exc).__name__}: {exc}"))

            threading.Thread(target=work, name="ffarchitect-verification", daemon=False).start()
        except RuntimeError as exc:
            self.finish()
            self.status.set("Could not start worker")
            self.set_output(str(exc))
            return
        self.after(100, self.poll)

    def poll(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "phase":
                self.status.set(("Stop requested after phase: " if self.cancel_event.is_set() else "Running: ")
                                + value.replace("_", " "))
            elif kind == "preflight":
                self.finish()
                self.status.set("Setup " + value["status"] + " — prerequisites only, no game run")
                self.set_output(json.dumps(value, indent=2))
                return
            elif kind == "result":
                self.summary = value.summary
                self.finish()
                self.copy_button.configure(state="normal")
                self.status.set("Scenario " + self.summary["status"] + " — see report")
                detail = "\nLocal diagnostic: " + value.local_error if value.local_error else ""
                self.set_output(f"Private run directory: {value.directory}{detail}\n\n"
                                + json.dumps(self.summary, indent=2))
                return
            elif kind == "error":
                self.finish()
                self.status.set("Blocked — could not prepare or complete report")
                self.set_output(value)
                return
        if self.busy:
            self.after(100, self.poll)

    def finish(self):
        self.busy = False
        for control in self.controls:
            control.configure(state="normal")
        self.start_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")

    def cancel(self):
        if self.busy:
            self.cancel_event.set()
            self.cancel_button.configure(state="disabled")
            self.status.set("Stop requested. The current build/replay must finish or reach its timeout.")

    def copy_summary(self):
        if self.summary is not None:
            self.clipboard_clear()
            self.clipboard_append(json.dumps(self.summary, indent=2))
            self.status.set("Shareable summary copied; private paths, captures and logs excluded.")

    def close(self):
        if self.busy:
            messagebox.showinfo("Verification running", "Request a stop and wait for the current phase to finish.",
                                parent=self)
            return
        self.destroy()
