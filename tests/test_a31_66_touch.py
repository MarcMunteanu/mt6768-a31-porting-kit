import ctypes
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = (ROOT / "kernel/a31-6.6/input/a31_ist40xx.c").read_text(encoding="utf-8")


class StockTouch(ctypes.LittleEndianStructure):
    """First two words of ts_event_coordinate in the Samsung driver."""

    _pack_ = 1
    _fields_ = [(name, ctypes.c_uint8, bits) for name, bits in (
        ("event", 2), ("id", 4), ("status", 2), ("x_11_4", 8), ("y_11_4", 8),
        ("y_3_0", 4), ("x_3_0", 4), ("major", 8), ("minor", 8), ("z", 6), ("type", 2),
        ("rest", 8))]


def field(name, word):
    high, low = map(int, re.search(r"#define IST_%s\s+GENMASK\((\d+), (\d+)\)" % name, DRIVER).groups())
    return (word >> low) & ((1 << (high - low + 1)) - 1)


class TouchTests(unittest.TestCase):
    def test_touch_layout_matches_the_stock_structure(self):
        x, y = 0x3A7, 0x91C
        raw = bytes(StockTouch(0, 11, 2, x >> 4, y >> 4, y & 15, x & 15, 21, 34, 45, 3, 0))
        self.assertEqual(len(raw), 8)
        first, second = (int.from_bytes(raw[i:i + 4], "little") for i in (0, 4))
        self.assertEqual((field("EVENT", first), field("ID", first), field("STATUS", first)), (0, 11, 2))
        self.assertEqual(field("X_HIGH", first) << 4 | field("X_LOW", first), x)
        self.assertEqual(field("Y_HIGH", first) << 4 | field("Y_LOW", first), y)
        self.assertEqual([field(n, second) for n in ("MAJOR", "MINOR", "PRESSURE")], [21, 34, 45])

    def test_flash_and_calibration_commands_are_never_sent(self):
        # Only the bus mode, hold, mode and start registers may be written.
        targets = set(re.findall(r"a31_write\(ts, (\w+)", DRIVER))
        self.assertEqual(targets, {"IST_I2C_CTRL", "IST_FW_HOLD", "IST_SET_MODE", "IST_FW_START"})
        self.assertNotIn("request_firmware", DRIVER)

    def test_every_constant_is_defined(self):
        used = set(re.findall(r"\bIST_\w+", DRIVER))
        defined = set(re.findall(r"#define (IST_\w+)", DRIVER))
        self.assertEqual(used, defined)

    def test_chip_answers_before_the_input_device_exists(self):
        probe = DRIVER[DRIVER.index("static int a31_touch_probe"):]
        order = [probe.index(x) for x in ("a31_power_on(", "a31_read_info(", "a31_register_input(",
                                          "devm_request_threaded_irq(", "a31_start(")]
        self.assertEqual(order, sorted(order))

    def test_reads_fit_the_buffer(self):
        words = {n: int(v) for n, v in re.findall(r"#define IST_(INFO_WORDS|TOUCH_WORDS|FIRST_TOUCHES)\s+(\d+)", DRIVER)}
        self.assertLessEqual(words["FIRST_TOUCHES"] * words["TOUCH_WORDS"], words["INFO_WORDS"])

    def test_the_build_uses_the_driver(self):
        flow = (ROOT / ".github/workflows/a31-b-turbo-integration.yml").read_text(encoding="utf-8")
        for action in ("configure", "verify"):
            self.assertIn('bash tools/a31_66_touch.sh %s "$kernel"' % action, flow)


if __name__ == "__main__":
    unittest.main()
