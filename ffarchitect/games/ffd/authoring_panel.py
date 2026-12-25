"""Shops, random encounters, battles and what monsters do in them, in the FFD window: opening the editors and applying their changes."""
from __future__ import annotations

from .authoring import FAILURES
from .database_fields import FIELDS
from .encounters import Encounters
from .project import digest

WINDOWS = ("shops", "encounters", "battles", "behaviours")
PRICE = {table: next(i for i, field in enumerate(FIELDS[table]) if field.name == "price") for table in ("items", "magic")}


class AuthoringPanel:
    """Part of the FFD window (``window.App``)."""

    def open_author(self, kind, *place):
        """Open or raise one of the editors, at ``place`` when given."""
        from .battle_editor import BattleEditor
        from .behaviour_window import BehaviourWindow
        from .encounter_editor import EncounterEditor
        from .shop_editor import ShopEditor
        if self.needs_project():
            return None
        window = self.raise_tool_window(kind)
        if window is None:
            try:
                window = {"shops": ShopEditor, "encounters": EncounterEditor, "battles": BattleEditor,
                          "behaviours": BehaviourWindow}[kind](self)
            except FAILURES as exc:
                self.error(exc)
                return None
            self.keep_tool_window(kind, window)
        if place:
            window.show(*place)
        return window

    def open_shops(self):
        return self.open_author("shops")

    def open_encounters(self):
        return self.open_author("encounters", *((self.current.ref.key,) if self.current else ()))

    def open_battles(self):
        return self.open_author("battles")

    def open_behaviours(self, *monster):
        """What monsters do in battle, at ``monster`` when given."""
        return self.open_author("behaviours", *monster)

    def open_formation(self, bank, ident):
        return self.open_author("battles", bank, ident)

    # ---- applying -------------------------------------------------------------
    def author(self, change, *args) -> None:
        """Apply one change as one undo step; ValueError when the project refuses it."""
        action = getattr(self, "author_" + change)(*args)
        if action is None:
            return
        self.remember(action)
        self.authored(action[0], action[1])
        self.status.set(f"Changed {action[0]} {action[1]}")

    def author_battle(self, bank, ident, new):
        old = self.project.formation(bank, ident)
        if new == old:
            return None
        self.project.set_formation(bank, ident, new, expected_current=old)
        return "battle", f"{bank}:{ident}", (bank, ident), old, new

    def author_behaviour(self, monster, make):
        """``make()`` gives the parts of the behaviour, or None for the game's; it may add battle texts."""
        project = self.project
        before = project.behaviour_edits, project.name_edits
        try:
            project.set_behaviour(monster, make())
            if project.name_edits:
                project.drop_battle_texts()
        except BaseException:
            project.behaviour_edits, project.name_edits = before
            raise
        after = project.behaviour_edits, project.name_edits
        return None if after == before else ("behaviour", str(monster), (), before, after)

    def author_encounters(self, key, new: Encounters):
        m = self.project.map(key)
        old = self.project.encounters(m)
        if new == old:
            return None
        self.project.set_encounters(key, new, expected_hash=digest(m.source), expected_current=old)
        return "encounters", key, (digest(m.source),), old, new

    def author_shop(self, places, packets):
        """``places`` with their current packets become ``packets``, all or none."""
        changes = [(place, packet) for place, packet in zip(places, packets, strict=True) if packet != place.packet]
        if not changes:
            return None
        self.write_shops([(p.map_key, p.event, p.block, p.packet, packet) for p, packet in changes])
        old = tuple((p.map_key, p.event, p.block, p.packet, packet) for p, packet in changes)
        return "shop", changes[0][0].map_key, (), old, None

    def write_shops(self, changes):
        before = dict(self.project.edits)
        try:
            for key, event, block, old, new in changes:
                self.project.set_command(key, event, block, new, expected_current=old, replace=True)
        except FAILURES:
            self.project.edits = before
            raise

    def author_price(self, table, ident, price):
        project = self.project
        source = digest((project.source / "boot_data.dat").read_bytes())
        old = project.database_values(table, ident)
        new = {**old, PRICE[table]: price}
        if new == old:
            return None
        project.set_database_values(table, ident, new, expected_current=old, expected_hash=source)
        return "database", table, (ident, source), old, new

    # ---- undo and what shows the result ----------------------------------------
    def restore_authored(self, kind, key, location, old, new, reverse) -> bool:
        """Undo or redo of a change made here; False for other kinds."""
        value, expected = (old, new) if reverse else (new, old)
        if kind == "battle":
            self.project.set_formation(*location, value, expected_current=expected)
        elif kind == "behaviour":
            if (self.project.behaviour_edits, self.project.name_edits) != expected:
                raise ValueError("The behaviours changed since")
            self.project.behaviour_edits, self.project.name_edits = value
        elif kind == "encounters":
            self.project.set_encounters(key, value, expected_hash=location[0], expected_current=expected)
        elif kind == "shop":
            self.write_shops([(k, event, block, after, before) if reverse else (k, event, block, before, after)
                              for k, event, block, before, after in old])
        else:
            return False
        return True

    def authored(self, kind, key):
        """After such a change or its undo: names, usages and open windows."""
        if kind in ("battle", "compared"):
            self._namer = None
            if self._usage_scanner is not None:
                self._usage_scanner.formations = self.formation_monsters()
        if kind == "shop" and self.current:
            selection = self.event_list.curselection()
            self.load_events(selection[0] if selection else None)
        if kind in ("database", "compared") and self.database_window is not None and self.database_window.winfo_exists():
            for table in (key,) if kind == "database" else tuple(self.database_window.views):
                self.database_window.show_row(table)
        for name in WINDOWS:
            if (window := self.tool_window(name)) is not None:
                window.refresh()

    def formation_monsters(self) -> dict:
        """{bank: {number: (monster, ...)}} for Find usages."""
        return {bank: {ident: tuple(member.monster for member in battle.members) for ident, battle in battles.items()}
                for bank, battles in self.project.formations().items()}
