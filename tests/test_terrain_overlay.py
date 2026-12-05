import unittest
from test_project import fixture
from ffarchitect.terrain_overlay import Cell, directional_pass, passage, overlay_image

class TerrainOverlayTests(unittest.TestCase):
    def test_passage_both_directions_and_flags(self):
        a,b=Cell(8,0,(0,15)),Cell(4,0,(0,15))
        self.assertTrue(directional_pass(a,b,3))
        self.assertFalse(directional_pass(a,Cell(0,0,(0,0)),3))
        self.assertTrue(directional_pass(a,Cell(0,3,(0,0)),3))
        self.assertFalse(directional_pass(a,Cell(15,1,(0,0)),3))
        self.assertIsNone(directional_pass(a,Cell(15,None,(0,0)),3))

    def test_wrap_and_single_cell(self):
        c=Cell(15,0,(1,15))
        self.assertFalse(passage([c,c],2,1,0,0,2))
        self.assertTrue(passage([c,c],2,1,0,0,2,True,False))
        self.assertTrue(passage([Cell(0,2,(0,0))],1,1,0,0,0,False,True))

    def test_images_are_separate_and_unknown_visible(self):
        cells=[Cell(15,0,(1,15)),None]
        image=overlay_image(cells,2,1,16,"Passage")
        self.assertEqual(image.size,(32,16))
        self.assertEqual(image.getpixel((15,8)),(155,155,165,240))
        self.assertEqual(image.getpixel((8,0)),(255,85,85,240))
        self.assertNotEqual(overlay_image(cells,2,1,16,"Terrain").getpixel((0,0)),
                            overlay_image(cells,2,1,16,"Terrain").getpixel((16,0)))
