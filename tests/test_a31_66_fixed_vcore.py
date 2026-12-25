import unittest
from test_a31_66_stock_dtbo import fdt
from tools import a31_66_fixed_vcore as tool
from tools.a31_66_rtc_dedup import cell, parse


def tree():
    host = {"compatible": b"mediatek,mt6768-mmc\0", tool.SUPPLY: cell(14), "req-vcore": cell(700000)}
    parts, nodes = tool.BUCK.split("/")[1:], {"/": {}}
    for i in range(1, len(parts)):
        nodes["/" + "/".join(parts[:i])] = {}
    nodes[tool.BUCK] = {"regulator-always-on": b""}
    return {**nodes, tool.HOSTS[0]: dict(host), tool.HOSTS[1]: dict(host),
            "/mmdvfs": {tool.SUPPLY: cell(14)}, "/dvfsrc@10012000": {"phandle": cell(14)}}


class FixedVcoreTests(unittest.TestCase):
    def test_only_the_storage_supplies_are_removed(self):
        before = tree()
        data = fdt(before)
        result = tool.transform(data)
        after = parse(result)[1]
        self.assertEqual(len(result), len(data))
        for host in tool.HOSTS:
            self.assertEqual(before[host].pop(tool.SUPPLY), cell(14))
        self.assertEqual(after, before)
        self.assertEqual(tool.transform(result), result)

    def test_unchanged_tree_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "storage waits for DVFSRC"):
            tool.verify(tree())

    def test_unsafe_trees_are_rejected(self):
        for path, props, message in (
                (tool.BUCK, {}, "not always-on"),
                ("/dvfsrc@10012000", {tool.OPT_IN: b""}, "DVFSRC is enabled")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                tool.transform(fdt({**tree(), path: props}))
        nodes = tree()
        del nodes[tool.HOSTS[1]]
        with self.assertRaisesRegex(ValueError, "controller absent"):
            tool.transform(fdt(nodes))


if __name__ == "__main__":
    unittest.main()
