import re
import unittest
from pathlib import Path
from tools import a31_66_key_reset as reset

ROOT = Path(__file__).resolve().parents[1]
DRIVER = (ROOT / "kernel/a31-6.6/input/a31_keypad.c").read_text(encoding="utf-8")
OVERLAY = (ROOT / "kernel/a31-6.6/dts/a31-keys.dts").read_text(encoding="utf-8")
FLOW = (ROOT / ".github/workflows/a31-b-turbo-integration.yml").read_text(encoding="utf-8")


class KeyTests(unittest.TestCase):
    def test_the_matrix_writes_only_the_debounce_time(self):
        self.assertEqual(re.findall(r"write[bwl]\w*\(.*\+ (\w+)", DRIVER), ["KP_DEBOUNCE"])

    def test_the_state_covers_every_key_and_the_map_is_checked(self):
        keys = int(re.search(r"#define KP_KEYS\s+(\d+)", DRIVER).group(1))
        self.assertEqual(keys, 72)
        self.assertIn("DIV_ROUND_UP(KP_KEYS, 16)", DRIVER)
        self.assertIn("key < KP_KEYS && keypad->map[key]", DRIVER)
        self.assertIn("keypad->map[i] > KEY_MAX", DRIVER)

    def test_volume_down_and_power_still_reset_a_stuck_phone(self):
        self.assertIn("mediatek,long-press-mode = <2>;", OVERLAY)
        self.assertIn("power-off-time-sec = <0>;", OVERLAY)
        self.assertRegex(OVERLAY, r"home \{\s+linux,keycodes = <114>;")

    def test_only_the_mt6358_gets_other_reset_bits(self):
        table = "static const struct mtk_pmic_regs %s_regs = {\n\tA(MTK_PMIC_PWRKEY_RST),\n\tB(MTK_PMIC_HOMEKEY_RST),\n" \
                "\t.rst_lprst_mask = MTK_PMIC_RST_DU_MASK,\n};\n"
        source = "".join(reset.WANTED) + table % "mt6323" + table % "mt6358" + reset.WRITE
        result = reset.patch(source)
        self.assertIn(table % "mt6323", result)
        self.assertNotIn(table % "mt6358", result)
        for name in ("PWRKEY_RST)", "HOMEKEY_RST)", "RST_DU_MASK,"):
            self.assertEqual(result.count("MTK_PMIC_MT6331_" + name), 1)
        self.assertTrue(result.endswith(reset.WRITE + reset.LOG))
        for wrong in (result, source.replace("BIT(9)", "BIT(6)"), source.replace("mt6358", "mt6357")):
            with self.assertRaises(ValueError):
                reset.patch(wrong)
        # What the preloader leaves (0x325) must stay the same: both keys on, shortest time.
        self.assertEqual(0x325 & ~0x3300 | 0x300, 0x325)

    def test_the_build_uses_the_script(self):
        for action in ('configure "$kernel"', "dtb reports/mt6768-a315f-reserved.dtb", 'verify "$kernel"'):
            self.assertEqual(FLOW.count("bash tools/a31_66_keys.sh " + action), 1)


if __name__ == "__main__":
    unittest.main()
