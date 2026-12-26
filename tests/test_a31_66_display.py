import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "kernel/a31-6.6"
DRIVER = (ROOT / "display/a31_lk_display.c").read_text(encoding="utf-8")
DTS = (ROOT / "dts/a31-lk-display.dts").read_text(encoding="utf-8")


class DisplayTests(unittest.TestCase):
    def test_register_blocks_match_the_driver_order(self):
        names = re.search(r"enum \{ (.*?), REG_COUNT \}", DRIVER).group(1).lower().split(", ")
        blocks = re.findall(r"<0 0x[0-9a-f]+ 0 0x1000>[,;]\s*/\* (\w+)", DTS)
        self.assertEqual([name.rstrip("0") for name in names if name != "ovl0_2l"],
                         [name.rstrip("0") for name in blocks if name != "ovl0_2l"])
        self.assertEqual(names.index("ovl0_2l"), blocks.index("ovl0_2l"))

    def test_compatible_matches(self):
        name = re.search(r'compatible = "([^"]+)"', DTS).group(1)
        self.assertIn('.compatible = "%s"' % name, DRIVER)

    def test_power_and_clocks_are_checked_before_display_access(self):
        probe = DRIVER[DRIVER.index("static int a31_display_probe"):]
        order = [probe.index(x) for x in ("PWR_DISP", "clk_bulk_prepare_enable", "a31_check_hardware", "drm_dev_register")]
        self.assertEqual(order, sorted(order))

    def test_framebuffer_mapping_rejects_null(self):
        self.assertIn("IS_ERR_OR_NULL(screen)", DRIVER)
        self.assertIn("screen ? PTR_ERR(screen) : -ENOMEM", DRIVER)

    def test_panel_components_share_interface(self):
        for part in ("transport", "backlight", "power"):
            source = (ROOT / ("panel/a31_ea8076_" + part + ".c")).read_text()
            self.assertIn('#include "a31_ea8076.h"', source)
            self.assertNotRegex(source, r"struct a31_ea8076_(ops|backlight|power)\s*\{")

    def test_power_registers_are_never_written(self):
        self.assertNotRegex(DRIVER, r"wr\(a31, SPM")


if __name__ == "__main__":
    unittest.main()
