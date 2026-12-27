import hashlib
import unittest
from pathlib import Path
from tools import a31_66_rtc_alarm as alarm

ROOT = Path(__file__).resolve().parents[1]


class RtcTests(unittest.TestCase):
    def test_the_workflow_configures_and_verifies_the_clock(self):
        text = (ROOT / ".github/workflows/a31-b-turbo-integration.yml").read_text(encoding="utf-8")
        for action in ("configure", "verify"):
            self.assertEqual(text.count('tools/a31_66_rtc.sh %s "$kernel"' % action), 1)

    def test_the_driver_is_checked_before_it_changes(self):
        script = (ROOT / "tools/a31_66_rtc.sh").read_text(encoding="utf-8")
        self.assertLess(script.index("a31_66_rtc_alarm.py\" "), script.index('cp "$work/rtc-mt6397.c"'))
        with self.assertRaisesRegex(ValueError, "unpinned"):
            alarm.run(b"other", None, None)
        self.assertNotEqual(hashlib.sha256(b"other").hexdigest(), alarm.PIN)


if __name__ == "__main__":
    unittest.main()
