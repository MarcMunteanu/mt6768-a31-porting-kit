import struct
import unittest
from tools.a31_66_legacy_entry import transform

class LegacyEntryTests(unittest.TestCase):
    def image(self):
        image = bytearray(256)
        struct.pack_into("<II", image, 0, 0xfa405a4d, 0x1400001f)
        image[56:60] = b"ARMd"
        struct.pack_into("<I", image, 60, 192)
        return bytes(image)

    def test_preserves_target_and_remaining_bytes(self):
        image = self.image()
        output, report = transform(image)
        self.assertEqual(struct.unpack_from("<I", output)[0], 0x14000020)
        self.assertEqual(output[4:], image[4:])
        self.assertEqual(report["target_offset"], 128)
        self.assertFalse(report["physical_boot_verified"])

    def test_rejects_non_efi(self):
        with self.assertRaises(ValueError):
            transform(bytes(4) + self.image()[4:])

    def test_rejects_outside_target(self):
        image = bytearray(self.image())
        struct.pack_into("<I", image, 4, 0x14000100)
        with self.assertRaises(ValueError):
            transform(image)

    def test_rejects_missing_pe_offset(self):
        image = bytearray(self.image())
        struct.pack_into("<I", image, 60, 0)
        with self.assertRaises(ValueError):
            transform(image)
