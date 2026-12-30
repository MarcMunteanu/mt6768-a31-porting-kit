import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from tools import a31_66_diag_restart as tool


class DiagRestartTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kernel = Path(temp.name)
        (self.kernel / "kernel").mkdir()
        self.makefile = self.kernel / "kernel/Makefile"
        self.makefile.write_text("obj-y = fork.o reboot.o\n")
        self.watchdog = self.kernel / tool.WATCHDOG
        self.watchdog.parent.mkdir(parents=True)
        self.watchdog.write_text("\n}\n".join(old for old, _ in tool.WATCHDOG_EDITS))

    def test_adds_one_source_and_one_rule(self):
        tool.patch(self.kernel)
        self.assertEqual(self.makefile.read_text(), "obj-y = fork.o reboot.o\n" + tool.RULE)
        self.assertEqual((self.kernel / "kernel/a31_diag_restart.c").read_text(), tool.SOURCE)
        self.assertEqual(self.watchdog.read_text(), "\n}\n".join(new for _, new in tool.WATCHDOG_EDITS))
        with self.assertRaisesRegex(ValueError, "already added"):
            tool.patch(self.kernel)

    def test_unknown_makefile_is_rejected_unchanged(self):
        self.makefile.write_text("obj-y = fork.o\n")
        with self.assertRaisesRegex(ValueError, "unexpected kernel/Makefile"):
            tool.patch(self.kernel)
        self.assertFalse((self.kernel / "kernel/a31_diag_restart.c").exists())

    def test_unknown_watchdog_is_rejected_unchanged(self):
        self.watchdog.write_text("other\n")
        with self.assertRaisesRegex(ValueError, "mtk_wdt"):
            tool.patch(self.kernel)
        self.assertNotIn(tool.NAME, self.makefile.read_text())
        self.assertFalse((self.kernel / "kernel/a31_diag_restart.c").exists())

    def test_sleep_guard_is_off_by_default_and_faster_than_the_watchdog(self):
        self.assertIn("unsigned int a31_sleep_guard;", tool.SOURCE)
        self.assertIn("#define SLEEP_GUARD_MAX\t\t25", tool.SOURCE)
        self.assertIn("event == PM_SUSPEND_PREPARE && limit", tool.SOURCE)
        # The clock ends a guarded sleep first; the alarm exists before the notifier can use it.
        self.assertIn("#define SLEEP_ALARM_MARGIN\t5", tool.SOURCE)
        self.assertLess(tool.SOURCE.index("alarm_init(&sleep_alarm"), tool.SOURCE.index("register_pm_notifier"))
        self.assertIn("alarm_cancel(&sleep_alarm);", tool.SOURCE)
        # Without a guard the driver stops the watchdog as before.
        self.assertIn("|| watchdog_hw_running(&mtk_wdt->wdt_dev))\n\t\tmtk_wdt_stop", tool.WATCHDOG_EDITS[0][1])

    def test_android_cannot_stop_the_watchdog(self):
        self.assertIn(("\t.stop\t\t= mtk_wdt_stop,\n", ""), tool.WATCHDOG_EDITS)
        ping = tool.WATCHDOG_EDITS[3][1]
        self.assertLess(ping.index("if (a31_beat_lost())\n\t\treturn 0;"), ping.index("WDT_RST_RELOAD"))

    def test_heartbeat_cannot_be_turned_off(self):
        self.assertIn("if (seconds < BEAT_MIN || seconds > BEAT_MAX)\n\t\treturn -EINVAL;", tool.SOURCE)
        self.assertIn("#define BEAT_MIN\t60", tool.SOURCE)
        self.assertNotIn("hrtimer_cancel(&beat_timer)", tool.SOURCE)
        # The timer exists before a write can start it.
        self.assertLess(tool.SOURCE.index("beat_timer.function ="), tool.SOURCE.index("WRITE_ONCE(beat_ready, true)"))

    def test_charger_mode_starts_without_a_heartbeat(self):
        # Magisk does not load its overlay in that mode, so nothing could write the heartbeat (CT-061).
        self.assertIn("if (heartbeat && a31_charger_mode(saved_command_line)) {\n\t\tpr_info(\"charger mode, no heartbeat needed", tool.SOURCE)
        self.assertIn("\t} else if (heartbeat) {\n\t\ta31_beat(heartbeat);", tool.SOURCE)
        # A later write still starts the timer.
        self.assertLess(tool.SOURCE.index("WRITE_ONCE(beat_ready, true)"), tool.SOURCE.index("a31_charger_mode(saved_command_line)"))

    @unittest.skipUnless(shutil.which("cc"), "needs a C compiler")
    def test_only_the_whole_charger_option_counts(self):
        code = re.search(r"static bool __init a31_charger_mode\(.*?\n}\n", tool.SOURCE, re.S).group()
        source = self.kernel / "mode.c"
        source.write_text("#include <stdbool.h>\n#include <stdio.h>\n#include <string.h>\n#define __init\n" + code +
                          "int main(int c, char **v) { return c == 2 ? a31_charger_mode(v[1]) : 9; }\n")
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", str(source), "-o", str(self.kernel / "mode")], check=True)
        mode = "androidboot.mode=charger"
        for line, wanted in ((mode, 1), ("a " + mode + " b", 1), ("a=1 " + mode, 1), (mode + "x " + mode, 1), ("", 0),
                             ("androidboot.mode=normal", 0), (mode + "x", 0), ("x" + mode, 0), ("androidboot.mode=charge", 0)):
            self.assertEqual(subprocess.run([str(self.kernel / "mode"), line]).returncode, wanted, line)

    def test_is_off_by_default_and_limited_to_the_a31(self):
        self.assertIn('if (!of_machine_is_compatible("samsung,a31"))\n\t\treturn 0;', tool.SOURCE)
        self.assertIn("if (!restart_after)\n\t\treturn 0;", tool.SOURCE)

    def test_suspend_is_blocked_only_on_request(self):
        self.assertIn('if (!stay_awake || !of_machine_is_compatible("samsung,a31"))\n\t\treturn 0;', tool.SOURCE)
        self.assertLess(tool.SOURCE.index("if (!source)"), tool.SOURCE.index("__pm_stay_awake(source);"))
        # The command line sets the parameter before the source exists.
        self.assertIn("if (ret || !awake_source)\n\t\treturn ret;", tool.SOURCE)

    def test_the_wakeup_header_comes_from_device_h(self):
        # linux/pm_wakeup.h refuses to be included directly.
        self.assertIn("#include <linux/device.h>", tool.SOURCE)
        self.assertNotIn("linux/pm_wakeup.h", tool.SOURCE)

    def test_recovery_is_requested_only_on_demand_and_checked_first(self):
        self.assertIn('!(to_recovery || (cmd && !strcmp(cmd, "recovery")))', tool.SOURCE)
        self.assertLess(tool.SOURCE.index("head[RR_SIG] != RR_MAGIC"), tool.SOURCE.index("rr_linux = base"))

    def test_kernel_limits_the_delay(self):
        self.assertIn('if (restart_after > 600)', tool.SOURCE)
        self.assertIn('rcu_read_lock();', tool.SOURCE)
        self.assertIn('rcu_read_unlock();', tool.SOURCE)

    def test_verify_needs_code_parameter_and_symbol(self):
        boot = self.kernel / "arch/arm64/boot"
        boot.mkdir(parents=True)
        good = b"A31 diag: \0timed restart, system_state\0a31_diag_restart.restart_after\0a31_diag_restart.stay_awake\0a31_diag_restart.sleep_guard\0a31_diag_restart.heartbeat\0charger mode, no heartbeat\0"
        (boot / "Image").write_bytes(good)
        (self.kernel / "System.map").write_text("ffff t a31_diag_expired\nffff t a31_restart_target\nffff t a31_stay_awake_init\nffff t a31_sleep_event\nffff t a31_beat_expired\nffff T a31_beat_lost\n")
        tool.verify(self.kernel)
        (boot / "Image").write_bytes(good.replace(b"restart_after", b"x"))
        with self.assertRaisesRegex(ValueError, "parameter absent"):
            tool.verify(self.kernel)
        (boot / "Image").write_bytes(good)
        (self.kernel / "System.map").write_text("ffff t other\n")
        with self.assertRaisesRegex(ValueError, "not linked"):
            tool.verify(self.kernel)


if __name__ == "__main__":
    unittest.main()
