"""What the shared pickers choose from in FFD: story messages and banks."""
from __future__ import annotations

from ...core import pickers
from ...core.pickers import ChoiceDialog, choose_into, choose_label, matching_labels  # noqa: F401  (old home)
from .messages import message_slots, _text


def message_choices(project, bank):
    """Read the effective bank once; include existing edits and full searchable text."""
    data = project.effective_message_file(bank)
    choices = {}
    for ident, (text, speaker) in enumerate(message_slots(data)):
        try:
            dialogue = " ".join(_text(data, text).split())
            who = " ".join(_text(data, speaker).split())
            label = f"{ident}: {who + ' — ' if who else ''}{dialogue or '(empty message)'}"
        except ValueError:
            label = f"{ident}: (undecodable original message)"
        choices[label] = ident
    return choices


def bank_choices(app, source=None):
    """Use observed map names as context, not invented chapter names."""
    source = source if source is not None else app.project.source
    result = {}
    for bank in range(16):
        if not any((source / f"msg{bank}.{suffix}").is_file() for suffix in ("msd", "dat")):
            continue
        names = []
        if app.project is not None and app.project.source == source:
            for ref in app.project.maps.values():
                name = app.map_names.get(ref.key)
                if ref.group == bank and name and name not in names:
                    names.append(name)
        context = ", ".join(names[:4])
        result[f"Bank {bank} — {context or 'Story dialogue'}"] = bank
    return result


def choose_bank(parent, app, source=None, current=None):
    choices = bank_choices(app, source)
    selected = pickers.choose_label(parent, "Select story bank", choices,
                            next((k for k, v in choices.items() if v == current), ""))
    return choices[selected] if selected is not None else None
