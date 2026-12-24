"""Local, bounded brush library. No native assets or project writes."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from ...core.tile_brush import TileBrush, MAX_BRUSH_CELLS
from .chip_properties import chip_records, CONST_SPEED
from ...core.paths import checkout_root

FORMAT = "ffarchitect.brushes/1"
MAX_BYTES = 2 * 1024 * 1024
MAX_ENTRIES = 128
HASH = re.compile(r"[0-9a-f]{64}\Z")


def bounded_bytes(path, limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit+1)
    if len(raw)>limit:
        raise ValueError(f"{Path(path).name} exceeds size limit")
    return raw


def metadata_identity(source, brush, info):
    """Conservative exact metadata match, including chip zero if present."""
    source=Path(source)
    capk=bounded_bytes(source/"capk.dat",16*1024*1024)
    constants=bounded_bytes(source/"field_constant.dat",1024*1024)
    if len(constants)<CONST_SPEED+8:
        raise ValueError("Field constants are truncated")
    slots=[]
    for slot in sorted({word>>8 for word in brush.words}):
        mc,variant=info[f"mc_id_slot{slot}"],info[f"variant_slot{slot}"]
        slots.append((slot,mc,variant))
        rows=chip_records(capk,mc,slot)
        if any((word&255)>=len(rows) for word in brush.words if word>>8==slot):
            raise ValueError(f"Brush contains chips without metadata in slot {slot}")
    # Include the used slot mapping even when a slot contributes only word 0.
    # Hash the complete metadata bytes, not just decoded fields.
    chip_hash=hashlib.sha256(capk).digest()
    slot_bytes=json.dumps(slots,separators=(",",":")).encode("ascii")
    return (hashlib.sha256(b"ffarchitect.brush-chip/1\0"+chip_hash+slot_bytes).hexdigest(),
            hashlib.sha256(constants).hexdigest())


def text_field(value, limit, field):
    if (not isinstance(value,str) or not value.strip() or len(value)>limit
            or value!=value.strip() or any(ord(c)<32 or ord(c)==127 for c in value)):
        raise ValueError(f"Invalid brush {field}")
    return value


def hash_field(value):
    if not isinstance(value,str) or not HASH.fullmatch(value):
        raise ValueError("Invalid brush fingerprint")
    return value


@dataclass(frozen=True)
class SavedBrush:
    name: str
    category: str
    brush: TileBrush
    metadata: tuple[str,str]

    def validate_destination(self, info, sheets, source):
        # Validate atlas identity without requiring the brush to fit the
        # current map. Placement still checks bounds and native write gates.
        from ...core.tile_brush import sheet_identity, check_word
        for word in set(self.brush.words):
            check_word(word,sheets)
        for slot,identity in self.brush.identities:
            if sheet_identity(info,sheets,slot)!=identity:
                raise ValueError(f"Saved brush tileset slot {slot} does not match")
        if metadata_identity(source,self.brush,info)!=self.metadata:
            raise ValueError("Saved brush chip metadata or field constants do not match")


def encode(entry):
    b=entry.brush
    return {"name":entry.name,"category":entry.category,"width":b.width,"height":b.height,
            "words":list(b.words),"identities":[[slot,list(identity[:3])+[list(identity[3]),*identity[4:]]]
                                              for slot,identity in b.identities],
            "metadata":list(entry.metadata)}


def decode(data):
    if not isinstance(data,dict) or set(data)!={"name","category","width","height","words","identities","metadata"}:
        raise ValueError("Invalid saved brush fields")
    name=text_field(data["name"],100,"name")
    category=text_field(data["category"],60,"category")
    w,h=data["width"],data["height"]
    if type(w) is not int or type(h) is not int or w<1 or h<1 or w*h>MAX_BRUSH_CELLS:
        raise ValueError("Invalid brush dimensions")
    words=data["words"]
    if not isinstance(words,list) or len(words)!=w*h or any(type(v) is not int or not 0<=v<=511 for v in words):
        raise ValueError("Invalid brush tile words")
    identities=data["identities"]
    if not isinstance(identities,list) or len(identities)>2:
        raise ValueError("Invalid tileset identities")
    result=[]
    for pair in identities:
        if not isinstance(pair,list) or len(pair)!=2:
            raise ValueError("Invalid tileset identity")
        slot,identity=pair
        if type(slot) is not int or slot not in (0,1) or not isinstance(identity,list) or len(identity)!=6:
            raise ValueError("Invalid tileset identity")
        mc,variant,size,dims,mode,digest=identity
        if (type(mc) is not int or not 0<=mc<=32767 or type(variant) is not int or not 0<=variant<=255
                or type(size) is not int or size not in (16,32) or not isinstance(dims,list) or len(dims)!=2
                or any(type(v) is not int or not size<=v<=16384 for v in dims)
                or mode not in ("RGBA","RGB","P","LA","L","1","CMYK")):
            raise ValueError("Invalid tileset identity fields")
        result.append((slot,(mc,variant,size,tuple(dims),mode,hash_field(digest))))
    if [slot for slot,_ in result]!=sorted({word>>8 for word in words if word}):
        raise ValueError("Missing or duplicate used-slot identities")
    metadata=data["metadata"]
    if not isinstance(metadata,list) or len(metadata)!=2:
        raise ValueError("Invalid chip metadata fingerprints")
    return SavedBrush(name,category,TileBrush(w,h,tuple(words),tuple(result)),
                      tuple(hash_field(v) for v in metadata))


def no_duplicates(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key]=value
    return result


def validated_entries(entries):
    if len(entries)>MAX_ENTRIES:
        raise ValueError("Brush library is full")
    result=tuple(decode(encode(e)) for e in entries)
    names=[(e.category.casefold(),e.name.casefold()) for e in result]
    if len(set(names))!=len(names):
        raise ValueError("Brush name already exists in this category")
    return result


def read_brush_document(path):
    """Read an explicit existing document; a missing import is an error."""
    raw=bounded_bytes(path,MAX_BYTES)
    data=json.loads(raw.decode("utf-8"),object_pairs_hook=no_duplicates)
    if not isinstance(data,dict) or set(data)!={"format","brushes"} or data["format"]!=FORMAT:
        raise ValueError("Unsupported brush library format")
    if not isinstance(data["brushes"],list) or len(data["brushes"])>MAX_ENTRIES:
        raise ValueError("Invalid brush library size")
    return validated_entries(tuple(decode(e) for e in data["brushes"]))


def load_library(path):
    try:
        return read_brush_document(path)
    except FileNotFoundError:
        return ()


def brush_document(entries):
    entries = validated_entries(tuple(entries))
    raw = (json.dumps({"format": FORMAT, "brushes": [encode(e) for e in entries]},
                      ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Brush library exceeds size limit")
    return raw


def merge_brushes(existing, incoming):
    """Skip identical entries; reject differing entries with the same label."""
    existing = validated_entries(tuple(existing))
    incoming = validated_entries(tuple(incoming))
    known = {(e.category.casefold(), e.name.casefold()): e for e in existing}
    added = []
    skipped = 0
    for entry in incoming:
        key = entry.category.casefold(), entry.name.casefold()
        if key in known:
            if known[key] != entry:
                raise ValueError(f"Conflicting brush name: {entry.category} / {entry.name}")
            skipped += 1
        else:
            added.append(entry)
            known[key] = entry
    merged = validated_entries((*existing, *added))
    brush_document(merged)
    return merged, len(added), skipped


def export_brushes(path, entries, *, source, workspace):
    """Publish a complete new exchange file without replacing anything."""
    path = Path(path)
    resolved = path.resolve()
    source = Path(source).resolve()
    checkout = checkout_root()
    library = library_path(workspace, source)
    if (path.is_symlink() or resolved.suffix.lower() != ".ffbrush"
            or resolved in (Path(workspace).resolve(), library)
            or resolved == source or source in resolved.parents
            or resolved == checkout or checkout in resolved.parents):
        raise ValueError("Export a new .ffbrush file outside the source and editor checkout")
    if not entries:
        raise ValueError("Choose at least one brush to export")
    raw = brush_document(entries)
    # A same-directory temporary file and no-clobber hard link publish a
    # complete document atomically. Unsupported filesystems fail explicitly.
    fd, temporary = tempfile.mkstemp(prefix=".brush-export-", suffix=".tmp", dir=resolved.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.link(temporary, resolved)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def library_path(workspace, source):
    workspace = Path(workspace).resolve()
    path = workspace.with_name("brushes.json")
    lock = path.with_name(path.name + ".lock")
    source = Path(source).resolve()
    checkout = checkout_root()
    for candidate in (path, lock):
        resolved = candidate.resolve()
        if (candidate.is_symlink() or resolved == workspace or resolved == source
                or source in resolved.parents or resolved == checkout or checkout in resolved.parents):
            raise ValueError("Brush library must be outside the source and editor checkout")
    return path


def relabel_brush(entries, entry, name, category, *, duplicate=False):
    """Change only the editor label, never the captured words or fingerprints."""
    if entry not in entries:
        raise ValueError("Brush no longer exists; reopen the library")
    updated = SavedBrush(text_field(name, 100, "name"),
                         text_field(category, 60, "category"),
                         entry.brush, entry.metadata)
    if duplicate:
        result = (*entries, updated)
    else:
        result = tuple(updated if e == entry else e for e in entries)
    return validated_entries(result), updated


@contextmanager
def library_write_lock(path, *, kind="Brush"):
    """Serialize cooperating writers using a persistent OS-locked sidecar.

    Never unlink the sidecar: another process may already have it open.
    Closing the handle releases the OS lock, including on process exit.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    with lock_path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise OSError(f"{kind} library is locked or unavailable; reopen it and retry") from exc
        yield


def save_library(path, entries, *, expected):
    """Validate and replace while holding the same lock as other writers."""
    path = Path(path)
    raw = brush_document(entries)
    with library_write_lock(path):
        if load_library(path) != expected:
            raise ValueError("Brush library changed; reopen it")
        fd, tmp = tempfile.mkstemp(prefix=".brushes-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
