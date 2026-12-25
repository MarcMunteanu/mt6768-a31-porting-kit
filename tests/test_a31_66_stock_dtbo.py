import struct
import unittest
from tools.a31_66_rtc_dedup import cell
from tools.a31_66_stock_dtbo import (CONTAINER, PROTECTED, RAMOOPS, check_base, check_merged,
                                     check_overlay, contract)


def fdt(nodes):
    """Encode {path: {property: bytes}} as a version 17 FDT."""
    names, tree = b"", {}
    for path, props in nodes.items():
        at = tree
        for part in [p for p in path.split("/") if p]:
            at = at.setdefault(part, {})
        at[None] = props

    def pad(b):
        return b + bytes(-len(b) % 4)

    def emit(name, node):
        nonlocal names
        out = cell(1) + pad(name.encode() + b"\0")
        for key, value in node.get(None, {}).items():
            offset, names = len(names), names + key.encode() + b"\0"
            out += cell(3) + cell(len(value)) + cell(offset) + pad(value)
        for child, value in node.items():
            if child is not None:
                out += emit(child, value)
        return out + cell(2)

    body = emit("", tree) + cell(9)
    return struct.pack(">10I", 0xd00dfeed, 56 + len(body) + len(names), 56, 56 + len(body),
                       40, 17, 16, 0, len(names), len(body)) + bytes(16) + body + names


def base():
    labels, inert = contract()
    nodes = {path: {"marker": path.encode()} for path in PROTECTED + RAMOOPS[:1]}
    nodes[CONTAINER] = {}
    symbols = {}
    for label in sorted(labels):
        path = CONTAINER + "/" + inert[label] if label in inert else "/real-" + label
        nodes[path] = {}
        symbols[label] = path.encode() + b"\0"
    nodes["/__symbols__"] = symbols
    return nodes


class StockDtboTests(unittest.TestCase):
    def test_complete_base(self):
        check_base(fdt(base()))

    def test_each_missing_label_is_rejected(self):
        for label in contract()[0]:
            nodes = base()
            del nodes["/__symbols__"][label]
            with self.subTest(label), self.assertRaisesRegex(ValueError, "missing from base: " + label):
                check_base(fdt(nodes))

    def test_dangling_label_is_rejected(self):
        nodes = base()
        nodes["/__symbols__"]["pio"] = b"/absent\0"
        with self.assertRaisesRegex(ValueError, "dangling: pio"):
            check_base(fdt(nodes))

    def test_bindable_or_moved_anchor_is_rejected(self):
        nodes = base()
        nodes[CONTAINER + "/msdc1"]["compatible"] = b"mediatek,msdc\0"
        with self.assertRaisesRegex(ValueError, "bindable"):
            check_base(fdt(nodes))
        nodes = base()
        nodes["/__symbols__"]["msdc1"] = b"/mmc@11240000\0"
        with self.assertRaisesRegex(ValueError, "unexpected anchor path"):
            check_base(fdt(nodes))

    def test_real_label_cannot_use_an_anchor(self):
        nodes = base()
        nodes["/__symbols__"]["pio"] = CONTAINER.encode() + b"/msdc1\0"
        with self.assertRaisesRegex(ValueError, "real label uses an anchor"):
            check_base(fdt(nodes))

    def test_overlay_label_drift(self):
        fixups = {label: b"/fragment@0:target:0\0" for label in contract()[0]}
        check_overlay(fdt({"/__fixups__": fixups}))
        with self.assertRaisesRegex(ValueError, "label drift: new_label"):
            check_overlay(fdt({"/__fixups__": {**fixups, "new_label": b"x\0"}}))

    def test_merge_must_preserve_boot_nodes(self):
        before, after = base(), base()
        after[CONTAINER + "/msdc1"]["cd_level"] = b"\0"
        check_merged(fdt(before), fdt(after))
        after["/mmc@11230000"]["status"] = b"disabled\0"
        with self.assertRaisesRegex(ValueError, "changed /mmc@11230000"):
            check_merged(fdt(before), fdt(after))

    def test_merge_needs_one_unchanged_ramoops_owner(self):
        for path in RAMOOPS:
            nodes = base()
            del nodes[RAMOOPS[0]]
            nodes[path] = {"reg": b"1234"}
            check_merged(fdt(nodes), fdt(nodes))
            changed = {**nodes, path: {"reg": b"5678"}}
            with self.subTest(path), self.assertRaisesRegex(ValueError, "changed " + path):
                check_merged(fdt(nodes), fdt(changed))
        both = {**base(), RAMOOPS[1]: {}}
        with self.assertRaisesRegex(ValueError, "ramoops owner"):
            check_merged(fdt(base()), fdt(both))

    def test_duplicate_i2c_devices_are_rejected(self):
        bus = "/i2c@1100f000"
        chip = {"compatible": b"samsung,s2mu106mfd\0", "reg": cell(0x3d)}
        merged = {**base(), bus: {}, bus + "/s2mu106@3D": chip}
        check_merged(fdt(base()), fdt(merged))
        off = {**merged, bus + "/s2mu106@3d": {**chip, "status": b"disabled\0"}}
        check_merged(fdt(base()), fdt(off))
        other = {**merged, "/i2c@11008000": {}, "/i2c@11008000/s2mu106@3d": chip}
        check_merged(fdt(base()), fdt(other))
        with self.assertRaisesRegex(ValueError, "duplicate I2C device"):
            check_merged(fdt(base()), fdt({**merged, bus + "/s2mu106@3d": chip}))
        check_merged(fdt(base()), fdt({**merged, bus + "/s2mu106@3d": chip}), True)
        with self.assertRaisesRegex(ValueError, "is gone"):
            check_merged(fdt(base()), fdt(merged), True)


if __name__ == "__main__":
    unittest.main()
