import unittest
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


if __name__ == "__main__":
    unittest.main()
