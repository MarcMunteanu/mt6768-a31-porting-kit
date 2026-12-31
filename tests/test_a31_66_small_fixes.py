import tempfile
import unittest
from pathlib import Path
from tools import a31_66_small_fixes as tool


class SmallFixesTests(unittest.TestCase):
    def write(self, folder, change=lambda text: text):
        for name, (old, _) in tool.EDITS.items():
            (Path(folder) / name).parent.mkdir(parents=True)
            (Path(folder) / name).write_text(change("before\n" + old + "after\n"), encoding="utf-8", newline="\n")

    def test_each_file_changes_once(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write(folder)
            tool.configure(Path(folder))
            for name, (_, new) in tool.EDITS.items():
                self.assertEqual((Path(folder) / name).read_text(encoding="utf-8"), "before\n" + new + "after\n")
            (Path(folder) / "System.map").write_text("ffffffc080000000 b msdc_install_tracepoints.a31_installed\n")
            tool.verify(Path(folder))
            # A second run must not add a second check.
            self.assertRaises(ValueError, tool.configure, Path(folder))

    def test_other_source_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write(folder, lambda text: text.replace("GFP_NOWAIT", "GFP_KERNEL"))
            before = [(Path(folder) / name).read_bytes() for name in tool.EDITS]
            self.assertRaises(ValueError, tool.configure, Path(folder))
            self.assertEqual(before, [(Path(folder) / name).read_bytes() for name in tool.EDITS])

    def test_only_one_host_registers(self):
        _, new = tool.EDITS["drivers/mmc/host/a31-native/mtk-mmc.c"]
        self.assertIn("if (atomic_xchg(&a31_installed, 1))\n\t\treturn 0;", new)


if __name__ == "__main__":
    unittest.main()
