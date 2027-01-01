"""Private Android pack exchange for the Dimensions editor."""
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from concurrent.futures import ThreadPoolExecutor

from . import fflmod as mod


def run(app, title, action, done):
    dialog = tk.Toplevel(app)
    dialog.title("FFLmod")
    dialog.transient(app)
    dialog.protocol("WM_DELETE_WINDOW", lambda: None)
    ttk.Label(dialog, text=title, padding=18).pack()
    bar = ttk.Progressbar(dialog, mode="indeterminate", length=320)
    bar.pack(padx=18, pady=(0, 18))
    bar.start()
    dialog.grab_set()
    pool = ThreadPoolExecutor(max_workers=1)
    job = pool.submit(action)

    def poll():
        if not job.done():
            dialog.after(150, poll)
            return
        pool.shutdown()
        dialog.destroy()
        try:
            done(job.result())
        except Exception as exc:
            messagebox.showerror("FFLmod", str(exc), parent=app)
    poll()


def destination(app, title):
    value = filedialog.asksaveasfilename(parent=app, title=title, confirmoverwrite=False)
    return Path(value) if value else None


def add_menu(app, menu, add):
    sub = tk.Menu(menu, tearoff=False)
    add(sub, "Import Android snapshot (.pak)…", lambda: bring(app, False))
    add(sub, "Import and merge ZIP packs…", lambda: bring(app, True))
    sub.add_separator()
    add(sub, "Built-in feature switches…", lambda: switches(app))
    add(sub, "Export Android pack…", lambda: export(app))
    add(sub, "Make FFSeraph module copy…", lambda: module(app))
    add(sub, "Export pack with module edits…", lambda: export(app, True))
    menu.add_cascade(label="FFLmod", menu=sub)
    menu.add_separator()


def bring(app, zipped):
    if not app.can_discard():
        return
    source = getattr(app.project, "clean", getattr(app.project, "source", None))
    if not source or mod.assess_android(source).release_id != "android-1.2.0-core":
        folder = filedialog.askdirectory(parent=app, title="Clean Android 1.2.0 extraction with .msd messages")
        if not folder:
            return
        source = Path(folder)
    if zipped:
        packs = filedialog.askopenfilenames(parent=app, title="Select mod packs (first file wins conflicts)",
                                            filetypes=[("Mod packs", "*.zip")])
        if not packs:
            return
        jar = Path(__file__).resolve().parents[4] / "output" / "FFLmod" / "ArchitectPack.jar"
        if not jar.is_file():
            jar = filedialog.askopenfilename(parent=app, title="Trusted ArchitectPack.jar from your FFLmod build",
                                             filetypes=[("Pack builder", "*.jar")])
        if not jar:
            return
        obb = filedialog.askopenfilename(parent=app, title="Android 1.2.0 main.obb (Cancel to skip for packs without maps)",
                                         filetypes=[("Android expansion", "*.obb")])
    else:
        selected = filedialog.askopenfilename(parent=app, filetypes=[("FFLmod snapshot", "*.pak")])
        if not selected:
            return
    dest = destination(app, "Name a NEW private project folder")
    if not dest:
        return

    def prepare():
        if not zipped:
            return mod.import_pak(source, Path(selected), dest)
        with tempfile.TemporaryDirectory() as tmp:
            pak = Path(tmp) / "compiled.pak"
            mod.compile_zips(jar, packs, obb, pak)
            return mod.import_pak(source, pak, dest)

    run(app, "Preparing an editable Android copy…", prepare, lambda result: app.set_project(*result))


def switches(app):
    project = app.project
    if not isinstance(project, mod.ModProject):
        messagebox.showinfo("FFLmod", "Open an imported FFLmod project first.", parent=app)
        return
    panel = tk.Toplevel(app)
    panel.title("FFLmod features")
    panel.transient(app)
    panel.grab_set()
    ttk.Label(panel, text="These settings control the Android mod.\nUse With switches when importing the pack.",
              padding=12).pack(anchor="w")
    flags = []
    for bit, name in enumerate(mod.FEATURES):
        flag = tk.BooleanVar(panel, not project.off & (1 << bit))
        flags.append(flag)
        ttk.Checkbutton(panel, text=name, variable=flag).pack(anchor="w", padx=12, pady=2)

    def commit():
        project.off = sum(1 << bit for bit, flag in enumerate(flags) if not flag.get())
        panel.destroy()
        app.mark_edited()
        app.save_project()
    ttk.Button(panel, text="Save settings and project", command=commit).pack(pady=12)


def export(app, paired=False):
    if not app.project or app.refuse_drafts("exporting a pack"):
        return
    if paired:
        module_path = filedialog.askopenfilename(parent=app, title="Choose the edited project made from this Android copy",
                                                 filetypes=[("FFSeraph module project", "*.ffarchitect")])
        if not module_path:
            return
    value = filedialog.asksaveasfilename(parent=app, title="New private Android mod pack",
                                         defaultextension=".zip", filetypes=[("FFLmod pack", "*.zip")])
    if not value:
        return
    def build():
        project = mod.from_module(app.project, Path(module_path)) if paired else app.project
        return mod.export_pack(project, Path(value))
    run(app, "Building the Android pack…", build,
        lambda count: messagebox.showinfo("FFLmod", f"Saved {count} files. Keep this ZIP private.\n"
            "Disable the packs it replaces before applying it in the manager.", parent=app))


def module(app):
    if not app.project or app.refuse_drafts("building a module"):
        return
    if not messagebox.askokcancel("FFLmod", "Create a separate editable FFSeraph module with supported maps and tables? "
                                "Keep this Android project unchanged to export compatible tile and numeric edits later.",
                                parent=app):
        return
    dest = destination(app, "Name a NEW module folder")
    if dest:
        run(app, "Converting maps and tables. This may take several minutes…",
            lambda: mod.export_module(app.project, dest),
            lambda _: messagebox.showinfo("FFLmod", f"Open {dest / 'Module.ffarchitect'}", parent=app))
