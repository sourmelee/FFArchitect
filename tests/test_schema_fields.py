"""Database fields from the FFSentinel schema carried by FFOracle 0.49+."""
import unittest
import unittest.mock

from ffarchitect.games.ffd import schema_fields
from ffarchitect.games.ffd.database_fields import (BASE_FIELD_COUNTS, FIELDS, TABLES, Field, _with_schema,
                                                   field_title)

SCHEMA = {
    "sections": [{"name": "things", "fields": [
        {"at": 0, "type": "u8", "name": "kind", "values": "kind", "meaning": "kind of thing", "confidence": "HIGH"},
        {"at": 1, "type": "u16be+u8", "name": "mask", "bits": "who", "meaning": "who may use it",
         "confidence": "HIGH", "cite": "IsUse 12"},
        {"at": 4, "type": "s16be", "name": ["ap_1", "ap_2"], "count": 2, "step": 3, "meaning": "AP for the level",
         "confidence": "MEDIUM"},
        {"at": 6, "type": "u8", "name": ["learn_1", "learn_2"], "count": 2, "step": 3, "ref": "items",
         "meaning": "learned at the level", "confidence": "HIGH for 0; LOW otherwise"},
    ]}],
    "bitsets": {"who": {"bits": ["A", "(1)", "unnamed 2"] + [f"b{i}" for i in range(3, 18)]}},
    "values": {"kind": {"0": "none", "2": "sword"}},
}


class ExpandTests(unittest.TestCase):
    def test_arrays_wide_masks_choices_and_bits(self):
        fields = {field.name: field for field in schema_fields.expand(SCHEMA, "things")}
        self.assertEqual(list(fields), ["kind", "mask", "mask_high", "ap_1", "learn_1", "ap_2", "learn_2"])
        self.assertEqual(fields["kind"].choices, ((0, "none"), (2, "sword")))
        self.assertEqual((fields["mask"].offset, fields["mask"].size), (1, 2))
        self.assertEqual((fields["mask_high"].offset, fields["mask_high"].size), (3, 1))
        self.assertEqual(fields["mask"].bit_labels[:4], ("A", None, None, "b3"))
        self.assertEqual(fields["mask_high"].bit_labels, ("b16", "b17"))
        self.assertEqual((fields["ap_2"].offset, fields["ap_2"].signed, fields["ap_2"].meaning),
                         (7, True, "AP for the level 2"))
        self.assertEqual((fields["learn_2"].offset, fields["learn_2"].reference), (9, "items"))
        self.assertEqual(schema_fields.expand(SCHEMA, "absent"), ())

    def test_limits_and_confidence_levels(self):
        fields = {field.name: field for field in schema_fields.expand(SCHEMA, "things")}
        self.assertEqual(schema_fields.limits(fields["ap_1"]), (-32768, 32767))
        self.assertEqual(schema_fields.limits(fields["learn_1"]), (0, 255))        # a byte cannot reach 639
        self.assertEqual(schema_fields.limits(fields["mask"]), (0, 65535))
        self.assertEqual(schema_fields.level("HIGH"), "HIGH")
        self.assertEqual(schema_fields.level("HIGH for the sheet, MEDIUM for the pairing"), "MEDIUM")
        self.assertEqual(schema_fields.level("HIGH for 0; LOW otherwise"), "LOW")
        self.assertEqual(schema_fields.level(""), "HIGH")

    def test_groups(self):
        self.assertEqual(schema_fields.group_of("monsters", "drop_rare_item"), "Drops and stealing")
        self.assertEqual(schema_fields.group_of("monsters", "unread_9"), "Other")
        self.assertEqual(schema_fields.group_of("jobs", "learn_kind_7"), "Job levels")
        self.assertEqual(schema_fields.group_of("characters", "anything"), "Other")
        self.assertEqual(schema_fields.group_titles("jobs")[-1], "Other")


class MergeTests(unittest.TestCase):
    def test_own_fields_keep_their_place_and_new_ones_follow(self):
        own = {"things": (Field("Kind ID", 0), Field("Wrong size", 4, 1))}
        with unittest.mock.patch.object(schema_fields, "load_schema", return_value=SCHEMA):
            merged = _with_schema(own)["things"]
        self.assertEqual(merged[0].label, "Kind ID")
        self.assertEqual((merged[0].name, merged[0].choices[1]), ("kind", (2, "sword")))
        self.assertEqual(field_title(merged[0]), "Kind of thing")
        self.assertEqual(merged[1], Field("Wrong size", 4, 1))            # contradicted: left alone
        names = [field.name for field in merged[2:]]
        self.assertEqual(names, ["mask", "mask_high", "learn_1", "ap_2", "learn_2"])   # ap_1 overlaps the kept field
        self.assertEqual(len({field.offset for field in merged}), len(merged))

    def test_without_schema_nothing_changes(self):
        own = {"things": (Field("Kind ID", 0),)}
        with unittest.mock.patch.object(schema_fields, "load_schema", return_value=None):
            self.assertIs(_with_schema(own), own)


@unittest.skipIf(schema_fields.load_schema() is None, "FFOracle without the FFSentinel schema")
class RetailSchemaTests(unittest.TestCase):
    def test_every_body_byte_has_exactly_one_field(self):
        for table, (_toc, size, _described) in TABLES.items():
            with self.subTest(table=table):
                covered = sorted(field.offset + i for field in FIELDS[table] for i in range(field.size))
                self.assertEqual(covered, list(range(size)))

    def test_fields_written_before_the_schema_keep_their_indexes(self):
        for table, count in BASE_FIELD_COUNTS.items():
            with self.subTest(table=table):
                self.assertGreaterEqual(len(FIELDS[table]), count)
                self.assertTrue(all(field.name for field in FIELDS[table][:count]) or table == "characters")
        self.assertEqual(FIELDS["magic"][0].label, "MP cost")
        self.assertEqual(FIELDS["monsters"][1].label, "Maximum HP")

    def test_every_schema_field_sits_in_a_group(self):
        for table in TABLES:
            other = [field.name for field in FIELDS[table] if schema_fields.group_of(table, field.name) == "Other"]
            with self.subTest(table=table):
                self.assertLessEqual(len(other), 1, other)          # only the monsters' unread byte


if __name__ == "__main__":
    import unittest.mock
    unittest.main()
