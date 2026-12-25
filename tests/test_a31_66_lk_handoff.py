import struct
import unittest
from test_a31_66_stock_dtbo import fdt
from tools import a31_66_lk_handoff as tool
from tools.a31_66_rtc_dedup import cell, parse


def reg(start, size):
    return struct.pack(">QQ", start, size)


def tree(**extra):
    cells = {"#address-cells": cell(2), "#size-cells": cell(2)}
    nodes = {"/": dict(cells), "/cpus": {}, tool.PARENT: {**cells, "ranges": b""},
             tool.PARENT + "/first": {"size": reg(0, 1)},
             tool.OLD: {"compatible": b"ramoops\0", "reg": reg(*tool.REGION), "no-map": b""},
             tool.PARENT + "/last": {"reg": reg(0x47c80000, 0x1000)}, "/soc": {"x": b"abc"}}
    nodes.update(extra)
    return nodes


class LkHandoffTests(unittest.TestCase):
    def test_original_layout_reproduces_the_halt(self):
        self.assertEqual(tool.conflicts(tree()), [(tool.OLD, "mblock-15-pstore")])
        with self.assertRaisesRegex(ValueError, "LK would halt"):
            tool.verify(tree())

    def test_move_changes_only_the_path(self):
        before = tree()
        after = parse(tool.transform(fdt(before)))[1]
        self.assertEqual(after.pop(tool.NEW), before.pop(tool.OLD))
        self.assertEqual(after, before)

    def test_every_lk_block_is_checked(self):
        for name, start, end in tool.lk_blocks():
            for base in (start - 0x1000, end - 0x1000):
                nodes = {tool.PARENT + "/x": {"reg": reg(base, 0x2000)}}
                with self.subTest(name, base=base):
                    self.assertIn((tool.PARENT + "/x", name), tool.conflicts(nodes))

    def test_touching_ranges_and_grandchildren_are_accepted(self):
        blocks = [("b", 0x2000, 0x3000)]
        for start in (0x1000, 0x3000):
            self.assertEqual(tool.conflicts({tool.PARENT + "/x": {"reg": reg(start, 0x1000)}}, blocks), [])
        self.assertEqual(tool.conflicts({tool.PARENT + "/x/y": {"reg": reg(0x2000, 1)}}, blocks), [])

    def test_another_conflict_is_not_hidden(self):
        nodes = tree(**{tool.PARENT + "/bad": {"reg": reg(0x4c400000, 0x1000)}})
        with self.assertRaisesRegex(ValueError, "bad overlaps mblock-18"):
            tool.transform(fdt(nodes))

    def test_disabled_or_unmapped_logger_is_rejected(self):
        for change in ({'status': b'disabled\0'}, {'no-map': b'bad'}):
            nodes = tree()
            nodes[tool.OLD].update(change)
            with self.assertRaisesRegex(ValueError, 'unexpected ramoops node'):
                tool.transform(fdt(nodes))
        nodes = tree()
        del nodes[tool.OLD]['no-map']
        with self.assertRaisesRegex(ValueError, 'unexpected ramoops node'):
            tool.transform(fdt(nodes))

    def test_unexpected_inputs_are_rejected(self):
        for change, message in (
                ({tool.OLD: {"compatible": b"ramoops\0", "reg": reg(0x4d010000, 1)}}, "unexpected ramoops node"),
                ({tool.OLD + "/child": {}}, "unexpected ramoops child"),
                ({"/": {"#address-cells": cell(1), "#size-cells": cell(1)}}, "unexpected cells"),
                ({"/__symbols__": {"log": tool.OLD.encode() + b"\0"}}, "path is referenced")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                tool.transform(fdt(tree(**change)))
        moved = tool.transform(fdt(tree()))
        self.assertEqual(tool.transform(moved), moved)

    def test_relocated_memory_contract_is_rechecked(self):
        nodes = parse(tool.transform(fdt(tree())))[1]
        for change in ({"reg": reg(0x4d010000, 1)}, {"status": b"disabled\0"}, {"no-map": b"bad"}):
            bad = {**nodes, tool.NEW: {**nodes[tool.NEW], **change}}
            with self.assertRaisesRegex(ValueError, "unexpected ramoops node"):
                tool.transform(fdt(bad))


if __name__ == "__main__":
    unittest.main()
