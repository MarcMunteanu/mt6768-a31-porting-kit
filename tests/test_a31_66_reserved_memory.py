import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "reserved_memory", ROOT / "tools/a31_66_reserved_memory.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class A31ReservedMemoryTests(unittest.TestCase):
    def test_decode_two_cell_addresses(self):
        self.assertEqual(MODULE.decode_reg([0, 0x46c00000, 0, 0x200000], 2, 2),
                         [(0x46c00000, 0x46e00000)])

    def test_multiple_ranges(self):
        self.assertEqual(MODULE.decode_reg([1, 2, 4, 2], 1, 1), [(1, 3), (4, 6)])

    def test_invalid_ranges(self):
        for values in ([0, 1, 0], [0, 1, 0, 0], [0xffffffff, 0xffffffff, 0, 2]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                MODULE.decode_reg(values, 2, 2)

    def test_overlap_and_adjacent_ranges(self):
        def region(name, start, end):
            return {"node": name, "start": start, "end": end}
        a = region("ramoops@4d010000", 10, 20)
        b = region("existing", 20, 30)
        c = region("conflicting", 19, 21)
        self.assertEqual(MODULE.conflicts([a, b]), [])
        self.assertEqual(MODULE.conflicts([a, b, c]), [{"first": a, "second": c}])
        self.assertEqual(MODULE.conflicts([b, c]), [])
