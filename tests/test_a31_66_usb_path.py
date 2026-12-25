import tempfile
import unittest
from pathlib import Path
from tools import a31_66_usb_path as tool


class UsbPathTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.kernel = Path(tmp.name)
        (self.kernel / "drivers/i2c").mkdir(parents=True)
        self.makefile = self.kernel / "drivers/i2c/Makefile"
        self.makefile.write_text("i2c-core-objs := i2c-core.o\n")

    def test_patch_is_added_once(self):
        tool.patch(self.kernel)
        self.assertTrue(self.makefile.read_text().endswith(tool.RULE))
        with self.assertRaisesRegex(ValueError, "already added"):
            tool.patch(self.kernel)

    def test_values_match_the_samsung_driver(self):
        usb, dm_shift, dp_shift = 1, 5, 2
        self.assertIn("PATH_USB\t%#x" % (usb << dm_shift | usb << dp_shift), tool.SOURCE)
        self.assertIn("PATH_MASK\t%#x" % (7 << dm_shift | 7 << dp_shift), tool.SOURCE)
        self.assertEqual(tool.SOURCE.count("I2C_SMBUS_WRITE"), 1)

    def test_verify_needs_code_and_symbol(self):
        boot = self.kernel / "arch/arm64/boot"
        boot.mkdir(parents=True)
        (boot / "Image").write_bytes(b"A31 usb path: samsung,muic-i2c")
        (self.kernel / "System.map").write_text("0 t other\n")
        with self.assertRaisesRegex(ValueError, "not linked"):
            tool.verify(self.kernel)
        (self.kernel / "System.map").write_text("0 t a31_usb_path_init\n")
        tool.verify(self.kernel)


if __name__ == "__main__":
    unittest.main()
