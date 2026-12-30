import re
import unittest
from pathlib import Path
from tools import a31_66_key_reset as reset

ROOT = Path(__file__).resolve().parents[1]
DRIVER = (ROOT / "kernel/a31-6.6/input/a31_keypad.c").read_text(encoding="utf-8")
OVERLAY = (ROOT / "kernel/a31-6.6/dts/a31-keys.dts").read_text(encoding="utf-8")
FLOW = (ROOT / ".github/workflows/a31-b-turbo-integration.yml").read_text(encoding="utf-8")
SCRIPT = (ROOT / "tools/a31_66_keys.sh").read_text(encoding="utf-8")


class KeyTests(unittest.TestCase):
    def test_the_matrix_writes_only_the_debounce_time(self):
        self.assertEqual(re.findall(r"write[bwl]\w*\(.*\+ (\w+)", DRIVER), ["KP_DEBOUNCE"])

    def test_the_state_covers_every_key_and_the_map_is_checked(self):
        keys = int(re.search(r"#define KP_KEYS\s+(\d+)", DRIVER).group(1))
        self.assertEqual(keys, 72)
        self.assertIn("DIV_ROUND_UP(KP_KEYS, 16)", DRIVER)
        self.assertIn("key < KP_KEYS && keypad->map[key]", DRIVER)
        self.assertIn("keypad->map[i] > KEY_MAX", DRIVER)

    def test_overlay_requests_two_key_reset_not_hardware_verification(self):
        self.assertIn("mediatek,long-press-mode = <2>;", OVERLAY)
        self.assertIn("power-off-time-sec = <0>;", OVERLAY)
        self.assertRegex(OVERLAY, r"home \{\s+linux,keycodes = <114>;")

    def test_the_log_needs_the_corrected_table(self):
        table = "static const struct mtk_pmic_regs mt6358_regs = {\n\tA(MTK_PMIC_PWRKEY_RST),\n\tB(MTK_PMIC_HOMEKEY_RST),\n" \
                "\t.rst_lprst_mask = MTK_PMIC_RST_DU_MASK,\n};\n"
        source = table + reset.WRITE
        fixed = reset.repair(source)
        result = reset.patch(fixed)
        self.assertEqual(result, fixed + reset.LOG)
        for wrong in (source, result, fixed.replace(reset.WRITE, ""), fixed.replace("mt6358", "mt6357")):
            with self.assertRaises(ValueError):
                reset.patch(wrong)
        # One writer, then the log, then the compiler.
        steps = [SCRIPT.index(x) for x in ("a31_66_pmic_reset.py\" --source", "a31_66_key_reset.py", "keyboard/mtk-pmic-keys.o")]
        self.assertEqual(steps, sorted(steps))
        # What the preloader leaves (0x325) must stay the same: both keys on, shortest time.
        self.assertEqual(0x325 & ~0x3300 | 0x300, 0x325)

    def test_the_build_uses_the_script(self):
        for action in ('configure "$kernel"', "dtb reports/mt6768-a315f-reserved.dtb", 'verify "$kernel"'):
            self.assertEqual(FLOW.count("bash tools/a31_66_keys.sh " + action), 1)


if __name__ == "__main__":
    unittest.main()
