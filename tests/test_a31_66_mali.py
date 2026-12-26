import re
import unittest
from pathlib import Path
from tools import a31_66_mali as tool

ROOT = Path(__file__).resolve().parent.parent


class MaliTests(unittest.TestCase):
    def test_edits_need_an_exact_count(self):
        self.assertTrue(tool.EDITS)
        for name, old, new, count in tool.EDITS:
            with self.subTest(name=name, old=old):
                self.assertNotEqual(old, new)
                self.assertGreater(count, 0)

    def test_the_list_of_external_images_has_no_fixed_length(self):
        edits = {name: new for name, _, new, _ in tool.EDITS}
        self.assertIn("ext_res[];", edits["mali_base_kernel.h"])
        # The size of the structure no longer includes the first element.
        self.assertNotIn("count - 1", edits["mali_kbase_softjobs.c"])

    def test_the_power_is_fixed(self):
        text = (ROOT / "kernel/a31-6.6/gpu/a31_gpu_power.c").read_text(encoding="utf-8")
        self.assertIn("700000", text)
        self.assertIn("850000", text)

    def test_the_gpu_never_runs_without_power(self):
        text = (ROOT / "kernel/a31-6.6/gpu/mali/mali_kbase_config_a31.c").read_text(encoding="utf-8")
        self.assertRegex(text, re.compile(r"ret < 0\)\s+panic\("))


if __name__ == "__main__":
    unittest.main()
