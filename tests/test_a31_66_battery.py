import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = (ROOT / "kernel/a31-6.6/power/a31_battery.c").read_text(encoding="utf-8")
# Thermistor table of the stock SM-A315 device tree: raw converter value to 0.1 degrees.
STOCK = {117: 850, 551: 400, 915: 270, 991: 250, 1185: 200, 2306: 0, 3563: -200}


def constant(name):
    return int(re.search(r"#define %s\s+(\w+)" % name, DRIVER).group(1), 0)


class BatteryTests(unittest.TestCase):
    def test_only_mode_sync_and_watchdog_are_written(self):
        # The current and voltage limits of the bootloader and the fuel gauge stay untouched.
        self.assertNotRegex(DRIVER, r"smbus_write|i2c_master_send|i2c_transfer")
        self.assertEqual(DRIVER.count("I2C_SMBUS_WRITE"), 1)
        written = set(re.findall(r"a31_charger_update\(bat, (\w+)", DRIVER))
        self.assertEqual({name: constant(name) for name in written},
                         {"CHG_MODE": 0x18, "CHG_WATCHDOG": 0x24, "CHG_SYNC": 0x3A})
        self.assertEqual(set(re.findall(r"a31_set_mode\(bat, (\w+)\)", DRIVER)),
                         {"CHG_MODE_POWER", "CHG_MODE_CHARGE"})

    def test_the_watchdog_is_only_restarted_after_the_policy(self):
        body = DRIVER[DRIVER.index("static int a31_control_charge("):]
        body = body[:body.index("\n}\n")]
        self.assertLess(body.index("if (blocked)\n\t\treturn"), body.index("CHG_WATCHDOG_CLEAR"))
        self.assertEqual(DRIVER.count("bat, CHG_WATCHDOG,"), 1)
        # The bootloader sets 80 seconds, so three polls fit before it expires.
        period = int(re.search(r"POLL_PERIOD\s+\((\d+) \* HZ\)", DRIVER).group(1))
        self.assertLess(3 * period, 80)

    @unittest.skipUnless(shutil.which("cc"), "needs a C compiler")
    def test_policy(self):
        good = dict(charging=1, watchdog=1, present=1, fault=0, done=0, level=73, max_level=100, temp=237,
                    battery_mv=4110, float_mv=4350, current_ma=500)
        cases = [({}, None), ({"watchdog": 0}, "watchdog off"), ({"present": 0}, "no battery"),
                 ({"fault": 1}, "charger fault"), ({"done": 1}, "full"),
                 ({"float_mv": 4385}, "voltage limit too high"), ({"float_mv": 4380}, None),
                 ({"current_ma": 1050}, "current limit too high"),
                 ({"battery_mv": 4381}, "battery voltage"), ({"battery_mv": 2999}, "battery voltage"),
                 ({"temp": 49}, "too cold"), ({"temp": 50}, None), ({"temp": -200}, "too cold"),
                 ({"temp": 420}, None), ({"temp": 421}, "too hot"), ({"temp": 850}, "too hot"),
                 ({"temp": 401, "charging": 0}, "too hot"), ({"temp": 400, "charging": 0}, None),
                 ({"temp": 69, "charging": 0}, "too cold"), ({"temp": 70, "charging": 0}, None),
                 ({"level": 100}, None), ({"level": 98, "charging": 0}, "full"),
                 ({"level": 97, "charging": 0}, None),
                 ({"level": 29, "max_level": 30}, None), ({"level": 30, "max_level": 30}, "level limit"),
                 ({"level": 28, "max_level": 30, "charging": 0}, "level limit"),
                 ({"level": 27, "max_level": 30, "charging": 0}, None)]
        calls = "".join("{struct a31_charge_state s={%s};const char*r=a31_charge_blocked(&s);puts(r?r:\"ok\");}\n"
                        % ",".join(".%s=%d" % item for item in {**good, **change}.items())
                        for change, _ in cases)
        with tempfile.TemporaryDirectory() as folder:
            source, program = Path(folder) / "t.c", Path(folder) / "t"
            source.write_text('#include <stdio.h>\n#include "a31_charge_policy.h"\nint main(void){\n%s}\n' % calls)
            subprocess.run(["cc", "-Wall", "-Werror", "-I", str(ROOT / "kernel/a31-6.6/power"),
                            str(source), "-o", str(program)], check=True)
            output = subprocess.run([str(program)], check=True, capture_output=True, text=True).stdout.split("\n")
        self.assertEqual(output[:-1], [reason or "ok" for _, reason in cases])

    def test_interrupt_registers_are_not_read(self):
        # A read clears them.
        reads = re.findall(r"a31_charger_read\(bat, (\w+)", DRIVER) + re.findall(
            r'a31_log_charger\(bat, "\w+", (\w+)', DRIVER)
        first = [constant(name) for name in reads if name.startswith("CHG_")]
        self.assertGreaterEqual(len(first), 9)
        self.assertGreater(min(first), 0x0A)

    def test_millivolts_are_converted_to_the_raw_stock_values(self):
        full, steps = constant("ADC_FULL_MV"), constant("ADC_STEPS")
        self.assertRegex(DRIVER, r"DIV_ROUND_CLOSEST\(mv \* ADC_STEPS, ADC_FULL_MV\)")
        for raw in STOCK:
            millivolt = raw * full // steps
            self.assertLessEqual(abs(round(millivolt * steps / full) - raw), 3)

    def test_android_finds_the_battery_at_the_stock_device(self):
        # The policy of the phone lets the health service read only below samsung_mobile_device:battery.
        self.assertIn("of_find_device_by_node(bat->stock)", DRIVER)
        self.assertEqual(DRIVER.count("power_supply_register(place ? &place->dev : dev,"), 2)
        for name in ("CAPACITY", "PRESENT", "HEALTH", "STATUS"):
            self.assertIn("\tPOWER_SUPPLY_PROP_%s,\n" % name, DRIVER)
        self.assertIn("a31_usb_properties[] = { POWER_SUPPLY_PROP_ONLINE }", DRIVER)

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
