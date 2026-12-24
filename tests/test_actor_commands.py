"""Tier D actor commands: 0x20 set position, 0x5a change graphic, 0x7a change properties."""
import unittest

from ffarchitect.games.ffd.event_commands import command_fields, update_fields, validate_change
from ffarchitect.games.ffd.validation import actor_findings


def names(hexstr):
    return [f.name for f in command_fields(bytes.fromhex(hexstr))]


class QuestionTests(unittest.TestCase):
    def test_the_answer_chosen_at_first(self):
        packet = bytes.fromhex("3b 00 05 03 00 02")
        self.assertEqual([f.name for f in command_fields(packet)], ["Message ID (signed)", "Chosen at first"])
        changed = update_fields(packet, {"Chosen at first": 0})
        self.assertEqual(changed, bytes.fromhex("3b 00 05 01 00 02"))     # the other bits of the byte stay
        validate_change(packet, changed)
        with self.assertRaises(ValueError):
            update_fields(packet, {"Chosen at first": 2})


class ActorCommandTests(unittest.TestCase):
    def test_position_offers_only_set_values_and_names_indirect_ones(self):
        self.assertEqual(names("20 0f 00 05 01 0a 0b 02 00"),
                         ["Actor event ID", "Layer", "X coordinate", "Y coordinate", "Facing"])
        self.assertEqual(names("20 06 0c 05 00 01 0d 00 00"),
                         ["Actor event ID", "X coordinate variable", "Y coordinate variable"])
        self.assertEqual(names("20 10 01 03 00 00 00 00 02"), ["Actor event ID variable"])  # height protected
        packet = bytes.fromhex("20 0f 00 05 01 0a 0b 02 00")
        changed = update_fields(packet, {"X coordinate": 20, "Facing": 3})
        self.assertEqual(changed, bytes.fromhex("20 0f 00 05 01 14 0b 03 00"))
        validate_change(packet, changed)
        with self.assertRaises(ValueError):
            update_fields(packet, {"Facing": 4})

    def test_graphic_fields_follow_the_source_mode(self):
        self.assertEqual(names("5a 00 0f 00 03 01 13 02 05"),
                         ["Actor event ID", "Image word 0", "Image ID", "Image variant", "Animation type"])
        self.assertEqual(names("5a 00 08 10 03 01 13 00 04"), ["Actor event ID", "Animation type variable"])
        self.assertEqual(names("5a 01 0f 00 04 05 00 00 00"), ["Actor event ID", "Source character ID"])
        self.assertEqual(names("5a 02 0f 02 04 05 00 00 00"), ["Actor event ID", "Source party slot variable"])
        self.assertEqual(names("5a 03 0f 00 04 07 00 00 00"), ["Actor event ID", "Source actor event ID"])
        self.assertEqual(names("5a 04 0f 00 04 07 00 00 00"), [])     # other modes: zeros, read-only
        with self.assertRaises(ValueError):
            update_fields(bytes.fromhex("5a 01 0f 00 04 05 00 00 00"), {"Source character ID": 24})

    def test_properties_edit_selected_flags_and_present_bytes(self):
        packet = bytes.fromhex("7a 00 02 2a 19 00 09 03 07")
        self.assertEqual(names(packet.hex()), ["Actor event ID", "Flag 0x100", "Pattern", "Look direction"])
        changed = update_fields(packet, {"Flag 0x100": 0, "Pattern": 9})
        # Flag 0x100 is descriptor bit 8 (select) / bit 27 (value, byte 3 bit 3).
        self.assertEqual(changed, bytes.fromhex("7a 00 02 22 19 00 09 09 07"))
        validate_change(packet, changed)
        self.assertEqual(names("7a 00 02 22 18 01 80 05"), ["Actor event ID", "Flag 0x001", "Alpha"])
        self.assertEqual(names("7a 01 05 22 18 00 00"), ["Actor event ID variable"])
        self.assertEqual(names("7a 00 02 22 18 00 01"), [])               # declared byte missing
        self.assertIn("Flag 0x400 (visible)", names("7a 00 02 20 04 00 00"))   # select bit 18

    def test_unchecked_actor_warning(self):
        before = bytes.fromhex("20 0f 00 05 01 0a 0b 02 00")
        after = update_fields(before, {"Actor event ID": 9})
        self.assertEqual([f.code for f in actor_findings(before, after, {5, 6})], ["event.actor.unchecked"])
        # The player is event 125 (field_constant.dat byte 0x0b); 0 is an ordinary event ID.
        self.assertEqual(actor_findings(before, update_fields(before, {"Actor event ID": 125}), {5}), ())
        self.assertEqual(len(actor_findings(before, update_fields(before, {"Actor event ID": 0}), {5})), 1)
        self.assertEqual(actor_findings(before, after, frozenset()), ())          # common events: no check
        self.assertEqual(actor_findings(before, update_fields(before, {"X coordinate": 3}), {5}), ())


if __name__ == "__main__":
    unittest.main()
