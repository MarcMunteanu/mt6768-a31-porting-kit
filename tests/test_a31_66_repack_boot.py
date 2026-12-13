import gzip
import io
import struct
import unittest

from tools.a31_66_repack_boot import build, parse_boot_v2


def gz(data):
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as stream:
        stream.write(data)
    return out.getvalue()


class A31BootRepackTest(unittest.TestCase):
    def fixture(self):
        page = 2048
        kernel = gz(b"old kernel")
        ramdisk = gz(b"070701 synthetic ramdisk")
        header = bytearray(page)
        header[:8] = b"ANDROID!"
        struct.pack_into("<I", header, 8, len(kernel))
        struct.pack_into("<I", header, 16, len(ramdisk))
        struct.pack_into("<I", header, 36, page)
        struct.pack_into("<I", header, 40, 2)
        header[48:59] = b"SRPSL24A005"
        struct.pack_into("<I", header, 1644, 1660)
        stock = header + kernel + b"\0" * (page - len(kernel))
        stock += ramdisk + b"\0" * (page - len(ramdisk))
        return bytes(stock).ljust(33554432, b"\0"), ramdisk

    def test_repack_is_deterministic_and_preserves_ramdisk(self):
        stock, ramdisk = self.fixture()
        image = bytearray(4096)
        image[56:60] = b"ARMd"
        dtb = b"\xd0\x0d\xfe\xed" + bytes(124)
        first, report = build(stock, bytes(image), dtb)
        second, _ = build(stock, bytes(image), dtb)
        self.assertEqual(first, second)
        self.assertEqual(33554432, len(first))
        self.assertFalse(report["signed"])
        info = parse_boot_v2(first)
        self.assertEqual(ramdisk, first[info["ramdisk_offset"]:info["ramdisk_offset"] + info["ramdisk_size"]])

    def test_rejects_wrong_board(self):
        stock, _ = self.fixture()
        stock = bytearray(stock)
        stock[48:59] = b"NOT_A31____"
        image = bytearray(4096)
        image[56:60] = b"ARMd"
        with self.assertRaisesRegex(ValueError, "unexpected A31 board"):
            build(bytes(stock), bytes(image), b"\xd0\x0d\xfe\xed" + bytes(124))


if __name__ == "__main__":
    unittest.main()
