import unittest

from tools.a31_66_dtb_boot_deps import audit


class FakeFdt:
    def __init__(self, missing_clock=False):
        self.missing_clock = missing_clock
        self.nodes = {
            "/": ["intc", "clock", "pinctrl", "regulator", "mmc@11230000"],
            "/intc": [], "/clock": [],
            "/pinctrl": ["mmc-state"], "/pinctrl/mmc-state": [],
            "/regulator": ["vemc"], "/regulator/vemc": [],
            "/mmc@11230000": [],
        }
        self.cell_props = {
            ("/intc", "phandle"): [1],
            ("/clock", "phandle"): [2],
            ("/clock", "#clock-cells"): [1],
            ("/pinctrl/mmc-state", "phandle"): [3],
            ("/regulator/vemc", "phandle"): [4],
            ("/mmc@11230000", "clocks"): [99 if missing_clock else 2, 7],
            ("/mmc@11230000", "pinctrl-0"): [3],
            ("/mmc@11230000", "vmmc-supply"): [4],
            ("/mmc@11230000", "interrupt-parent"): [1],
            ("/mmc@11230000", "interrupts"): [109, 4],
        }
        self.string_props = {
            ("/intc", "compatible"): ["arm,gic-v3"],
            ("/clock", "compatible"): ["mediatek,mt6768-clk"],
            ("/pinctrl", "compatible"): ["mediatek,mt6768-pinctrl"],
            ("/regulator", "compatible"): ["regulator-fixed"],
            ("/mmc@11230000", "clock-names"): ["source", "hclk"],
        }

    def children(self, node):
        return self.nodes[node]

    def cells(self, node, prop):
        key = (node, prop)
        if key not in self.cell_props:
            raise KeyError(key)
        return self.cell_props[key]

    def strings(self, node, prop):
        key = (node, prop)
        if key not in self.string_props:
            raise KeyError(key)
        return self.string_props[key]


class BootDependencyAuditTest(unittest.TestCase):
    def test_resolves_all_boot_providers(self):
        report = audit(FakeFdt())
        self.assertTrue(report["summary"]["pass"])
        self.assertEqual(4, report["summary"]["provider_count"])
        self.assertFalse(report["summary"]["physical_storage_verified"])

    def test_reports_missing_clock_provider(self):
        report = audit(FakeFdt(missing_clock=True))
        self.assertFalse(report["summary"]["pass"])
        # With the provider missing its #clock-cells stride is unknowable, so
        # both remaining cells are conservatively reported rather than hidden.
        self.assertEqual(["clocks:63", "clocks:7"], report["summary"]["failures"])


if __name__ == "__main__":
    unittest.main()
