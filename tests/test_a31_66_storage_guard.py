import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from tools import a31_66_donor_boot as donor
from tools import a31_66_storage_guard as tool


def source(name):
    return "".join("before\n" + anchor + "after\n" for anchor, _ in tool.FILES[name])


class StorageGuardTests(unittest.TestCase):
    def test_every_edit_goes_before_its_anchor(self):
        for name, edits in tool.FILES.items():
            result = tool.transform(source(name), edits)
            for anchor, new in edits:
                self.assertIn(new + anchor, result)

    def test_unknown_or_patched_source_is_rejected(self):
        for name, edits in tool.FILES.items():
            for text in ("", source(name) * 2, tool.transform(source(name), edits)):
                with self.subTest(name), self.assertRaises(ValueError):
                    tool.transform(text, edits)

    def test_writes_are_refused_before_the_queue_lock(self):
        result = tool.transform(source("queue.c"), tool.QUEUE)
        self.assertLess(result.index("return BLK_STS_IOERR"), result.index("spin_lock_irq"))

    def test_user_space_cannot_turn_it_off(self):
        code = tool.QUEUE[0][1]
        self.assertIn("return READ_ONCE(a31_readonly) ? -EPERM : 0;", code)
        self.assertNotIn("a31_readonly = ", code)
        self.assertEqual(code.count("WRITE_ONCE(a31_readonly, true)"), code.count("WRITE_ONCE("))

    def test_packaging_uses_the_same_option(self):
        self.assertEqual(donor.BLOCK_WRITES.decode(), tool.OPTION)
        self.assertEqual(donor.WINDOW.decode(), tool.WINDOW_OPTION)

    def test_only_plain_writes_to_the_main_area_can_pass(self):
        code = tool.QUEUE[0][1]
        self.assertIn('return req_op(req) == REQ_OP_WRITE && blk_rq_sectors(req) &&\n\t       !strcmp(req->q->disk->disk_name, "mmcblk0") &&', code)
        self.assertIn("mmc_a31_readonly(card) && !a31_write_allowed(req)", tool.QUEUE[1][1])
        self.assertIn("&a31_window_ops, NULL, 0444", code)

    @unittest.skipUnless(shutil.which("cc"), "needs a C compiler")
    def test_window(self):
        big = 2 ** 64
        cases = [("800+80", 800, 80, 1), ("800+80", 800, 8, 1), ("800+80", 872, 8, 1), ("800+80", 799, 8, 0), ("800+80", 792, 8, 0),
                 ("800+80", 873, 8, 0), ("800+80", 880, 8, 0), ("800+80", 800, 88, 0), ("800+80", 0, 8, 0), ("800+80", 800, big - 8, 0),
                 ("800+80", big - 8, 16, 0), ("800+80,1600+16", 1608, 8, 1), ("800+80,1600+16\\n", 1600, 16, 1), ("800+80,880+80", 876, 8, 0),
                 ("800+80,1600+16", 1616, 8, 0), ("", 800, 8, 0), ("800", 800, 8, 0), ("800+", 800, 8, 0), ("800+80,", 800, 8, 0),
                 ("800+80x", 800, 8, 0), ("801+80", 808, 8, 0), ("800+81", 800, 8, 0), ("0+80", 8, 8, 0), ("800+0", 800, 0, 0),
                 ("8+8,16+8,24+8,32+8", 32, 8, 1), ("8+8,16+8,24+8,32+8,40+8", 8, 8, 0)]
        calls = "".join('a31_window_parse("%s");printf("%%d\\n",a31_in_window(%dULL,%dULL));\n' % case[:3] for case in cases)
        with tempfile.TemporaryDirectory() as folder:
            source_file, program = Path(folder) / "t.c", Path(folder) / "t"
            source_file.write_text("#include <errno.h>\n#include <stdbool.h>\n#include <stdio.h>\n#include <stdlib.h>\n"
                                   "typedef unsigned long long u64;\n#define simple_strtoull strtoull\n" + tool.WINDOW + "int main(void){\n" + calls + "}\n")
            subprocess.run(["cc", "-Wall", "-Werror", str(source_file), "-o", str(program)], check=True)
            output = subprocess.run([str(program)], check=True, capture_output=True, text=True).stdout.split()
        self.assertEqual(output, [str(case[3]) for case in cases])


if __name__ == "__main__":
    unittest.main()
