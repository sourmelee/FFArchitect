"""Shop editor: what each shop of the game sells."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from PIL import ImageTk

from .authoring import FAILURES, Authoring, NumberField, RowList
from .authoring_panel import PRICE
from .database import named_choices
from .pickers import choose_label, message_choices
from .shops import KEY_ITEM, MOST, TABLES, Stock, by_stock, scan_shops, write_stock

KINDS = {0: "Items", 1: "Magic"}


class ShopEditor(Authoring):
    KEY, TITLE, OPERATION = "shops", "Shops", "fixed_event_packets"

    def __init__(self, app):
        super().__init__(app)
        self.shops, self.stamp = {}, None
        self.at = None                       # (map key, event, block) of the shown shop's first place
        self.photos = {}
        panes = ttk.Panedwindow(self.outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes), ttk.Frame(panes, padding=(8, 0, 0, 0))
        panes.add(left, weight=2)
        panes.add(right, weight=3)
        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 4))
        self.chapters = {"All chapters": None}
        self.chapters.update({app.knowledge.chapter(group) or f"Bank {group}": group
                              for group in sorted({ref.group for ref in self.project.maps.values()})})
        self.chapter = tk.StringVar(self, value="All chapters")
        box = ttk.Combobox(bar, textvariable=self.chapter, values=tuple(self.chapters), state="readonly", width=26)
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _event: self.fill_shops())
        ttk.Label(bar, text="Search").pack(side="left", padx=(8, 4))
        self.query = tk.StringVar(self)
        search = ttk.Entry(bar, textvariable=self.query)
        search.pack(side="left", fill="x", expand=True)
        self.query.trace_add("write", lambda *_: self.fill_shops())
        self.list = RowList(left, (("Shop", 210), ("Title", 110), ("Sells", 50), ("Goods", 50), ("Places", 50)), self.show_shop)
        self.list.pack(fill="both", expand=True)

        head = ttk.Frame(right)
        head.pack(fill="x")
        self.title_text = tk.StringVar(self)
        ttk.Label(head, textvariable=self.title_text, wraplength=430, justify="left").pack(side="left")
        self.title_button = ttk.Button(head, text="Change title...", command=self.change_title)
        self.title_button.pack(side="right")
        self.goods = RowList(right, (("Goods", 200), ("Price", 80), ("Description", 330)), self.show_goods, self.replace, 12)
        self.goods.pack(fill="both", expand=True, pady=4)
        buttons = ttk.Frame(right)
        buttons.pack(fill="x")
        self.buttons = {}
        for key, text, command in (("add", "Add...", self.add), ("replace", "Replace...", self.replace),
                                   ("remove", "Remove", self.remove), ("up", "Up", lambda: self.move(-1)),
                                   ("down", "Down", lambda: self.move(1))):
            self.buttons[key] = ttk.Button(buttons, text=text, command=command)
            self.buttons[key].pack(side="left", padx=(0, 6))
        price = ttk.Frame(right)
        price.pack(fill="x", pady=(6, 0))
        self.price = NumberField(price, "Price", 0, 99_999_999, self.change_price, 10).pack()
        self.record_button = ttk.Button(price, text="Open in the database", command=self.open_record)
        self.record_button.pack(side="left")
        ttk.Label(price, text="A price is the same in every shop.").pack(side="left", padx=8)
        where = ttk.LabelFrame(right, text="Where this shop is", padding=6)
        where.pack(fill="both", expand=True, pady=(8, 0))
        self.scope = tk.StringVar(self, value="all")
        self.scopes = [ttk.Radiobutton(where, variable=self.scope, value=value, text=text) for value, text in (
            ("all", "Changes apply to all of these places"), ("one", "Changes apply only to the selected place"))]
        for button in self.scopes:
            button.pack(anchor="w")
        self.places = RowList(where, (("Map", 200), ("Number", 80), ("Event", 60), ("Block", 60)), None, self.open_place, 4)
        self.places.pack(fill="both", expand=True, pady=4)
        ttk.Button(where, text="Open the event", command=self.open_place).pack(anchor="w")
        self.refresh()
        search.focus_set()

    # ---- reading ----------------------------------------------------------------
    def name(self, kind, ident) -> str:
        return self.app.namer().name((TABLES[kind], ident)) or f"{'Item' if kind == 0 else 'Spell'} {ident}"

    def rows(self, kind) -> dict:
        return {row.id: row for row in self.app.context.rows(TABLES[kind])}

    def names_changed(self):
        self.fill_shops()                    # no shop changed: the maps need not be read again
        self.show_target()

    def refresh(self):
        places, failed = scan_shops(self.project)
        self.shops = {(p[0].map_key, p[0].event, p[0].block): (stock, p) for stock, p in by_stock(places).items()}
        if self.at not in self.shops and self.at is not None:
            # another place of a shop comes first now, or the changed place joined another shop
            self.at = next((at for at, (_stock, found) in self.shops.items()
                            if any((p.map_key, p.event, p.block) == self.at for p in found)), None)
        self.fill_shops()
        self.show_target()
        if failed:
            self.note.set(f"{len(failed)} maps could not be read, for example {failed[0]}")

    def shop_name(self, places) -> str:
        names = list(dict.fromkeys(self.app.namer().name(("map", p.map_key)) for p in places))
        return names[0] + (f" and {len(names) - 1} more" if len(names) > 1 else "")

    def fill_shops(self):
        group, words, rows = self.chapters[self.chapter.get()], self.query.get().casefold().split(), []
        for at, (stock, places) in self.shops.items():
            if group is not None and not any(self.project.maps[p.map_key].group == group for p in places):
                continue
            title = self.title_of(stock.title, places)
            text = " ".join([title, *(self.app.namer().name(("map", p.map_key)) + " " + p.map_key for p in places),
                             KINDS[stock.kind], *(self.name(stock.kind, ident) for ident in stock.goods)]).casefold()
            if all(word in text for word in words):
                rows.append((at, (self.shop_name(places), title, KINDS[stock.kind], len(stock.goods), len(places)), None))
        if self.at not in {row[0] for row in rows}:
            self.at = rows[0][0] if rows else None
        self.list.fill(rows, (self.at,))
        self.show_shop()

    def show(self, map_key, event, block):
        """Go to the shop of one command."""
        self.chapter.set("All chapters")
        self.query.set("")
        for at, (_stock, places) in self.shops.items():
            if any((p.map_key, p.event, p.block) == (map_key, event, block) for p in places):
                self.at = at
                self.fill_shops()
                self.places.select(((map_key, event, block),))

    # ---- the shown shop -----------------------------------------------------------
    @property
    def stock(self) -> Stock | None:
        return self.shops[self.at][0] if self.at in self.shops else None

    def icon(self, row):
        kind = row.fields.get("item_type") if row is not None else None
        if kind not in self.photos:
            try:
                image, _note = self.app.graphics.item(row)
                self.photos[kind] = ImageTk.PhotoImage(image, master=self)
            except (*FAILURES, AttributeError, tk.TclError):
                self.photos[kind] = None
        return self.photos[kind]

    def show_shop(self):
        self.at = self.list.selected()
        stock = self.stock
        if stock is None:
            self.title_text.set("No shop matches")
            self.goods.fill([])
            self.places.fill([])
        else:
            places = self.shops[self.at][1]
            records, rows = self.rows(stock.kind), []
            for index, ident in enumerate(stock.goods):
                record = records.get(ident)
                rows.append((index, (f"{self.name(stock.kind, ident)}  [{ident}]", f"{self.price_of(stock.kind, ident):,}"
                                     if record is not None else "", " ".join(record.desc.split()) if record is not None else ""),
                             self.icon(record) if stock.kind == 0 else None))
            self.goods.fill(rows)
            self.title_text.set(f"{self.shop_name(places)}: {KINDS[stock.kind].lower()} shop"
                                + (f", titled \"{title}\"" if (title := self.title_of(stock.title, places)) else ""))
            self.places.fill([((p.map_key, p.event, p.block), (self.app.namer().name(("map", p.map_key)), p.map_key, p.event_id,
                                                               p.block), None) for p in places])
            if not self.places.selected_all():
                self.places.select(((places[0].map_key, places[0].event, places[0].block),))
            for button in self.scopes:
                button.configure(state="normal" if len(places) > 1 else "disabled")
        self.show_goods()

    def title_of(self, ident, places) -> str:
        return self.app.namer().messages(self.project.maps[places[0].map_key].group).get(ident, "")

    def price_of(self, kind, ident) -> int:
        return self.project.database_values(TABLES[kind], ident)[PRICE[TABLES[kind]]]

    def show_goods(self):
        stock, index = self.stock, self.goods.selected()
        chosen, able = stock is not None and index is not None, self.writable
        count = len(stock.goods) if stock else 0
        for key, on in (("add", stock is not None and count < MOST[stock.kind]), ("replace", chosen),
                        ("remove", chosen and count > 1), ("up", chosen and index > 0), ("down", chosen and index < count - 1)):
            self.buttons[key].configure(state="normal" if on and able else "disabled")
        self.title_button.configure(state="normal" if stock is not None and able else "disabled")
        self.record_button.configure(state="normal" if chosen else "disabled")
        price = None
        if chosen:
            try:
                price = self.price_of(stock.kind, stock.goods[index])
            except FAILURES:
                pass
        self.price.show(price, "fixed_database_fields" in self.project.android.operations)

    # ---- changes ------------------------------------------------------------------
    def change(self, stock, select=None):
        shown, places = self.at, self.shops[self.at][1]
        if self.scope.get() == "one":
            wanted = self.places.selected()
            places = [p for p in places if (p.map_key, p.event, p.block) == wanted]
            if not places:
                return
            self.at = wanted
        if not self.author("shop", places, [write_stock(p.packet, stock) for p in places]):
            self.at = shown
        elif select is not None:
            self.goods.select((select,))
            self.show_goods()

    def with_goods(self, goods, select=None):
        self.change(Stock(self.stock.kind, self.stock.title, tuple(goods)), select)

    def ask(self, title, current=None):
        """An item or spell to sell; None when the user changes their mind."""
        stock = self.stock
        choices = named_choices(self.app, TABLES[stock.kind], 1, 639 if stock.kind == 0 else 255)
        if stock.kind == 0:
            types = {ident: row.fields.get("item_type") for ident, row in self.rows(0).items()}
            choices = {label: ident for label, ident in choices.items() if types.get(ident) not in (None, 0, KEY_ITEM, 26)}
        kept = {label: ident for label, ident in choices.items() if ident not in stock.goods or ident == current}
        label = choose_label(self, title, kept, next((text for text, ident in kept.items() if ident == current), ""))
        if label is None:
            return None
        ident = kept[label]
        if self.price_of(stock.kind, ident) == 0 and not messagebox.askyesno(
                self.TITLE, f"{self.name(stock.kind, ident)} has no price: the shop gives it away. Sell it anyway?", parent=self):
            return None
        return ident

    def add(self):
        if self.stock is not None and (ident := self.ask("Add to the shop")) is not None:
            at = self.goods.selected()
            at = len(self.stock.goods) if at is None else at + 1
            self.with_goods((*self.stock.goods[:at], ident, *self.stock.goods[at:]), at)

    def replace(self):
        index = self.goods.selected()
        if index is None or not self.writable:
            return
        ident = self.ask("Sell instead", self.stock.goods[index])
        if ident is not None:
            self.with_goods((*self.stock.goods[:index], ident, *self.stock.goods[index + 1:]), index)

    def remove(self):
        index = self.goods.selected()
        if index is not None and len(self.stock.goods) > 1:
            self.with_goods((*self.stock.goods[:index], *self.stock.goods[index + 1:]), max(0, index - 1))

    def move(self, step):
        index = self.goods.selected()
        if index is not None and 0 <= index + step < len(self.stock.goods):
            goods = list(self.stock.goods)
            goods[index], goods[index + step] = goods[index + step], goods[index]
            self.with_goods(goods, index + step)

    def change_title(self):
        stock, places = self.stock, self.shops[self.at][1]
        try:
            choices = message_choices(self.project, self.project.maps[places[0].map_key].group)
        except FAILURES as exc:
            self.app.error(exc)
            return
        label = choose_label(self, "Title of the shop", choices, next((t for t, i in choices.items() if i == stock.title), ""))
        if label is not None:
            self.change(Stock(stock.kind, choices[label], stock.goods))

    def change_price(self, price):
        index = self.goods.selected()
        return self.author("price", TABLES[self.stock.kind], self.stock.goods[index], price)

    # ---- elsewhere ------------------------------------------------------------------
    def open_record(self):
        index = self.goods.selected()
        if index is not None:
            self.app.open_target((TABLES[self.stock.kind], self.stock.goods[index]))

    def open_place(self):
        if (place := self.places.selected()) is not None:
            try:
                self.app.open_map_location(*place)
            except FAILURES as exc:
                self.app.error(exc)
