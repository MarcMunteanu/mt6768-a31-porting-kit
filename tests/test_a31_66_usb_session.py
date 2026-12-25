import tempfile
import unittest
from pathlib import Path
from tools import a31_66_usb_session as tool


class UsbSessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.kernel = Path(tmp.name)
        self.makefile = self.kernel / "drivers/i2c/Makefile"
        self.phy = self.kernel / tool.PHY
        for path, text in ((self.makefile, "i2c-core-objs := i2c-core.o\n"),
                           (self.phy, "switch (mode) {\n" + tool.DEVICE_CASE + "}\n")):
            path.parent.mkdir(parents=True)
            path.write_text(text)

    def test_patch_is_added_once(self):
        tool.patch(self.kernel)
        self.assertIn(tool.DEVICE_SESSION, self.phy.read_text())
        self.assertNotIn(tool.DEVICE_CASE, self.phy.read_text())
        self.assertTrue(self.makefile.read_text().endswith(tool.RULE))
        with self.assertRaisesRegex(ValueError, "already added"):
            tool.patch(self.kernel)

    def test_unknown_phy_driver_changes_nothing(self):
        self.phy.write_text("switch (mode) {}\n")
        with self.assertRaisesRegex(ValueError, "unexpected device mode"):
            tool.patch(self.kernel)
        self.assertNotIn(tool.RULE, self.makefile.read_text())

    def test_session_matches_samsung_phy_dev_active(self):
        # set_usb_phy_mode(PHY_DEV_ACTIVE): clear 0x10, set 0x2f, set 0x3f << 8.
        for before in (0, 0x3f11, 0xffffffff):
            samsung = (before & ~0x10) | 0x2f | 0x3f << 8
            self.assertEqual((before & ~tool.SESSION_MASK) | tool.SESSION_DEVICE, samsung)

    def test_boot_selects_the_usb_path(self):
        # Samsung: MANSW_USB (1) in the D- field (bit 5) and the D+ field (bit 2).
        self.assertIn("PATH_USB\t%#x" % (1 << 5 | 1 << 2), tool.SOURCE)
        self.assertIn("PATH_MASK\t%#x" % (7 << 5 | 7 << 2), tool.SOURCE)
        init = tool.SOURCE.split("a31_usb_state_init(void)")[1]
        self.assertIn("muic_update(bus, MANUAL_SW_CTRL, PATH_MASK, PATH_USB)", init)

    def test_only_the_switch_registers_are_written(self):
        log = tool.SOURCE.split("a31_usb_state_log(struct")[1].split("DECLARE_DELAYED_WORK")[0]
        self.assertNotIn("muic_update", log)
        self.assertNotIn("write", log)
        self.assertEqual(tool.SOURCE.count("I2C_SMBUS_WRITE"), 1)
        self.assertEqual(tool.SOURCE.count("muic_update(bus, "), 2)

    def test_verify_needs_code_and_symbol(self):
        boot = self.kernel / "arch/arm64/boot"
        boot.mkdir(parents=True)
        (boot / "Image").write_bytes(b"A31 forced device session %#x")
        (self.kernel / "System.map").write_text("0 t other\n")
        with self.assertRaisesRegex(ValueError, "not linked"):
            tool.verify(self.kernel)
        (self.kernel / "System.map").write_text("0 t a31_usb_state_init\n")
        tool.verify(self.kernel)


if __name__ == "__main__":
    unittest.main()
