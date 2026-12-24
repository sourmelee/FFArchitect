"""Open shop commands: what a shop sells, and which changes keep the command safe."""
import tempfile
import unittest
from pathlib import Path

from authoring_data import shop, source_folder, verified
from ffarchitect.games.ffd import shops as S
from ffarchitect.games.ffd.event_commands import validate_change
from ffarchitect.games.ffd.project import Project


class ShopTests(unittest.TestCase):
    def test_stock_round_trip(self):
        packet = shop((1, 2, 3), title=9)
        self.assertEqual(len(packet), S.SIZE)
        stock = S.read_stock(packet)
        self.assertEqual(stock, S.Stock(0, 9, (1, 2, 3)))
        self.assertEqual(S.write_stock(packet, stock), packet)
        more = S.write_stock(packet, S.Stock(0, 9, tuple(range(1, 65))))
        self.assertEqual((len(more), more[4:9], S.read_stock(more).goods[-1]), (S.SIZE, packet[4:9], 64))
        self.assertEqual(S.write_stock(more, stock), packet)                 # the unused places are cleared
        for bad in (S.Stock(1, 9, (1,)), S.Stock(0, 9, ()), S.Stock(0, 9, (1,) * 65), S.Stock(0, 40000, (1,))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                S.write_stock(packet, bad)
        with self.assertRaises(ValueError):
            S.write_stock(shop((1,), kind=1), S.Stock(1, 1, tuple(range(16))))

    def test_only_stock_and_title_may_change(self):
        packet = shop((1, 2))
        validate_change(packet, shop((3, 4, 5), title=2))                    # more goods than the original
        for name, bad in (("kind", shop((1, 2), kind=1)), ("unread bytes", packet[:5] + b"\x09" + packet[6:]),
                          ("rest", packet[:-1] + b"\x01"), ("number", shop((640,)))):
            with self.subTest(name):
                self.assertFalse(S.is_shop_change(packet, bad))
        self.assertTrue(S.is_shop_change(shop((700, 1)), shop((1, 700))))    # a number the shop already had

    def test_scan_groups_equal_shops(self):
        with tempfile.TemporaryDirectory() as temp, verified():
            project = Project(source_folder(Path(temp), [b"\x57", shop((1, 2)), shop((3,), kind=1)], second=[shop((1, 2))]))
            places, failed = S.scan_shops(project)
            self.assertEqual(failed, [])
            self.assertEqual([(p.map_key, p.block) for p in places], [("0:0:7", 1), ("0:0:7", 2), ("0:0:8", 0)])
            self.assertEqual([len(found) for found in S.by_stock(places).values()], [2, 1])
            project.set_command("0:0:8", 0, 0, shop((1, 2, 3)), replace=True)
            self.assertEqual(len(S.by_stock(S.scan_shops(project)[0])), 3)
            self.assertEqual(project.structural_changes(), [])


if __name__ == "__main__":
    unittest.main()
