import unittest
from a31_66_module_order import NAMES, ordered, flat_metadata


class OrderTest(unittest.TestCase):
    def test_graph(self):
        rows = ["extra/" + m + ".ko:" for m in sorted(NAMES)]
        def edge(m, deps):
            rows[sorted(NAMES).index(m)] = "extra/" + m + ".ko:" + "".join(" extra/" + d + ".ko" for d in deps)
        edge("mod-s2mu106-muic", ["mod-core-muic", "mod-s2mu106-core"])
        edge("mtk-smi-dbg", ["mtk-smi"])
        edge("mtk-cmdq-drv-ext", ["mtk-smi-dbg", "iommu_debug", "irq-dbg", "mmprofile"])
        self.assertEqual(len(ordered(rows)), 11)
        order = ordered(rows)
        aliases = ["# depmod", "alias i2c:s2mu106 mod_s2mu106_core"]
        result = flat_metadata(rows, order, aliases, ["# empty"])
        self.assertIn("mtk-smi-dbg.ko: mtk-smi.ko", result["modules.dep"])
        self.assertEqual(result["modules.load"], [item[6:] for item in order])
        self.assertEqual(result["modules.alias"], aliases[1:])
        for bad_order, bad_aliases, softdeps in (
            (order[::-1], aliases, []), (order, [], []),
            (order, ["alias i2c:s2mu106 unknown"], []),
            (order, aliases, ["softdep mmprofile pre: irq_dbg"]),
        ):
            self.assertRaises(ValueError, flat_metadata, rows, bad_order, bad_aliases, softdeps)
        for invalid in (rows[:-1], rows + rows[:1]):
            self.assertRaises(ValueError, ordered, invalid)
        for deps in ([], ["unknown"], ["mtk-smi", "mtk-cmdq-drv-ext"]):
            edge("mtk-smi-dbg", deps)
            self.assertRaises(ValueError, ordered, rows)


if __name__ == "__main__":
    unittest.main()
