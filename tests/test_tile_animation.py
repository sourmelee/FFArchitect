import unittest
from types import SimpleNamespace
from PIL import Image
from test_project import fixture
from ffarchitect.tile_animation import decode_animations, frame_words


def metadata():
    # One section with six records; tile 1 loops and tile 3 ping-pongs.
    records=[]
    for i in range(6):
        a=(1<<8)|(3<<11)|(1<<15)|((1<<9) if i==3 else 0) if i in (1,3) else 0
        records.append(a.to_bytes(4,"big")+b"\0"*3)
    section=b"\0\x06"+b"".join(records)+b"\0\x20"
    capk=(1).to_bytes(4,"little")+(12).to_bytes(4,"little")+(12+len(section)).to_bytes(4,"little")+section
    constants=bytearray(160)
    constants[0x92]=2
    return {"capk.dat":capk,"field_constant.dat":bytes(constants)}


class AnimatedChipTests(unittest.TestCase):
    def test_native_clock_and_slot_identity(self):
        data=metadata()
        info={"mc_id_slot0":0,"mc_id_slot1":0}
        sheet=(Image.new("RGBA",(256,256)),16)
        anim,issues=decode_animations(SimpleNamespace(get=data.get),info,{0:sheet,1:sheet})
        self.assertEqual(issues,[])
        self.assertEqual(set(anim),{1,3,257,259})
        self.assertEqual([frame_words(anim,t)[1] for t in (0,2,4,6,8)],[1,2,3,1,2])
        self.assertEqual([frame_words(anim,t)[259] for t in (0,2,4,6,8)],[259,260,261,260,259])

    def test_missing_and_truncated_metadata_falls_back(self):
        info={"mc_id_slot0":0,"mc_id_slot1":-1}
        for data in ({}, {"capk.dat":b"x","field_constant.dat":b"x"}):
            anim,issues=decode_animations(SimpleNamespace(get=data.get),info,{})
            self.assertEqual(anim,{})
            self.assertTrue(issues)
        data=metadata()
        data["capk.dat"]=data["capk.dat"][:-1]
        anim,issues=decode_animations(SimpleNamespace(get=data.get),info,{0:(Image.new("RGBA",(256,256)),16)})
        self.assertEqual(anim,{})
        self.assertTrue(issues)
