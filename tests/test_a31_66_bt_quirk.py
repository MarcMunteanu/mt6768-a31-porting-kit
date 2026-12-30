import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from tools import a31_66_bt_quirk as quirk

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "tools/a31_66_bt.sh").read_text(encoding="utf-8")
C_TEST = r"""
#include <assert.h>
#include <string.h>
#include "a31_bt_quirk.h"
static struct a31_bt_rx rx;
static unsigned int seen, hidden;
static void feed(unsigned char *d, unsigned int n, unsigned int step)
{
	unsigned int i, k, r;
	for (i = 0; i < n; i += k) {
		k = n - i < step ? n - i : step;
		hidden += a31_bt_fix_rx(&rx, d + i, k, &r);
		if (r) seen = r;
	}
}
int main(void)
{
	unsigned int step, i;
	for (step = 1; step < 400; step++) {
		/* ACL with a payload that looks like the list, empty event, SCO, ISO, the list, a rejection, another list-like answer. */
		unsigned char s[600], o[600];
		unsigned int n = 0, list, other;
		memset(s, 0xff, sizeof(s)); memset(&rx, 0, sizeof(rx)); seen = hidden = 0;
		memcpy(s + n, "\x02\x01\x20\x2c\x01", 5); memcpy(s + n + 5, "\x04\x0e\x44\x01\x02\x10\x00", 7); n += 5 + 300;
		memcpy(s + n, "\x04\x01\x00", 3); n += 3;
		memcpy(s + n, "\x03\x01\x00\x02", 4); n += 6;
		memcpy(s + n, "\x05\x01\x00\x03\x40", 5); n += 8;
		list = n; memcpy(s + n, "\x04\x0e\x44\x01\x02\x10\x00", 7); n += 3 + 0x44;
		memcpy(s + n, "\x04\x0f\x04\x01\x01\x5a\x0c", 7); n += 7;
		other = n; memcpy(s + n, "\x04\x0e\x44\x01\x03\x10\x00", 7); n += 3 + 0x44;
		memcpy(o, s, sizeof(s));
		feed(s, n, step);
		assert(!rx.lost && rx.pos == 0 && hidden == 1 && seen == 0x0c5a);
		for (i = 0; i < n; i++)
			assert(s[i] == (i == list + 25 ? 0xf3 : o[i]));
		assert(other + 25 < n);
		/* An unknown type stops the changes. */
		s[0] = 0x77; memcpy(s + 1, o + list, 71); hidden = 0;
		feed(s, 72, step);
		assert(rx.lost && !hidden && !memcmp(s + 1, o + list, 71));
	}
	return 0;
}
"""


class BluetoothQuirkTests(unittest.TestCase):
    def test_the_driver_is_patched_once(self):
        source = quirk.STATE + quirk.OPEN + quirk.READ
        result = quirk.patch(source)
        self.assertEqual(result.count("a31_bt_fix_rx("), 1)
        self.assertLess(result.index("memset(&a31_rx"), result.index("btonflag = 1"))
        for wrong in (result, "", source + quirk.READ, source.replace(quirk.OPEN, "")):
            with self.assertRaises(ValueError):
                quirk.patch(wrong)

    def test_the_build_patches_before_it_compiles_and_checks_the_module(self):
        steps = [SCRIPT.index(x) for x in ("a31_66_bt_quirk.py", " modules 2>&1", "hid the erroneous data reporting commands")]
        self.assertEqual(steps, sorted(steps))

    @unittest.skipUnless(shutil.which("cc"), "needs a C compiler")
    def test_only_the_two_bits_change_in_pieces_of_any_size(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "t.c").write_text(C_TEST)
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-I", str(quirk.HEADER.parent),
                            "-o", folder + "/t", folder + "/t.c"], check=True)
            subprocess.run([folder + "/t"], check=True)


if __name__ == "__main__":
    unittest.main()
