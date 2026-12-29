import gzip
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from tools import a31_66_donor_boot as tool
from tools import a31_66_repack_boot as repack

RECOVERY = b"070701" + b"0" * 104 + b"system/bin/recovery\0"
DTB = b"\xd0\x0d\xfe\xed" + bytes(60)


def image(size=0x100000):
    data = bytearray(4096)
    struct.pack_into("<Q", data, 16, size)
    data[56:60] = b"ARMd"
    return bytes(data)


def android(size=0x100000):
    return image(size) + tool.TO_RECOVERY + tool.HEARTBEAT


def donor(ramdisk):
    parts = [repack.gzip_image(image()), gzip.compress(ramdisk), repack.build_dt_table(DTB)]
    header = bytearray(2048)
    header[:8] = b"ANDROID!"
    for offset, value in ((8, len(parts[0])), (12, tool.KERNEL), (16, len(parts[1])), (20, tool.RAMDISK),
                          (36, 2048), (40, 2), (1644, 1660), (1648, len(parts[2]))):
        struct.pack_into("<I", header, offset, value)
    struct.pack_into("<Q", header, 1652, tool.TAGS)
    header[64:68] = b"base"
    out = b"".join(p + bytes(-len(p) % 2048) for p in [bytes(header)] + parts)
    return out.ljust(tool.SIZE, b"\0")


@patch.object(tool, "transform", lambda dtb: dtb)
@patch.object(tool, "fix_vcore", lambda dtb: dtb)
@patch.object(tool, "check_base")
class DonorBootTests(unittest.TestCase):
    def test_round_trip_and_cmdline(self, checked):
        source = donor(RECOVERY)
        output, report = tool.build(source, image(0x200000), DTB, "recovery")
        self.assertEqual(len(output), tool.SIZE)
        self.assertEqual(report["cmdline"], "base " + tool.DIAGNOSTICS.decode() + " " + tool.NO_USER_DATA.decode())
        self.assertNotIn("ramoops", report["cmdline"])
        self.assertFalse(report["physical_boot_verified"])
        checked.assert_called_once_with(DTB)

    def test_ramdisk_kind_must_match(self, _):
        with self.assertRaisesRegex(ValueError, "not a recovery ramdisk"):
            tool.build(donor(b"init\0"), android(), DTB, "recovery")
        with self.assertRaisesRegex(ValueError, "not a boot ramdisk"):
            tool.build(donor(RECOVERY), image(), DTB, "boot")

    def test_android_ramdisk_must_be_safe_for_data(self, _):
        bad = b"init\0\n/dev/block/by-name/efs /efs ext4 rw wait,formattable\n"
        with self.assertRaisesRegex(ValueError, "can format or mount user data"):
            tool.build(donor(bad), android(), DTB, "boot")

    def test_init_string_is_not_a_recovery_entry(self, _):
        source = donor(b"init\0system/bin/recovery\0")
        self.assertEqual(tool.build(source, android(), DTB, "boot")[1]["kind"], "boot")

    def test_kernel_cannot_reach_log_regions(self, _):
        with self.assertRaisesRegex(ValueError, "overlaps"):
            tool.build(donor(b"init\0"), android(0x7000000), DTB, "boot")

    def test_partial_donor_is_rejected(self, _):
        with self.assertRaisesRegex(ValueError, "full A31"):
            tool.build(donor(b"init\0")[:-2048], image(), DTB, "boot")

    def test_packages_the_moved_dtb(self, checked):
        moved = DTB[:-1] + b"m"
        with patch.object(tool, "transform", return_value=moved):
            output, report = tool.build(donor(RECOVERY), image(), DTB, "recovery")
        self.assertIn(moved, output)
        self.assertNotEqual(report["sha256"]["dtb"], report["sha256"]["source_dtb"])
        checked.assert_called_once_with(moved)

    def test_timed_restart_needs_support_and_a_safe_delay(self, _):
        ready = image() + tool.RESTART
        command = tool.build(donor(RECOVERY), ready, DTB, "recovery", restart_after=15)[1]["cmdline"]
        self.assertTrue(command.endswith("panic=3 a31_diag_restart.restart_after=15 initcall_debug"))
        with self.assertRaisesRegex(ValueError, "lacks the diagnostic"):
            tool.build(donor(RECOVERY), image(), DTB, "recovery", restart_after=15)
        for seconds in (0, 601):
            with self.assertRaisesRegex(ValueError, "between 1 and 600"):
                tool.build(donor(RECOVERY), ready, DTB, "recovery", restart_after=seconds)


    def test_restart_cannot_be_silently_ignored(self, _):
        ready = image() + tool.RESTART
        with self.assertRaisesRegex(ValueError, "requires diagnostics"):
            tool.build(donor(RECOVERY), ready, DTB, "recovery", diagnostics=False, restart_after=15)

    def test_android_image_restarts_into_recovery_and_keeps_data_in_ram(self, _):
        ready = android() + tool.RESTART + tool.MAX_LEVEL
        command = tool.build(donor(b"init\0"), ready, DTB, "boot", restart_after=120)[1]["cmdline"].split()
        for option in ("a31_diag_restart.to_recovery=1", "a31_diag_restart.restart_after=120", "zram.num_devices=2",
                       "a31_diag_restart.heartbeat=600", "softlockup_panic=1", "a31_battery.max_level=30"):
            self.assertIn(option, command)
        self.assertEqual(command.count("panic=3"), 1)
        # Without the timer, a panic still ends in recovery.
        untimed = tool.build(donor(b"init\0"), ready, DTB, "boot")[1]["cmdline"].split()
        self.assertEqual(set(command) - set(untimed), {"a31_diag_restart.restart_after=120"})
        self.assertNotIn("initcall_debug", command)
        self.assertNotIn("a31_disp_mgr.enable=1", command)
        with self.assertRaisesRegex(ValueError, "cannot restart into recovery"):
            tool.build(donor(b"init\0"), image(), DTB, "boot")
        with self.assertRaisesRegex(ValueError, "no way out of a hang"):
            tool.build(donor(b"init\0"), image() + tool.TO_RECOVERY, DTB, "boot")

    def test_only_android_gets_the_options_for_the_stock_system(self, _):
        for ramdisk, kind, count in ((b"init\0", "boot", 1), (RECOVERY, "recovery", 0)):
            ready = android() + tool.RESTART + tool.DISPLAY + tool.BPF_LABEL + tool.STAY_AWAKE
            command = tool.build(donor(ramdisk), ready, DTB, kind)[1]["cmdline"].split()
            for option in ("a31_disp_mgr.enable=1", "selinux.a31_one_bpf_label=1", "a31_diag_restart.stay_awake=1"):
                self.assertEqual(command.count(option), count)

    def test_unused_clocks_are_kept_only_on_request(self, _):
        self.assertNotIn("clk_ignore_unused", tool.build(donor(RECOVERY), image(), DTB, "recovery")[1]["cmdline"])
        command = tool.build(donor(RECOVERY), image(), DTB, "recovery", keep_clocks=True)[1]["cmdline"]
        self.assertTrue(command.endswith(" clk_ignore_unused"))
        with self.assertRaisesRegex(ValueError, "requires diagnostics"):
            tool.build(donor(RECOVERY), image(), DTB, "recovery", diagnostics=False, keep_clocks=True)

    def test_recovery_tests_cannot_mount_user_data(self, _):
        command = tool.build(donor(RECOVERY), image(), DTB, "recovery")[1]["cmdline"]
        self.assertIn(" initcall_blacklist=init_f2fs_fs,ext4_init_fs", command)

    def test_recovery_without_diagnostics_is_rejected(self, _):
        with self.assertRaisesRegex(ValueError, "block user data filesystems"):
            tool.build(donor(RECOVERY), image(), DTB, "recovery", diagnostics=False)

    def test_unknown_filesystem_symbols_are_rejected(self, _):
        good = b"ff t init_f2fs_fs\nff t ext4_init_fs\nff t initcall_blacklist\n"
        tool.check_filesystem_initcalls(good)
        with self.assertRaisesRegex(ValueError, "ext4_init_fs"):
            tool.check_filesystem_initcalls(good.replace(b"ext4_init_fs", b"other"))

    def test_storage_writes_are_blocked_only_with_a_supporting_kernel(self, _):
        ready = android() + tool.BLOCK_WRITES
        for kind, ramdisk in (("boot", b"init\0"), ("recovery", RECOVERY)):
            command = tool.build(donor(ramdisk), ready, DTB, kind, block_writes=True)[1]["cmdline"]
            self.assertEqual(command.split().count("mmc_block.a31_readonly=1"), 1)
        with self.assertRaisesRegex(ValueError, "cannot block storage"):
            tool.build(donor(RECOVERY), image(), DTB, "recovery", block_writes=True)
        with self.assertRaisesRegex(ValueError, "requires diagnostics"):
            tool.build(donor(b"init\0"), ready, DTB, "boot", diagnostics=False, block_writes=True)

    def test_android_images_always_block_storage_writes(self, _):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "donor").write_bytes(b"")
            argv = ["x", "--kind", "boot", "--commit", "c"]
            for name in ("donor", "bundle", "out", "report"):
                argv += ["--" + name, str(path / name)]
            with patch("sys.argv", argv), patch("builtins.print"), \
                    patch.object(repack, "matched_inputs", return_value=(b"", b"", {})), \
                    patch.object(tool, "build", return_value=(b"", {})) as build:
                tool.main()
        self.assertIs(build.call_args.kwargs["block_writes"], True)

    def test_storage_window_needs_the_write_block(self, _):
        ready = android() + tool.BLOCK_WRITES + tool.WINDOW
        make = lambda **change: tool.build(donor(b"init\0"), **{**dict(image=ready, dtb=DTB, kind="boot", block_writes=True,
                                                                         window="800+80,1600+16"), **change})[1]["cmdline"].split()
        self.assertEqual(make()[-2:], ["mmc_block.a31_readonly=1", "mmc_block.a31_window=800+80,1600+16"])
        for change in (dict(block_writes=False), dict(window="800"), dict(window="800+80 init=/x"), dict(window="1+1," * 4 + "1+1"),
                       dict(image=android() + tool.BLOCK_WRITES)):
            with self.assertRaisesRegex(ValueError, "window"):
                make(**change)
        with self.assertRaisesRegex(ValueError, "window"):
            tool.build(donor(RECOVERY), ready, DTB, "recovery", block_writes=True, window="800+80")

    def test_diagnostic_options_replace_old_values(self, _):
        source = bytearray(donor(RECOVERY))
        cmd = b"base panic=99 log_buf_len=64K a31_diag_restart.restart_after=5"
        source[64:576] = cmd.ljust(512, b"\0")
        report = tool.build(bytes(source), image() + tool.RESTART, DTB, "recovery", restart_after=15)[1]
        self.assertEqual(report["cmdline"].count("panic="), 1)
        self.assertEqual(report["cmdline"].count("log_buf_len="), 1)
        self.assertEqual(report["cmdline"].count("a31_diag_restart.restart_after="), 1)
        self.assertNotIn("panic=99", report["cmdline"])


if __name__ == "__main__":
    unittest.main()
