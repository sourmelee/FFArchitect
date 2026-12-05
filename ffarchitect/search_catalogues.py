"""Read-only search catalogues. Results retain exact bank or block identities."""
from __future__ import annotations

from .messages import message_slots, _text
from .event_commands import category, command_fields, description, name
from .pickers import choose_label


def dialogue_catalogue(project):
    """Read each effective English story bank once, reporting partial coverage."""
    choices, issues = {}, []
    readable = 0
    for bank in range(16):
        try:
            raw = project.effective_message_file(bank)
            slots = message_slots(raw)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            issues.append(f"Bank {bank}: {exc}")
            continue
        readable += 1
        invalid = 0
        for ident, (text, speaker) in enumerate(slots):
            try:
                line = " ".join(_text(raw, text).split())
                who = " ".join(_text(raw, speaker).split())
            except ValueError:
                invalid += 1
                continue
            label = f"[{bank}:{ident}] {who + ' — ' if who else ''}{line or '(empty message)'}"
            choices[label] = (bank, ident)
        if invalid:
            issues.append(f"Bank {bank}: {invalid} undecodable English records omitted")
    return choices, readable, issues


def search_dialogue(parent, project, current=None):
    """Return chosen identity and coverage diagnostics, without applying edits."""
    choices, readable, issues = dialogue_catalogue(project)
    label = next((name for name, value in choices.items() if value == current), "")
    selected = choose_label(parent, f"English dialogue search — {readable}/16 banks, "
                            f"{len(issues)} coverage warnings", choices, label)
    return choices.get(selected), readable, issues


def command_catalogue(packets, resolve=None):
    """Search operations, raw bytes and decoded field names/values.

    Optional name resolver may supply labels, but never changes the identity.
    Unsupported bytes remain searchable as raw hex, not invented operands.
    """
    result = {}
    for index, packet in enumerate(packets):
        fields = command_fields(packet)
        parts = []
        for field in fields:
            value = field.read(packet)
            choice = next((label for ident, label in field.choices if ident == value), "")
            reference = resolve(packet, field, value) if resolve is not None else ""
            labels = " / ".join(dict.fromkeys(x for x in (choice, reference) if x))
            parts.append(f"{field.name}: {value}" + (f" ({labels})" if labels else ""))
        operands = " · ".join(parts)
        state = "editable" if fields else "read-only"
        detail = " ".join(description(packet).split())
        key = (f"Block {index} — {name(packet)} [{category(packet)}; {state}]"
               f" · {operands or 'No decoded editable operands'}"
               f" · Raw: {packet.hex(' ') or '(empty)'} · {detail}")
        result[key] = index
    return result
