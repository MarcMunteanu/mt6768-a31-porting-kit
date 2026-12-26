import re
import tempfile
import unittest
from pathlib import Path
from tools import a31_66_ion as tool

ION = "".join(f"#define ION_IOC_{name} _IOWR(ION_IOC_MAGIC, {number}, struct x)\n" for name, number in
              re.findall(r"#define ION_IOC_(\w+)\s+_IOWR\('I', (\d+),", (tool.ROOT / "a31_ion_abi.h").read_text()))
GED = (tool.ROOT / "a31_ged_abi.h").read_text()


class IonTests(unittest.TestCase):
    def test_command_numbers_are_those_of_the_stock_kernel(self):
        tool.check_stock(ION)
        tool.check_ged(GED)
        for check, text in ((tool.check_stock, ION), (tool.check_ged, GED)):
            for bad in ("", text.replace("ION_IOC_MAGIC, 1,", "ION_IOC_MAGIC, 99,").replace(" 100\n", " 99\n")):
                with self.subTest(check=check), self.assertRaises(ValueError):
                    check(bad)

    def test_verify_needs_every_entry_point(self):
        names = ("a31_ion_ioctl", "a31_ion_compat_ioctl", "a31_ion_init", "a31_ged_ioctl", "a31_ged_compat_ioctl")
        with tempfile.TemporaryDirectory() as directory:
            kernel = Path(directory)
            for missing in (None, *names):
                (kernel / "System.map").write_text("".join(f"0 t {name}\n" for name in names if name != missing))
                if missing is None:
                    tool.verify(kernel)
                    continue
                with self.subTest(missing), self.assertRaises(ValueError):
                    tool.verify(kernel)


if __name__ == "__main__":
    unittest.main()
