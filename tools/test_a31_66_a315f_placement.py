import unittest
from a31_66_a315f_placement import configure, verify, dynamic_layout
import struct


class Placement(unittest.TestCase):
    def test_dynamic_geometry(self):
        props = {"size": struct.pack(">Q", 4096), "alignment": struct.pack(">Q", 4096),
                 "alloc-ranges": struct.pack(">QQ", 0xc0000000, 0x400000000)}
        def evaluate():
            return dynamic_layout({"ion": props}, [(0x40000000, 0x4000)],
                                  [("ramoops", 0x40001000, 4096)], ["ion"],
                                  [("Image", 0x40000000, 4096)])
        self.assertEqual(evaluate()["no_fit"], ["ion"])
        props["alloc-ranges"] += struct.pack(">QQ", 0x40000001, 0x3fff)
        self.assertEqual(evaluate()["requests"]["ion"]["free_intervals"],
                         [(0x40002000, 0x40004000)])
        for key in props:
            original = props[key]
            props[key] = original[:-1]
            self.assertRaises(ValueError, evaluate)
            props[key] = original

    def test_load_conflicts(self):
        for addr in (0x1000, 0x2000, 0x4000):
            self.assertRaises(ValueError, dynamic_layout, {}, [(0x1000, 0x3000)],
                              [("fixed", 0x1000, 4096)], [],
                              [("Image", 0x2000, 4096), ("dt", addr, 4096)])

    def test_exact_source(self):
        line = "  .quad 0 // Image load offset from start of RAM, little-endian\n"
        self.assertEqual(configure(line), line.replace("0 ", "0x80000 "))
        for bad in ("", line * 2, configure(line)):
            self.assertRaises(ValueError, configure, bad)

    def test_reject_zero_offset(self):
        image = bytearray(64)
        image[16] = 64
        image[56:60] = b"ARMd"
        self.assertRaisesRegex(ValueError, "load offset", verify, image, b"", "")


if __name__ == "__main__":
    unittest.main()
