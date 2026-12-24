import struct
import unittest
from tools.a31_66_pstore_isolation import transform
from tools.a31_66_rtc_dedup import parse, cell

def fixture(base=0x4d010000):
    names = b"compatible\0reg\0no-map\0"
    def pad(b): return b + bytes(-len(b) % 4)
    def node(name): return cell(1) + pad(name.encode() + b"\0")
    def prop(name, value):
        return cell(3) + cell(len(value)) + cell(names.index(name.encode()+b"\0")) + pad(value)
    body = (node("") + prop("compatible", b"samsung,a31\0") +
            node("reserved-memory") + node("ramoops@4d010000") +
            prop("compatible", b"ramoops\0") +
            prop("reg", struct.pack(">QQ", base, 0xe0000)) +
            prop("no-map", b"") + cell(2)*3 + cell(9))
    return struct.pack(">10I", 0xd00dfeed, 56+len(body)+len(names), 56,
                       56+len(body), 40, 17, 16, 0, len(names), len(body)) + bytes(16) + body + names

class IsolationTests(unittest.TestCase):
    def test_binding_and_name_change(self):
        before = fixture()
        after, report = transform(before)
        expected = parse(before)[1]
        expected["/reserved-memory/ramoops@4d010000"]["compatible"] = b"a31test\0"
        expected["/reserved-memory/a31test@4d010000"] = expected.pop("/reserved-memory/ramoops@4d010000")
        self.assertEqual(parse(after)[1], expected)
        self.assertEqual(before[:56], after[:56])
        self.assertFalse(report["physical_boot_verified"])

    def test_wrong_geometry(self):
        with self.assertRaises(ValueError):
            transform(fixture(0x4d020000))
