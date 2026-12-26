import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "kernel/a31-6.6"
DRIVER = (DIR / "cpufreq/a31_cpufreq.c").read_text(encoding="utf-8")
TEMP = (DIR / "cpufreq/a31_cpu_temp.c").read_text(encoding="utf-8")
OVERLAY = (DIR / "dts/a31-cpufreq.dts").read_text(encoding="utf-8")
FLOW = (ROOT / ".github/workflows/a31-b-turbo-integration.yml").read_text(encoding="utf-8")

# Factory tables of 4.14 (mtk_cpufreq_opp_table.h) in 10 uV: chip level 0, chip level 3.
VOLTS = {
    "small": ("96250 93125 89375 88125 85625 84375 83125 80000 77500 76250 74375 73125 71875 70000 67500 65000",
              "92500 88125 85625 84375 82500 81250 80000 77500 75625 74375 73125 71875 70625 69375 67500 65000"),
    "big": ("108750 107500 106250 105000 103125 100000 96875 93125 90000 86875 84375 80000 76875 73125 70000 67500",
            "107500 106250 105000 103750 102500 99375 96250 93125 89375 86250 84375 80000 76250 73125 70000 67500"),
    "bus": ("94375 90000 87500 86250 83750 81875 80000 78125 76250 75000 73125 71875 70625 69375 67500 65000",
            "95000 90625 88125 86875 84375 82500 80000 78750 76250 75000 73750 71875 70625 69375 67500 65000"),
}


def plls():
    found = {}
    pattern = r'"(small|big|bus)", (0x\w+), FHCTL \+ (0x\w+), BIT\((\d)\), (0x\w+), \w+, 0, \{(.*?)\} \}\s*\}'
    for name, con1, block, bit, divider, opps in re.findall(pattern, DRIVER, re.S):
        steps = re.findall(r"\{\s*(\d+), (\d),\s*(\d+)", opps + "}")
        found[name] = (con1, block, int(bit), divider, [tuple(map(int, step)) for step in steps])
    return found


class CpufreqTests(unittest.TestCase):
    def test_each_pll_uses_its_own_hopping_block(self):
        # mtk_fhreg.h: block 0 is 0x20c, block 7 is 0x21c, block 8 is 0x22c.
        self.assertEqual({name: pll[:4] for name, pll in plls().items()}, {
            "small": ("0x21c", "0xc8", 7, "0xa2a0"),
            "big": ("0x20c", "0x3c", 0, "0xa2a4"),
            "bus": ("0x22c", "0xdc", 8, "0xa2e0"),
        })

    def test_the_voltage_is_enough_for_both_chip_levels(self):
        for name, (first, second) in VOLTS.items():
            steps = plls()[name][4]
            self.assertEqual(len(steps), 16)
            wanted = [10 * max(a, b) for a, b in zip(map(int, first.split()), map(int, second.split()))]
            self.assertEqual([step[2] for step in steps], wanted)
            for lower in (lambda s: s[0], lambda s: s[2]):
                self.assertEqual(sorted(map(lower, steps), reverse=True), [lower(s) for s in steps])
            self.assertTrue(all((step[2] - 500000) % 6250 == 0 for step in steps))

    def test_the_pll_stays_in_its_range(self):
        for pll in plls().values():
            for mhz, posdiv, _ in pll[4]:
                self.assertTrue(1500 <= mhz << posdiv <= 3800, (mhz, posdiv))
                self.assertLess(((mhz << posdiv) << 14) // 26, 1 << 22)

    def test_the_bus_never_slows_down_when_a_cluster_speeds_up(self):
        body = DRIVER.split("cci_map[OPPS][OPPS] = {")[1].split("};")[0]
        rows = [list(map(int, re.findall(r"\d+", row))) for row in re.findall(r"\{([^}]*)\}", body)]
        self.assertEqual([len(row) for row in rows], [16] * 16)
        for row in rows:
            self.assertEqual(row, sorted(row))
        for column in zip(*rows):
            self.assertEqual(list(column), sorted(column))
        self.assertLessEqual(max(map(max, rows)), 15)

    def test_voltage_goes_up_before_the_clock_and_down_after_it(self):
        body = DRIVER.split("static int set_opps(")[1].split("\n}")[0]
        up, clock, down = (body.index(text) for text in
                           ("uv[i] > a31.supply[i].uv", "set_pll(&plls[i]", "uv[i] < a31.supply[i].uv"))
        self.assertTrue(up < clock < down)

    def test_the_sensor_is_checked_before_the_first_step(self):
        body = DRIVER.split("static int a31_cpufreq_probe(")[1].split("\n}")[0]
        order = [body.index(name) for name in
                 ("check_chip(", "check_start(", "a31_cpu_temp_init(", "first_step(", "check_steps(",
                  "cpufreq_register_driver(")]
        self.assertEqual(order, sorted(order))

    def test_the_speed_is_measured_before_anything_is_written(self):
        body = DRIVER.split("static int check_start(")[1].split("\n}")[0]
        self.assertIn("check_speed(&plls[i])", body)
        self.assertNotRegex(body, r"\b(wr|writel|set_\w+|hop|regmap_write)\(")
        # LK leaves 0 and 4.14 writes 8; both mean "divide by 1" there.
        self.assertIn("CKDIV_DIVIDER(v) == 0 || CKDIV_DIVIDER(v) == 8", DRIVER)

    def test_an_error_goes_back_to_the_speed_of_the_bootloader(self):
        # Values that LK left on the phone: 1175, 1087 and 822 MHz at 0.8 V.
        index = re.search(r"lk_index\[PLLS\] = \{ (\d+), (\d+), (\d+) \}", DRIVER).groups()
        steps = [plls()[name][4][int(i)] for name, i in zip(("small", "big", "bus"), index)]
        self.assertEqual([step[0] for step in steps], [1175, 1087, 821])
        self.assertLessEqual(max(step[2] for step in steps), 800000)
        body = DRIVER.split("static int set_opps(")[1].split("\n}")[0]
        self.assertIn("a31.broken = true;\n\t\tslow_down();", body)

    def test_the_voltage_is_read_until_it_arrives(self):
        body = DRIVER.split("static int set_supply(")[1].split("\n}")[0]
        self.assertRegex(body, r"i < SETTLE_READS[^}]*regulator_get_voltage[^}]*udelay\(5\)")

    def test_the_calibration_never_reaches_the_log(self):
        for line in re.findall(r"(?:pr_|dev_)\w+\([^;]*;", TEMP):
            self.assertNotRegex(line, r"\bcal\.|offset\[|\bw[0-3]\b")

    def test_the_overlay_follows_the_register_order(self):
        order = re.search(r"enum \{ (REG_APMIXED.*?), REGS \}", DRIVER).group(1).split(", ")
        self.assertEqual(order, ["REG_APMIXED", "REG_MCUCFG", "REG_THERM", "REG_AUXADC", "REG_INFRA"])
        self.assertEqual(re.findall(r"<0 (0x\w+) 0 0x\w+>", OVERLAY),
                         ["0x1000c000", "0x0c530000", "0x1100b000", "0x11001000", "0x10001000"])

    def test_the_build_uses_the_script(self):
        for action in ('configure "$kernel"', "dtb reports/mt6768-a315f-reserved.dtb", 'verify "$kernel"'):
            self.assertEqual(FLOW.count("bash tools/a31_66_cpufreq.sh " + action), 1)


if __name__ == "__main__":
    unittest.main()
