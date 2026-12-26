import unittest
from tools import a31_66_always_on as tool

BRINGUP = '\tMUX_GATE_CLR_SET_UPD(CLK_TOP_{0}, "{1}", p, CLK_CFG_5,\n\t\tSET, CLR, 0, 2, INVALID_MUX_GATE,\n\t\tINVALID_UPDATE_REG, INVALID_UPDATE_SHIFT),\n'
ACTIVE = '\tMUX_GATE_CLR_SET_UPD(CLK_TOP_{0}, "{1}", p, CLK_CFG_5,\n\t\tSET, CLR, 0, 2, 7, CLK_CFG_UPDATE, 20),\n'
NAMES = (("SSPM_SEL", "sspm_sel"), ("DXCC_SEL", "dxcc_sel"), ("SPM_SEL", "spm_sel"))
SOURCE = "".join(BRINGUP.format(*n) for n in NAMES) + "#else\n" + "".join(ACTIVE.format(*n) for n in NAMES)


class AlwaysOnTests(unittest.TestCase):
    def test_only_the_active_firmware_clocks_become_critical(self):
        head, _, active = tool.transform(SOURCE).partition("#else\n")
        self.assertEqual(head, SOURCE.partition("#else\n")[0])
        self.assertEqual(active.count("CLK_IS_CRITICAL"), 2)
        self.assertIn(ACTIVE.format(*NAMES[1]), active)
        self.assertIn('MUX_GATE_CLR_SET_UPD_FLAGS(CLK_TOP_SSPM_SEL, "sspm_sel"', active)
        self.assertIn("7, CLK_CFG_UPDATE, 20, CLK_IS_CRITICAL),", active)

    def test_unknown_or_patched_source_is_rejected(self):
        for source in ("", tool.transform(SOURCE)):
            with self.assertRaisesRegex(ValueError, "expected one gated entry"):
                tool.transform(source)


if __name__ == "__main__":
    unittest.main()
