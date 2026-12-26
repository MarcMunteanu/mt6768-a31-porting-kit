import tempfile
import unittest
from pathlib import Path
from tools import a31_66_tee as tool


def source(name):
    """Smallest text with every anchor of one stock file, in the order of the real file."""
    parts = [old * count for file, old, _, count in tool.EDITS if file == name]
    blocks = [first + " old block " + after for file, first, after, _ in tool.BLOCKS if file == name]
    return "\n".join(parts + blocks)


class TeeTests(unittest.TestCase):
    def test_simple_edits_need_an_exact_match(self):
        files = {file for file, *_ in tool.EDITS} - {file for file, *_ in tool.BLOCKS}
        self.assertEqual(files, {"mcinq.h", "main.h", "main.c", "user.c", "client.c", "session.c", "mcp.c"})
        for name in files:
            result = tool.port(name, source(name))
            for file, old, new, _ in tool.EDITS:
                if file == name:
                    self.assertIn(new, result)
            for text in ("", source(name) * 2):
                with self.subTest(name), self.assertRaises(ValueError):
                    tool.port(name, text)

    def test_other_files_are_unchanged(self):
        self.assertEqual(tool.port("iwp.c", "same"), "same")

    def test_pages_shared_with_the_secure_world_are_pinned(self):
        self.assertIn("FOLL_LONGTERM", tool.PIN)
        new = "".join(text for file, _, text, _ in tool.EDITS if file == "mmu.c")
        self.assertEqual(new.count("unpin_user_page"), 3)

    def test_secure_world_gets_the_gic_number(self):
        self.assertIn("while (irq_d->parent_data)", tool.HWIRQ)

    def test_verify_needs_the_linked_driver(self):
        with tempfile.TemporaryDirectory() as directory:
            kernel = Path(directory)
            (kernel / "arch/arm64/boot").mkdir(parents=True)
            image = kernel / "arch/arm64/boot/Image"
            names = ("mobicore_probe", "tee_scheduler", "fc_init", "tee_mmu_create")
            (kernel / "System.map").write_text("".join(f"0 t {name}\n" for name in names))
            image.write_bytes(b"trustonic,mobicore\0")
            tool.verify(kernel)
            image.write_bytes(b"")
            with self.assertRaises(ValueError):
                tool.verify(kernel)
            (kernel / "System.map").write_text("")
            with self.assertRaises(ValueError):
                tool.verify(kernel)


if __name__ == "__main__":
    unittest.main()
