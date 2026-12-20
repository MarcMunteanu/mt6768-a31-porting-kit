import struct
import unittest

from a31_66_voltage_profile import profile


def nodes(tag):
    return {"/emi": {"compatible": b"mediatek,emi\0", "emi_info,dram_type": tag}}


class StockProfile(unittest.TestCase):
    def test_upper_bits_are_not_the_type(self):
        # Includes the live board's tag. Match stock's &0xF behavior.
        for raw in (3, 0xff000003, 0xfffffff3):
            result = profile(nodes(struct.pack(">I", raw)))
            self.assertEqual((result["dram_type"], result["stock_spmfw_index"]),
                             ("LPDDR4X", 1))
            self.assertEqual(result["stock_step0_rate"], 3600)

    def test_lpddr3(self):
        result = profile(nodes(struct.pack(">I", 1)))
        self.assertEqual(result["stock_spmfw_index"], 3)
        self.assertEqual(result["stock_step0_rate"], 1866)

    def test_lpddr4_requires_observed_rate(self):
        result = profile(nodes(struct.pack(">I", 2)))
        self.assertTrue(result["needs_rate_evidence"])
        self.assertIsNone(result["stock_spmfw_index"])
        self.assertIsNone(result["stock_step0_rate"])

    def test_bad_tags_and_ambiguous_providers(self):
        for tag in (b"", b"\x03", bytes(8), struct.pack(">I", 0), struct.pack(">I", 4)):
            with self.assertRaises(ValueError):
                profile(nodes(tag))
        with self.assertRaises(ValueError):
            profile({})
        ambiguous = nodes(struct.pack(">I", 3))
        ambiguous["/other"] = dict(ambiguous["/emi"])
        with self.assertRaises(ValueError):
            profile(ambiguous)

    def test_compatible_is_a_string_list(self):
        data = nodes(struct.pack(">I", 3))
        data["/emi"]["compatible"] = b"vendor,other\0mediatek,emi\0"
        self.assertEqual(profile(data)["stock_spmfw_index"], 1)
        data["/emi"]["compatible"] = b"mediatek,emi-extra\0"
        with self.assertRaises(ValueError):
            profile(data)


if __name__ == "__main__":
    unittest.main()
