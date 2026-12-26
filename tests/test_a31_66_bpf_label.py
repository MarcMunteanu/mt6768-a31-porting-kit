import tempfile
import unittest
from pathlib import Path
from tools import a31_66_bpf_label as tool

SOURCE = "".join(old for old, _ in tool.EDITS)


class BpfLabelTests(unittest.TestCase):
    def test_the_change_is_off_by_default(self):
        result = tool.port(SOURCE)
        self.assertIn("static bool a31_one_bpf_label __ro_after_init;", result)
        self.assertIn("(!a31_one_bpf_label && !strcmp(", result)

    def test_unknown_source_is_rejected(self):
        for text in ("", SOURCE * 2, tool.port(SOURCE)):
            with self.assertRaises(ValueError):
                tool.port(text)

    def test_verify_needs_the_option(self):
        with tempfile.TemporaryDirectory() as directory:
            kernel = Path(directory)
            image = kernel / "arch/arm64/boot/Image"
            image.parent.mkdir(parents=True)
            (kernel / "System.map").write_text("0 d a31_one_bpf_label\n")
            image.write_bytes(tool.OPTION.encode() + b"\0")
            tool.verify(kernel)
            image.write_bytes(b"a31_one_bpf_label\0")
            with self.assertRaises(ValueError):
                tool.verify(kernel)


if __name__ == "__main__":
    unittest.main()
