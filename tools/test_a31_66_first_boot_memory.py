import struct
import unittest

from a31_66_first_boot_memory import COMPAT, EXPECTED, RAMOOPS, transform, verify
from a31_66_rtc_dedup import cell, parse


def fixture(change=None):
    nodes = {"/": {"compatible": COMPAT, "#address-cells": cell(2), "#size-cells": cell(2)},
             "/reserved-memory": {"#address-cells": cell(2), "#size-cells": cell(2), "ranges": b""},
             RAMOOPS: dict(EXPECTED),
             "/reserved-memory/other": {"no-map": b"", "reg": struct.pack(">QQ", 0x50000000, 4096)},
             "/mmc@11230000": {"samsung,a31-stock-bootdevice-name": b""}}
    if change:
        change(nodes)
    keys = list(dict.fromkeys(k for v in nodes.values() for k in v))
    names = b"".join(k.encode() + b"\0" for k in keys)
    def pad(s):
        return s + bytes(-len(s) % 4)
    def emit(path):
        block = cell(1) + pad(path.split("/")[-1].encode() + b"\0")
        for k, v in nodes[path].items():
            block += cell(3) + cell(len(v)) + cell(names.index(k.encode() + b"\0")) + pad(v)
        for child in nodes:
            if child != "/" and child.rpartition("/")[0] == path.rstrip("/"):
                block += emit(child)
        return block + cell(2)
    block = emit("/") + cell(9)
    off = 56
    return struct.pack(">10I", 0xd00dfeed, off + len(block) + len(names), off,
                       off + len(block), 40, 17, 16, 0, len(names), len(block)) + bytes(16) + block + names


class FirstBootMemoryTests(unittest.TestCase):
    def test_only_nomap_added(self):
        source = fixture()
        result, report = transform(source)
        self.assertEqual(parse(result)[1][RAMOOPS], dict(EXPECTED, **{"no-map": b""}))
        self.assertEqual(report["changed_properties"], 1)
        self.assertFalse(report["ownership_verified"])
        self.assertFalse(report["flashable"])
        self.assertEqual(verify(source, result), report)

    def test_reject_policy_drift(self):
        for key, value in [("reg", struct.pack(">QQ", 0x4d020000, 0xe0000)),
                           ("compatible", b"mediatek,pstore\0"), ("record-size", cell(1)),
                           ("no-map", b""), ("reusable", b"")]:
            with self.subTest(key=key):
                self.assertRaises(ValueError, transform,
                                  fixture(lambda n: n[RAMOOPS].__setitem__(key, value)))

    def test_reject_other_variant(self):
        self.assertRaises(ValueError, transform,
                          fixture(lambda n: n["/"].__setitem__("compatible", b"samsung,a41\0")))

    def test_reject_unrelated_mutation(self):
        before = fixture()
        changed = fixture(lambda n: n["/mmc@11230000"].__setitem__("other", b"bad\0"))
        after, _ = transform(changed)
        self.assertRaises(ValueError, verify, before, after)


if __name__ == "__main__":
    unittest.main()
