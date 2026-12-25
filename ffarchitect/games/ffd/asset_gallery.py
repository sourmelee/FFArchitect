"""Searchable, source-local image catalogue for explicit preview bindings.

The catalogue contains known extracted image families only. It never
interprets numeric filename similarity as a runtime asset association.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from collections import OrderedDict

from PIL import ImageTk
from .graphics import fit_image
from .pickers import choose_label

FAMILIES = {
    "btlbg": "Battle background",
    "mc": "Tileset",
    "fldchr": "Character sheet",
    "mon": "Monster sheet",
    "sysimg": "System image",
}
PATTERN = re.compile(r"(btlbg|mc|fldchr|mon|sysimg)([0-9]{1,6})_([0-9]{1,6})(_1)?\.(dat|png)", re.ASCII)
MAX_FILES = 100000
MAX_ASSETS = 20000


@dataclass(frozen=True)
class ImageAsset:
    stem: str
    family: str
    ident: int
    variant: int
    menu: bool
    formats: tuple[str, ...]

    @property
    def label(self):
        return f"{FAMILIES[self.family]} · {self.stem} · {', '.join(self.formats)}"


def catalogue(source, *, families=None, own=()):
    """Enumerate source names, not image contents; deduplicate DAT/PNG. ``own`` = files of the project's own."""
    allowed = set(FAMILIES) if families is None else set(families)
    if not allowed <= FAMILIES.keys():
        raise ValueError("Unknown source image family")
    records = {}
    root = Path(source)
    for count,path in enumerate((*root.iterdir(), *own),1):
        if count>MAX_FILES:
            raise ValueError("Source directory exceeds gallery scan limit")
        match=PATTERN.fullmatch(path.name)
        if not match or match[1] not in allowed or path.is_symlink() or not path.is_file():
            continue
        family,ident,variant,menu,ext=match.groups()
        if menu and family!="fldchr":
            continue
        stem=path.stem
        if stem not in records:
            if len(records)>=MAX_ASSETS:
                raise ValueError("Image catalogue exceeds gallery limit")
            records[stem]=(family,int(ident),int(variant),bool(menu),set())
        records[stem][4].add(ext)
    assets=[ImageAsset(stem,family,ident,variant,menu,tuple(sorted(formats)))
            for stem,(family,ident,variant,menu,formats) in records.items()]
    return tuple(sorted(assets,key=lambda a:(a.family,a.ident,a.variant,a.menu,a.stem)))


def choose_asset(parent, app, *, families=None, current="", title="Choose source image"):
    """Use the shared paged image picker; only decode requested previews."""
    project=app.project
    if project is None:
        raise ValueError("Open an extracted source first")
    entries=catalogue(project.source,families=families,own=project.own_files().values())
    if not entries:
        raise ValueError("No matching extracted source images found")
    choices={entry.label:entry.stem for entry in entries}
    selected_label=next((label for label,stem in choices.items() if stem==current),"")
    cache=OrderedDict()
    def preview(stem):
        if app.project is not project:
            raise ValueError("Project changed; reopen the gallery")
        if stem not in cache:
            image=app.graphics.image(stem)
            if image.width*image.height>16*1024*1024:
                raise ValueError("Image exceeds gallery preview bounds")
            cache[stem]=ImageTk.PhotoImage(fit_image(image,128,96,upscale=False),master=parent)
            if len(cache)>32:
                cache.popitem(last=False)
        cache.move_to_end(stem)
        return cache[stem]
    label=choose_label(parent,title,choices,selected_label,preview=preview)
    if label is None:
        return None
    if app.project is not project:
        raise ValueError("Project changed; reopen the gallery")
    return choices[label]
