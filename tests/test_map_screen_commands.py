"""Tier D map and screen commands: 0x02, 0x2f, 0x27, 0x43, 0x64."""
import unittest

from ffarchitect.event_commands import command_fields, update_fields, validate_change
from ffarchitect.validation import rectangle_findings


def names(hexstr):
    return [f.name for f in command_fields(bytes.fromhex(hexstr))]


class MapScreenCommandTests(unittest.TestCase):
    def test_map_name_mode_and_id(self):
        packet = bytes.fromhex("02 00 00 00")
        changed = update_fields(packet, {"Map name": 1, "Map name ID (used when set)": 18})
        self.assertEqual(changed, bytes.fromhex("02 01 00 12"))
        validate_change(packet, changed)
        self.assertEqual(names("02 05 00 12"), [])                 # other non-zero bytes stay read-only

    def test_fill_rectangle_fields_and_variables(self):
        self.assertEqual(names("2f 01 01 00 00 00 01 00 05 00 0a 00 03"),
                         ["Width", "Height", "Layer", "X coordinate", "Y coordinate", "Tile or attribute value"])
        self.assertEqual(names("2f 01 01 00 0e 00 01 00 05 00 0a 00 03"),
                         ["Width", "Height", "Layer", "X coordinate variable", "Y coordinate variable",
                          "Tile or attribute value variable"])
        packet = bytes.fromhex("2f 01 01 01 00 00 01 00 05 00 0a 00 03")
        changed = update_fields(packet, {"Width": 3, "Layer": 4})
        self.assertEqual(changed, bytes.fromhex("2f 03 01 01 00 00 04 00 05 00 0a 00 03"))   # byte 3 kept
        with self.assertRaises(ValueError):
            update_fields(packet, {"Layer": 6})

    def test_rectangle_outside_the_map_warns(self):
        before = bytes.fromhex("2f 01 01 00 00 00 01 00 05 00 0a 00 03")
        wide = update_fields(before, {"Width": 20})
        self.assertEqual([f.code for f in rectangle_findings(before, wide, 24, 24)], ["event.fill_rect.outside_map"])
        self.assertEqual(rectangle_findings(before, wide, 32, 32), ())
        self.assertEqual(rectangle_findings(before, before, 4, 4), ())             # unchanged original kept
        indirect = bytes.fromhex("2f 01 01 00 02 00 01 00 05 00 0a 00 03")
        self.assertEqual(rectangle_findings(indirect, update_fields(indirect, {"Width": 40}), 24, 24), ())

    def test_palette_and_tilt(self):
        self.assertEqual(len(names("27 06 80 80 80 00 06 01 01 01 01 00")), 10)
        with self.assertRaises(ValueError):
            update_fields(bytes.fromhex("27 06 80 80 80 00 06 01 01 01 01 00"), {"Mode (palette table index)": 7})
        self.assertEqual(names("43 28 00 1e 01"), ["Angle", "Frames", "Wait for the tilt"])

    def test_map_options_edit_selected_flags_only(self):
        self.assertEqual(names("64 00 20 01 00"), ["Map option 0x100 (camera clamp)"])
        packet = bytes.fromhex("64 02 51 22 04")
        self.assertEqual(names(packet.hex()), ["Map option 0x4", "Map option 0x800", "Map option 0x200",
                                               "Map option 0x2000"])
        changed = update_fields(packet, {"Map option 0x4": 0, "Map option 0x800": 1})
        self.assertEqual(changed, bytes.fromhex("64 02 51 2a 00"))


if __name__ == "__main__":
    unittest.main()


class StateCommandTests(unittest.TestCase):
    def test_small_dialog_menu_and_state_commands(self):
        self.assertEqual(names("26 03"), ["Effect observe ID"])
        self.assertEqual(names("a1 01"), ["Button ID"])
        self.assertEqual(names("78 01"), ["Wait mode"])
        self.assertEqual(names("3a 04 00"), ["Map value"])             # retail length 3
        self.assertEqual(names("30 01 00"), ["Message skipping"])
        self.assertEqual(names("16 01"), [])                           # byte 1 never read
        self.assertEqual(names("6e ff 58 81 79"), ["Red", "Green", "Blue"])
        self.assertEqual(names("74 02 00 3c"), ["Encounter effect"])
        self.assertEqual(len(names("a0 01 01 01 e8 01 b4 00 06 00 60 00 28 01 00")), 9)
        self.assertEqual(len(names("6c 06 00 41 06 16 00")), 4)
        self.assertEqual(names("76 00 09 00"), ["Help dialog flag", "Help dialog parameter A",
                                                 "Help dialog parameter B"])

    def test_dungeon_values_follow_the_indirect_mask(self):
        self.assertEqual(names("5e 00 00 01 00 00 00 0c 00 0d"),
                         ["Dungeon value A", "Dungeon value D", "Dungeon value B", "Dungeon value C"])
        self.assertEqual(names("5e 05 00 01 00 00 00 0c 00 0d"),
                         ["Dungeon value A variable", "Dungeon value D", "Dungeon value B variable",
                          "Dungeon value C"])

    def test_app_flags_are_limited_to_eleven_bits(self):
        packet = bytes.fromhex("70 04 00 04 00")
        self.assertEqual(update_fields(packet, {"App flag values": 0}), bytes.fromhex("70 00 00 04 00"))
        with self.assertRaises(ValueError):
            update_fields(packet, {"App flags to change": 0x800})


class MoreStateCommandTests(unittest.TestCase):
    def test_transfer_with_every_operand_indirect_is_editable(self):
        self.assertEqual(names("41 1f 00 00 00 01 00 02 00 03 00 04"),
                         ["Map ID variable", "Layer variable", "X coordinate variable", "Y coordinate variable",
                          "Facing variable"])

    def test_palette_pause_tile_speed_zoom_and_names(self):
        self.assertEqual(names("28 01 07"), ["Target", "Selection mask or actor event ID"])
        packet = bytes.fromhex("2e 00 fe 80 01 00")
        self.assertEqual(update_fields(packet, {"X step": -1}), bytes.fromhex("2e 00 ff 80 01 00"))
        self.assertEqual(names("72 40 00 00 00"), ["Zoom", "Frames", "Wait for the zoom"])
        self.assertEqual(names("61 0c 02"), ["Connection value A", "Connection value B"])
        with self.assertRaises(ValueError):
            update_fields(bytes.fromhex("79 09 00 2d"), {"Character ID": 24})   # unchecked by the original
