"""Fixed-size edits to existing FFKeymaker maps. Each undo keeps one map snapshot."""
import struct

from .cartridge import CHEST, PERSON, Map

WALLS = {0: "Open", 1: "Blocked", 2: "Always enter"}
for mask in range(15):
    sides = " ".join(name for bit, name in enumerate(("Up", "Down", "Left", "Right")) if mask & (1 << bit))
    WALLS[16+mask] = "Open sides · " + (sides or "None")


def _number(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be between {low} and {high}.")


class FieldDraft:
    def __init__(self, cart):
        self.cart = cart
        self.maps = {}
        self.history = []
        self.messages = {}
        for land in cart.maps.values():
            for i in range(len(land.chests)):
                box = land.chest(i)
                if box.says and box.pages:
                    self.messages[box.number, box.count, box.gil] = (box.says, box.pages)

    def land(self, number):
        return self.maps.get(number, self.cart.maps[number])

    def _record(self, land, data):
        if data == land.blob:
            return False
        updated = Map(land.number, land.offset, bytes(data))
        self.history.append(land)
        if len(self.history) > 40:
            self.history.pop(0)
        self._set(updated)
        return True

    def _set(self, land):
        if land.blob == self.cart.maps[land.number].blob:
            self.maps.pop(land.number, None)
        else:
            self.maps[land.number] = land

    def undo(self):
        if self.history:
            land = self.history.pop()
            self._set(land)
            return land.number

    def write(self, result, start):
        for land in self.maps.values():
            result[land.offset:land.offset+len(land.blob)] = land.blob
        if start is None and self.cart.start in self.maps:
            land = self.land(self.cart.start)
            if self._occupied(land, *land.start[:2]) or land.walls[land.cell(*land.start[:2])] == 1:
                raise ValueError("The starting square is blocked. Choose a free start before saving.")

    @staticmethod
    def _occupied(land, x, y):
        return any(px == x and py == y and flags & 1 for px, py, flags in land.people + land.chests)

    def paint(self, number, x, y, layer, square, wall, width=1, height=1):
        land = self.land(number)
        land.cell(x, y)
        _number(width, 1, land.width-x, "Width")
        _number(height, 1, land.height-y, "Height")
        data = bytearray(land.blob)
        if square is not None:
            _number(layer, 0, land.layers-1, "Layer")
            _number(square, 0, land.squares-1, "Square")
            entries = struct.unpack_from("<4H", land.blob, land.blocks+8*square)
            if any((entry & 1023) >= land.tiles for entry in entries):
                raise ValueError("The selected square contains a missing tile.")
            tiles = struct.pack("<H", square)*width
            for row in range(y, y+height):
                at = land.cells + 2*(layer*land.width*land.height+land.cell(x, row))
                data[at:at+len(tiles)] = tiles
        if wall is not None:
            if type(wall) is not int or wall not in WALLS:
                raise ValueError("Choose a supported collision setting.")
            if wall == 1 and any(x <= px < x+width and y <= py < y+height and flags & 1
                                 for px, py, flags in land.people + land.chests):
                raise ValueError("Move the solid person or chest first.")
            for row in range(y, y+height):
                at = land.wall_offset + land.cell(x, row)
                data[at:at+width] = bytes([wall])*width
        return self._record(land, data)

    def _position(self, land, x, y, group, index):
        _number(x, 0, min(32767, land.width-1), "X")
        _number(y, 0, min(32767, land.height-1), "Y")
        if (x, y) == group[index][:2]:
            return
        if land.walls[land.cell(x, y)] not in (0, 2):
            raise ValueError("Choose an open square.")
        if any(a <= x < a+w and b <= y < b+h for a, b, w, h in land.exits):
            raise ValueError("Choose a square away from exits.")
        if any((x, y) == (a, b) for a, b, _ in land.people + land.chests):
            raise ValueError("A person or chest already occupies this square.")

    def person(self, number, index, *, x, y, facing, bits, pause, pace, over, speaker=None, figure=None):
        land = self.land(number)
        person = land.person(index)
        self._position(land, x, y, land.people, index)
        _number(facing, 0, 3, "Facing")
        _number(bits, 0, 15, "Behaviour")
        _number(pause, 1, 65535, "Pause")
        _number(pace, 1, 255, "Pace")
        _number(over, 0, 8, "Reach")
        if figure is None:
            figure = person.figure
        elif type(figure) is not int or figure not in {land.person(i).figure for i in range(len(land.people))}:
            raise ValueError("Select a figure already used on this map.")
        if bits & 4:
            if person.width and not (person.left <= x < person.left+person.width
                                     and person.top <= y < person.top+person.height):
                raise ValueError("Choose a square within the person's walking area or turn walking off.")
            if person.keeps:
                at = land.chest_offset + len(land.chests)*CHEST.size + 2*(person.keeps-1)
                if at+2 > len(land.blob):
                    raise ValueError("Invalid walking area.")
                count, = struct.unpack_from("<H", land.blob, at)
                if at+2+2*count > len(land.blob):
                    raise ValueError("Invalid walking area.")
                allowed = struct.unpack_from(f"<{count}H", land.blob, at+2)
                if land.cell(x, y) not in allowed:
                    raise ValueError("Choose a square from this person's walking route or turn walking off.")
        speech = person if speaker is None else land.person(speaker)
        updated = person._replace(x=x, y=y, figure=figure, facing=facing, bits=bits, pause=pause, pace=pace, over=over,
                                  says=speech.says, pages=speech.pages)
        data = bytearray(land.blob)
        PERSON.pack_into(data, land.person_offset+index*PERSON.size, *updated)
        return self._record(land, data)

    def chest(self, number, index, *, x, y, solid, item, count, gil):
        land = self.land(number)
        chest = land.chest(index)
        self._position(land, x, y, land.chests, index)
        _number(item, 0, 65535, "Item number")
        _number(gil, 0, 0xffffffff, "Gil")
        if type(solid) is not bool:
            raise ValueError("Choose whether the chest blocks movement.")
        if item == 65535:
            _number(count, 0, 0, "Item count")
        else:
            _number(count, 1, self.cart.limits.get(item, 0), "Item count")
            if gil:
                raise ValueError("Choose an item or gil.")
        reward = (item, count, gil)
        says, pages = chest.says, chest.pages
        if reward != (chest.number, chest.count, chest.gil):
            says, pages = self.messages.get(reward, (0, 0))
        updated = chest._replace(x=x, y=y, bits=(chest.bits & ~1) | solid, number=item, count=count,
                                 gil=gil, says=says, pages=pages)
        data = bytearray(land.blob)
        CHEST.pack_into(data, land.chest_offset+index*CHEST.size, *updated)
        return self._record(land, data)
