import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = (ROOT / "kernel/a31-6.6/power/a31_battery.c").read_text(encoding="utf-8")
# Thermistor table of the stock SM-A315 device tree: raw converter value to 0.1 degrees.
STOCK = {117: 850, 551: 400, 915: 270, 991: 250, 1185: 200, 2306: 0, 3563: -200}


def constant(name):
    return int(re.search(r"#define %s\s+(\w+)" % name, DRIVER).group(1), 0)


class BatteryTests(unittest.TestCase):
    def test_the_driver_never_writes_to_the_chip(self):
        self.assertNotRegex(DRIVER, r"I2C_SMBUS_WRITE|smbus_write|i2c_master_send|i2c_transfer")
        self.assertEqual(set(re.findall(r"I2C_SMBUS_(?:READ|WRITE)\b", DRIVER)), {"I2C_SMBUS_READ"})

    def test_interrupt_registers_are_not_read(self):
        # A read clears them.
        reads = re.findall(r"a31_charger_read\(bat, (\w+)", DRIVER) + re.findall(
            r'a31_log_charger\(bat, "\w+", (\w+)', DRIVER)
        first = [constant(name) for name in reads if name.startswith("CHG_")]
        self.assertGreaterEqual(len(first), 4)
        self.assertGreater(min(first), 0x0A)

    def test_millivolts_are_converted_to_the_raw_stock_values(self):
        full, steps = constant("ADC_FULL_MV"), constant("ADC_STEPS")
        self.assertRegex(DRIVER, r"DIV_ROUND_CLOSEST\(mv \* ADC_STEPS, ADC_FULL_MV\)")
        for raw in STOCK:
            millivolt = raw * full // steps
            self.assertLessEqual(abs(round(millivolt * steps / full) - raw), 3)

    def test_the_gauge_is_enabled_only_together_with_the_driver(self):
        dts = (ROOT / "kernel/a31-6.6/dts/a31-s2mu106-mfd.dts").read_text(encoding="utf-8")
        node = dts[dts.index("s2mu106-fuelgauge@3B"):]
        self.assertIn('status = "okay"', node[:node.index("};")])
        self.assertIn('.compatible = "samsung,s2mu106-fuelgauge"', DRIVER)
        flow = (ROOT / ".github/workflows/a31-b-turbo-integration.yml").read_text(encoding="utf-8")
        for action in ("configure", "verify"):
            self.assertIn('bash tools/a31_66_battery.sh %s "$kernel"' % action, flow)


if __name__ == "__main__":
    unittest.main()
