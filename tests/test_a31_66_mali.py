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

    def test_page_tables_leave_both_counters(self):
        new = {name: new for name, _, new, _ in tool.EDITS}["mmu/mali_kbase_mmu.c"]
        self.assertLess(new.index("kbase_trace_gpu_mem_usage_dec(kbdev, mmut->kctx, 1);"), new.index("kbase_mmu_free_pgd("))

    def test_the_power_is_fixed(self):
        text = (ROOT / "kernel/a31-6.6/gpu/a31_gpu_power.c").read_text(encoding="utf-8")
        value = {n: int(v) for n, v in re.findall(r"#define (\w+_(?:HZ|UV))\s+(\d+)", text)}
        # Samsung's table for the MT6768 (kHz: uV). 850000 uV for the memory is right up to 750000 uV.
        stock = {586000: 700000, 611000: 706250, 637000: 712500, 663000: 725000, 690000: 737500, 716000: 750000}
        self.assertEqual(stock[value["GPU_HZ"] // 1000], value["VGPU_UV"])
        self.assertEqual(value["VSRAM_UV"], 850000)
        self.assertTrue(100000 <= value["VSRAM_UV"] - value["VGPU_UV"] <= 250000)
        platform = (ROOT / "kernel/a31-6.6/gpu/mali/mali_kbase_config_platform.h").read_text(encoding="utf-8")
        self.assertEqual({int(x) for x in re.findall(r"GPU_FREQ_KHZ_M\w+ (\d+)", platform)}, {value["GPU_HZ"] // 1000})

    def test_the_gpu_never_runs_without_power(self):
        text = (ROOT / "kernel/a31-6.6/gpu/mali/mali_kbase_config_a31.c").read_text(encoding="utf-8")
        self.assertRegex(text, re.compile(r"ret < 0\)\s+panic\("))


if __name__ == "__main__":
    unittest.main()
