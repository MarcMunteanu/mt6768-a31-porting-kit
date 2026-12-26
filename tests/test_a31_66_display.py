import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "kernel/a31-6.6"
DRIVER = (ROOT / "display/a31_lk_display.c").read_text(encoding="utf-8")
TABLE = (ROOT / "display/a31_brightness.h").read_text(encoding="utf-8")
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

    def test_brightness_table_stays_in_the_normal_range(self):
        rows = TABLE[TABLE.index("= {"):TABLE.index("};")]
        values = [int(x) for x in re.findall(r"\d+", rows)]
        self.assertEqual(len(values), 256)
        self.assertEqual((values[0], values[-1]), (3, 1023))
        self.assertEqual(values, sorted(values))

    def test_brightness_only_unlocks_and_writes_its_register(self):
        update = DRIVER[DRIVER.index("static int a31_backlight_update"):
                        DRIVER.index("static const struct backlight_ops")]
        commands = re.findall(r"a31_send_command\(a31, (.*?)\);", update, re.S)
        self.assertEqual([re.sub(r"\s+", " ", c) for c in commands], [
            "DSI_LONG_WRITE_3, EA8076_UNLOCK", "EA8076_HBM_OFF, 0",
            "DSI_LONG_WRITE_3, (value & 0xff) << 16 | value >> 8 << 8 | 0x51",
            "DSI_LONG_WRITE_3, EA8076_LOCK"])
        self.assertEqual(DRIVER.count("a31_send_command(a31, "), 4)

    def test_command_words_match_the_stock_sequences(self):
        def word(name):
            return int(re.search(r"#define %s\s+(0x[0-9a-f]+)" % name, DRIVER).group(1), 16).to_bytes(4, "little")

        self.assertEqual(word("DSI_LONG_WRITE_3"), bytes([2, 0x39, 3, 0]))
        self.assertEqual(word("EA8076_UNLOCK")[:3], bytes([0xf0, 0x5a, 0x5a]))
        self.assertEqual(word("EA8076_LOCK")[:3], bytes([0xf0, 0xa5, 0xa5]))
        self.assertEqual(word("EA8076_HBM_OFF"), bytes([0, 0x15, 0x53, 0x28]))

    def test_frames_and_commands_share_one_lock(self):
        for name in ("a31_backlight_update", "a31_plane_update", "a31_plane_disable"):
            body = DRIVER[DRIVER.index(name + "("):]
            body = body[:body.index("\n}\n")]
            self.assertIn("mutex_lock(&a31->dsi_lock)", body)
            self.assertIn("mutex_unlock(&a31->dsi_lock)", body)

    def test_power_registers_are_never_written(self):
        self.assertNotRegex(DRIVER, r"wr\(a31, SPM")


if __name__ == "__main__":
    unittest.main()
