# SPDX-License-Identifier: GPL-2.0
import unittest
from tools.a31_66_boot_markers import STAGES, instrument

class BootMarkers(unittest.TestCase):
    def setUp(self):
        self.source = "".join("\t" + anchor + "\n" for anchor, _ in STAGES)

    def test_markers_and_idempotence(self):
        result = instrument(self.source)
        for anchor, stage in STAGES:
            self.assertIn('\t' + anchor + '\n\tpr_notice("LUXURY_V43_STAGE: ' + stage + '\\n");\n', result)
        self.assertEqual(instrument(result), result)

    def test_missing_or_duplicate_anchor_rejected(self):
        for anchor, _ in STAGES:
            with self.assertRaises(ValueError):
                instrument(self.source.replace("\t" + anchor + "\n", ""))
            with self.assertRaises(ValueError):
                instrument(self.source + "\t" + anchor + "\n")

    def test_misplaced_marker_rejected(self):
        with self.assertRaises(ValueError):
            instrument(self.source + '\tpr_notice("LUXURY_V43_STAGE: ARCH_SETUP_RETURNED\\n");\n')
