import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from tools import a31_66_android_ramdisk as tool

B = "/dev/block/platform/bootdevice/by-name/"
FSTAB = "\n".join((
    "system /system erofs ro wait,logical,first_stage_mount",
    B + "md_udc\t/metadata\text4\tnoatime,discard,errors=panic\twait,check,formattable,first_stage_mount",
    B + "userdata /data f2fs noatime,inlinecrypt wait,check,latemount,fileencryption=aes-256-xts",
    B + "efs /mnt/vendor/efs ext4 discard,errors=panic wait,check,formattable",
    B + "keydata /keydata ext4 inlinecrypt wait,formattable,fileencryption=aes-256-xts,nofail",
    B + "prism /prism ext4 ro,barrier=1 nofail,avb,first_stage_mount",
    B + "misc /misc emmc defaults defaults", ""))


def archive(files):
    items = [([1, 0o100640, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0], name, body) for name, body in files]
    return tool.pack(items + [([0] * 13, b"TRAILER!!!", b"")])


class AndroidRamdiskTests(unittest.TestCase):
    def test_owner_partitions_are_read_only_and_data_is_in_ram(self):
        old, new = FSTAB.split("\n"), tool.fstab(FSTAB).split("\n")
        self.assertEqual(new[1], B + "md_udc /metadata ext4 " + tool.READ_ONLY + " wait,first_stage_mount")
        self.assertEqual(new[2], tool.DATA)
        self.assertEqual(new[3], B + "efs /mnt/vendor/efs ext4 " + tool.READ_ONLY + " wait")
        self.assertEqual(new[4], B + "keydata /keydata ext4 " + tool.READ_ONLY + " wait,nofail")
        for same in (0, 5, 6, 7):
            self.assertEqual(new[same], old[same])

    def test_only_fstab_files_change_and_the_script_is_added(self):
        files = [(b"overlay.d", b""), (b"init", b"abc"), (b"overlay.d/sbin/fstab.mt6768", FSTAB.encode()), (b"fstab.mt6768", FSTAB.encode())]
        result = list(tool.entries(tool.transform(archive(files))))
        self.assertEqual([name for _, name, _ in result], [name for name, _ in files] + [tool.RC_NAME, tool.BEAT_NAME, tool.CORES_NAME, tool.AXIS_NAME, tool.WAIT_NAME, tool.META_NAME, tool.SETUP_NAME, b"TRAILER!!!"])
        self.assertEqual(result[1][2], b"abc")
        self.assertEqual(result[4][2], tool.RC + tool.NO_MODEM_RC)
        for _, _, body in result[2:4]:
            self.assertEqual(body.decode(), tool.fstab(FSTAB))
        self.assertEqual(result[2][0][1], 0o100640)
        with self.assertRaisesRegex(ValueError, "already changed"):
            tool.transform(tool.transform(archive(files)))

    def test_unexpected_input_is_rejected(self):
        for text in ("", FSTAB + FSTAB, FSTAB + B + "x /x f2fs rw wait"):
            with self.assertRaises(ValueError):
                tool.fstab(text)
        with self.assertRaisesRegex(ValueError, "no fstab"):
            tool.transform(archive([(b"overlay.d", b""), (b"init", b"abc")]))
        with self.assertRaisesRegex(ValueError, "Magisk"):
            tool.transform(archive([(b"fstab.mt6768", FSTAB.encode())]))

    def test_script_formats_only_the_ram_disk_and_keeps_shell_variables(self):
        script, setup = (tool.RC + tool.NO_MODEM_RC).decode(), tool.SETUP.decode()
        disk = "/dev/block/" + tool.DISK
        self.assertNotIn("mke2fs", script)
        self.assertEqual([line.split()[-1] for line in setup.split("\n") if "mke2fs" in line], [disk])
        self.assertEqual(tool.DATA.split()[0], "/dev/block/mapper/" + tool.MAPPED)
        self.assertNotIn("formattable", tool.DATA)
        # A new zram disk has no size, so the size comes before the format.
        self.assertLess(setup.index("/sys/block/%s/disksize" % tool.DISK), setup.index("mke2fs"))
        self.assertNotIn("@", setup)
        self.assertLess(script.index("a31_data.sh"), script.index("on post-fs-data"))
        # The settings for speed are only read there.
        self.assertNotIn("zram0", script.replace(tool.SPEED_RC.decode(), ""))
        self.assertNotIn("${", script.replace("$$", "").replace("${MAGISKTMP}", ""))
        self.assertNotIn("by-name", script)

    def test_mounts_only_ram_and_the_copy_of_the_manifest(self):
        mounts = re.findall(r"bin/mount ([^;&\"\n]*)", (tool.RC + tool.NO_MODEM_RC).decode())
        self.assertEqual([(line.split()[1], line.split()[-1]) for line in mounts],
                         [("bind", tool.FSTAB), ("tmpfs", "/metadata/vold"), ("bind", tool.FSTAB), ("bind", tool.VINTF)])
        self.assertIn("chmod 0644 /dev/a31_fstab/f && /system/bin/chcon u:object_r:vendor_configs_file:s0 /dev/a31_fstab/f",
                      tool.RC.decode())

    def test_manifest_copy_declares_no_radio(self):
        line = next(line for line in tool.NO_MODEM_RC.decode().split("\n") if "bin/sed" in line)
        command = shlex.split(line)[-1]
        old, new = re.search(r"sed s/([a-z.]+)/([a-z.]+)/ " + tool.VINTF + " > ", command).groups()
        for name, changed in (("android.hardware.radio", True), ("vendor.samsung.hardware.radio.channel", True),
                              ("android.hardware.audio", False), ("vendor.mediatek.hardware.radio_x", True)):
            result = re.sub(old, new, name)
            self.assertEqual(result != name, changed)
            self.assertNotIn("hardware.radio", result)
        self.assertLess(command.index("chcon"), command.index("bind"))
        # The bind mount happens only with a complete copy, and before hwservicemanager starts.
        self.assertIn("&& [ -s /dev/a31_vintf/m ] &&", command)
        self.assertEqual(re.findall(rb"^on [a-z-]+$", tool.NO_MODEM_RC[:tool.NO_MODEM_RC.index(b"bin/sed")], re.M), [b"on early-init"])

    def test_sleep_always_ends_by_itself_and_has_a_guard(self):
        lines = [line for line in tool.SLEEP_RC.decode().split("\n") if "exec" in line]
        self.assertEqual(len(lines), 5)
        for line, step in zip(lines, tool.SLEEP_STEPS):
            command = shlex.split(line)[-1]
            self.assertIn("sleep_guard && echo %s > pm_test && echo freeze > state;" % step, command)
            # Deep sleep needs firmware work that 6.6 does not do yet.
            self.assertNotIn("mem", command)
            self.assertEqual(command.count("> state"), 1)
        self.assertNotIn("none", tool.SLEEP_STEPS)
        # The real sleep needs an alarm, the guard, and no deep CPU state.
        command = shlex.split(lines[3])[-1]
        self.assertIn("! cat %s | grep -q 0 && echo +10 > %s && echo 25 > /sys/module/a31_diag_restart/parameters/sleep_guard"
                      " && echo > %s && for" % (tool.CPU_STATES, tool.ALARM, tool.UDC), command)
        # No alarm, no sleep; and USB always comes back.
        self.assertIn("do grep -q . %s || break; echo freeze > state;" % tool.ALARM, command)
        self.assertLess(command.index("done;"), command.index("echo musb-hdrc > " + tool.UDC))
        self.assertEqual(command.count("> state"), 1)
        # Android may sleep only after every check, and it is blocked again at the end.
        android = shlex.split(lines[4])[-1]
        self.assertNotIn("$", android)
        release, block = android.index("echo N > /sys/module/a31"), android.index("echo Y > /sys/module/a31")
        for needed in ("grep -qF [s2idle] mem_sleep &&", "grep -qx 25 ", "| grep -q 0 &&"):
            self.assertLess(android.index(needed), release)
        self.assertLess(release, block)
        self.assertLess(block, android.index("echo 0 > /sys/module/a31"))
        self.assertNotIn("$", command)

    @unittest.skipUnless(shutil.which("sh"), "needs a shell")
    def test_data_goes_to_the_window_only_with_the_label(self):
        def run(window, label, check=0, blocks=100):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                text = tool.SETUP.decode().replace("exec > /dev/kmsg 2>&1", "")
                for name, value in (("/sys/module/mmc_block/parameters/a31_window", window), ("/sys/class/block/mmcblk0p52/start", "1000"),
                                    ("/sys/class/block/mmcblk0p52/size", "9000"), ("/sys/block/zram1/size", "4194304")):
                    (root / name[1:]).parent.mkdir(parents=True, exist_ok=True)
                    (root / name[1:]).write_text(value + "\n")
                (root / "dev/block").mkdir(parents=True)
                for name in ("mmcblk0p1", "mmcblk0p52"):
                    (root / "dev/block" / name).touch()
                (root / "map").write_bytes(bytes(1028) + blocks.to_bytes(4, "little") + bytes(112) + label.encode().ljust(16, b"\0"))
                for name in ("/sys/", "/dev/block/"):
                    text = text.replace(name, folder + name)
                text = text.replace("2>" + folder + "/dev/null", "2>/dev/null")
                stubs = """blockdev() { echo "blockdev $*"; }; mke2fs() { echo "mke2fs $*"; }; e2fsck() { return %d; }; resize2fs() { echo "resize2fs $*"; }
dd() { case "$*" in *of=*) echo "dd $*";; *) command dd "$@";; esac; }
dmctl() { case $1 in getpath) echo %s/map;; *) echo "dmctl $*";; esac; }
""" % (check, folder)
                done = subprocess.run(["sh", "-c", stubs + text], capture_output=True, text=True, check=True)
                self.assertEqual(done.stderr, "")
                return done.stdout.replace(folder, "").split("\n")
        good = run("2000+800,5000+1600", tool.LABEL, blocks=300)
        self.assertEqual(good, ["blockdev --setro /dev/block/mmcblk0p1", "dmctl create a31data linear 0 800 /dev/block/mmcblk0p52 1000 "
                                "linear 800 1600 /dev/block/mmcblk0p52 4000", "A31 data: storage, 2400 sectors, check 0", ""])
        memory = ["mke2fs -F -t ext4 -b 4096 -e continue /dev/block/zram1", "dmctl create a31data linear 0 4194304 /dev/block/zram1 0",
                  "A31 data: memory", ""]
        for result in (run("", ""), run("2000+800", "other"), run("2000+800", tool.LABEL, 4), run("500+800", tool.LABEL),
                       run("2000+800,9900+800", tool.LABEL)):
            self.assertEqual(result[-4:], memory)
        # 2400 sectors are 300 blocks. Only a smaller file system grows, and not after a failed check.
        grown = run("2000+800,5000+1600", tool.LABEL, blocks=100)
        self.assertEqual(grown[2:], ["dd if=/dev/zero of=/map bs=4096 seek=100 count=256 conv=notrunc,fsync", "resize2fs -f /map", "A31 data: grown from 100 blocks, result 0",
                                     "A31 data: storage, 2400 sectors, check 0", ""])
        self.assertNotIn("resize2fs", " ".join(run("2000+800,5000+1600", tool.LABEL, 4, 100)))
        self.assertNotIn("resize2fs", " ".join(run("2000+800,5000+1600", "other", 0, 100)))
        # The window may start with the first sector of the partition.
        self.assertIn("A31 data: storage, 800 sectors, check 0", run("1000+800", tool.LABEL, blocks=100))
        # Nothing stays on the storage when it is not used.
        self.assertIn("dmctl delete a31data", run("2000+800", "other"))
        self.assertFalse([line for line in run("500+800", tool.LABEL) if "mmcblk0p52" in line])

    def test_heartbeat_needs_an_answer_of_android(self):
        beat = tool.BEAT.decode()
        self.assertEqual(beat.count("/heartbeat"), 1)
        self.assertLess(beat.index("dumpsys -t 15 power | grep -q"), beat.index("echo 300 > $P/heartbeat"))
        self.assertIn("on property:sys.boot_completed=1\n    start a31_beat\n    stop a31_66_log\n    start a31_66_crash\n", tool.RC.decode())
        self.assertIn("service a31_beat /system/bin/sh ${MAGISKTMP}/a31_beat.sh\n", tool.RC.decode())
        self.assertNotIn("oneshot", tool.RC.decode())

    def test_speed_settings_are_only_read_or_set_to_fixed_values(self):
        script = tool.SPEED_RC.decode()
        commands = [shlex.split(line)[-1] for line in script.split("\n") if "exec" in line]
        self.assertEqual(len(commands), 2 + len(tool.BOOST_GROUPS) * len(tool.BOOSTS) + len(tool.CORES_MODES))
        # init expands the arguments of exec twice: a shell variable ends the command with an error (image 80).
        self.assertNotIn("$", script.replace("${MAGISKTMP}/", ""))
        self.assertEqual(re.findall(r"> (\S+)", commands[0].replace(";", " ")), ["/data/local/tmp/a31_info.txt"])
        expected = [(group, value) for group in ("top-app", "foreground") for value in tool.BOOSTS]
        for (group, value), command in zip(expected, commands[1:-1]):
            self.assertTrue(command.startswith("echo %d > /dev/cpuctl/%s/cpu.uclamp.min; " % (value, group)))
        self.assertEqual(re.findall(r"cores=(\S+)\n    exec u:r:magisk:s0 root root -- /system/bin/sh \$\{MAGISKTMP\}/a31_cores.sh (\S+)\n",
                                    script), [(mode, mode) for mode in tool.CORES_MODES])
        for name in tool.BOOST_GROUPS:
            for value in tool.BOOSTS:
                self.assertEqual(script.count("on property:debug.a31.%s=%d\n" % (name, value)), 1)
        # The file of the shell can only choose one of the fixed values, and nothing changes without it.
        self.assertEqual(commands[-1].split("; "), [
            "grep -qsx %s=%d /data/local/tmp/a31_boost && setprop debug.a31.%s %d" % (key, value, name, value)
            for key, name in (("app", "boost"), ("ui", "uiboost")) for value in tool.BOOSTS])
        self.assertNotIn(">", commands[-1])
        self.assertLessEqual(max(tool.BOOSTS), 100)

    def test_cores_script_moves_only_the_two_threads(self):
        def run(mode):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder).as_posix()
                for number, name in ((7, "ndroid.systemui"), (8, "RenderThread"), (9, "HeapTaskDaemon")):
                    (Path(folder) / "proc/7/task" / str(number)).mkdir(parents=True)
                    (Path(folder) / "proc/7/task" / str(number) / "comm").write_text(name + "\n")
                text = tool.CORES.decode().replace("/proc/", root + "/proc/").replace(" > /dev/kmsg 2>&1", "")
                stubs = 'pidof() { echo 7; }; taskset() { echo "$*"; }; '
                done = subprocess.run(["sh", "-c", stubs + text, "sh", mode], capture_output=True, text=True)
                return done.returncode, done.stdout.split("\n")[:-1]
        self.assertEqual(run("any"), (0, ["-p ff 8", "-p ff 9"]))
        self.assertEqual(run("draw"), (0, ["-p c0 8", "-p ff 9"]))
        self.assertEqual(run("split"), (0, ["-p c0 8", "-p 3f 9"]))
        self.assertEqual(run("other"), (1, []))

    def test_metadata_is_a_copy_in_ram_without_the_checkpoint(self):
        rc = tool.RC.decode()
        step = "${MAGISKTMP}/a31_meta.sh"
        self.assertLess(rc.index("on early-init"), rc.index(step))
        self.assertLess(rc.index(step), rc.index("on early-fs"))
        self.assertLess(rc.index("on post-fs-data"), rc.rindex(step))
        for word in ("remount", "by-name", "mmcblk", "rw,"):
            self.assertNotIn(word, tool.META.decode())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).as_posix()
            for name in ("apex/sessions", "vold", "lost+found"):
                (Path(folder) / "metadata" / name).mkdir(parents=True)
            (Path(folder) / "metadata/vold/checkpoint").write_text("pending")
            (Path(folder) / "metadata/apex/sessions/a").write_text("kept")
            (Path(folder) / "info").write_text("")
            (Path(folder) / "dev").mkdir()
            text = tool.META.decode().replace("exec > /dev/kmsg 2>&1", "").replace("/proc/self/mountinfo", root + "/info")
            text = text.replace("/metadata/*", root + "/metadata/*").replace("R=/dev", "R=" + root + "/dev")
            stubs = ("mount() { echo mount $* >> %s/log; case $* in *bind*) echo '1 2 0:3 /a31_meta/m /metadata rw' >> %s/info;; esac; }\n"
                     "restorecon() { echo restorecon $* >> %s/log; }\nchown() { :; }\n" % ((root,) * 3))
            for _ in range(2):
                subprocess.run(["sh", "-c", stubs + text], capture_output=True, text=True, check=True)
            # The second mount namespace: the mount is missing there, the files in /dev are not.
            (Path(folder) / "dev/a31_meta/m/aconfig").mkdir()
            (Path(folder) / "info").write_text("")
            subprocess.run(["sh", "-c", stubs + text], capture_output=True, text=True, check=True)
            self.assertTrue((Path(folder) / "dev/a31_meta/m/aconfig").is_dir())
            copy = Path(folder) / "dev/a31_meta/m"
            self.assertEqual(sorted(p.name for p in copy.iterdir()), ["aconfig", "apex", "vold"])
            self.assertEqual((copy / "apex/sessions/a").read_text(), "kept")
            self.assertEqual(list((copy / "vold").iterdir()), [])
            self.assertEqual((Path(folder) / "metadata/vold/checkpoint").read_text(), "pending")
            log = (Path(folder) / "log").read_text().split("\n")
            self.assertEqual([line.split()[:3] for line in log if line], [["mount", "-o", "bind"], ["restorecon", "-RF", "/metadata"], ["restorecon", "-RF", "/metadata"]] + [["mount", "-o", "bind"], ["restorecon", "-RF", "/metadata"]])

    def test_the_start_gets_more_time_only_while_it_works(self):
        def run(complete="0", count="1", busy=0, up=100):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder).as_posix()
                (Path(folder) / "up").write_text("%d.5 9\n" % up)
                text = tool.WAIT.decode().replace("/sys/module/a31_diag_restart/parameters", root).replace("/proc/uptime", root + "/up")
                text = text.replace("> $P/heartbeat", ">> $P/heartbeat").replace("> /dev/kmsg", ">> /dev/null")
                stubs = ("getprop() { case $1 in *boot_completed) echo %s;; *) echo %s;; esac; }\npidof() { return %d; }\n"
                         "sleep() { echo $(($(cut -d. -f1 %s/up) + 400)).5 > %s/up; }\n" % (complete, count, busy, root, root))
                subprocess.run(["sh", "-c", stubs + text], capture_output=True, text=True, check=True, timeout=30)
                beat = Path(folder) / "heartbeat"
                return beat.read_text().split() if beat.exists() else []
        self.assertEqual(run(), ["600"] * 3)
        for stopped in ({"complete": "1"}, {"count": "2"}, {"count": ""}, {"busy": 1}, {"up": 1200}):
            self.assertEqual(run(**stopped), [], stopped)

    def test_axis_script_takes_only_the_eight_positions(self):
        def run(choice, mode="apply"):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder).as_posix()
                for name in ("ssp_sensor", "accelerometer_sensor"):
                    (Path(folder) / "s" / name).mkdir(parents=True)
                (Path(folder) / "s/ssp_sensor/sensor_axis").write_text("1: 0\n4: 0\n2: 3\n")
                (Path(folder) / "s/accelerometer_sensor/raw_data").write_text("1,2,3\n")
                if choice is not None:
                    (Path(folder) / "a31_axis").write_text(choice)
                text = tool.AXIS.decode().replace("/data/local/tmp", root).replace("/sys/class/sensors", root + "/s")
                text = text.replace("> sensor_axis", ">> log")
                done = subprocess.run(["sh", "-c", "sleep() { :; }; chcon() { :; }; " + text, "sh", mode], capture_output=True, text=True)
                log = Path(folder) / "s/ssp_sensor/log"
                out = Path(folder) / "a31_axis.txt"
                return log.read_text().split() if log.exists() else [], out.read_text().split("\n") if out.exists() else []
        self.assertEqual(run("4\n")[0], ["1,4", "4,4"])
        for choice in (None, "", "9", "x", "-1"):
            self.assertEqual(run(choice)[0], [])
        log, out = run(None, "scan")
        self.assertEqual([line.split(",")[1] for line in log[::2]], list("012345670") + ["0"])
        self.assertEqual(out[:2], ["0: 1,2,3 1,2,3", "1: 1,2,3 1,2,3"])

    def test_modem_services_stop_after_the_first_failure(self):
        script = (tool.RC + tool.NO_MODEM_RC).decode()
        for name in ("ril-daemon", "ril-daemon1", "cass", "SMD-daemon"):
            self.assertIn("on property:init.svc.%s=restarting\n    stop %s\n" % (name, name), script)
        self.assertEqual(script.count("    stop "), 6)

    def test_the_video_service_stops_after_the_first_failure(self):
        self.assertEqual(tool.RC.decode().count("on property:init.svc.vpud=restarting\n    stop vpud\n"), 1)
        self.assertEqual(tool.RC.decode().count("    stop "), 2)

    def test_sensors_load_only_when_asked_and_a_crash_cannot_repeat(self):
        sensors = {name: b"\x7fELF" + name.encode() for name in tool.SENSOR_MODULES}
        files = [(b"overlay.d", b""), (b"fstab.mt6768", FSTAB.encode())]
        result = {name: body for _, name, body in tool.entries(tool.transform(archive(files), sensors=sensors))}
        for name, body in sensors.items():
            self.assertEqual(result[b"overlay.d/sbin/" + name.encode() + b".ko"], body)
        script = result[tool.RC_NAME].decode()
        self.assertTrue(script.endswith(tool.SENSOR_RC.decode()))
        load = next(line for line in tool.SENSOR_RC.decode().splitlines() if "insmod" in line)
        self.assertRegex(load, r"\[ -e a31_sensors_always \] \|\| rm a31_sensors; \} && sync && .*insmod")
        self.assertEqual(re.findall(r"insmod (\S+)\.ko", load), ["sensor_core", "scp", "shub"])
        self.assertEqual(load.count('"'), 2)
        self.assertNotIn("$", tool.SENSOR_RC.decode().replace("${MAGISKTMP}", ""))
        self.assertNotIn(b"insmod shub", tool.transform(archive(files)))
        with self.assertRaises(ValueError):
            tool.transform(archive(files), sensors={"shub": b"\x7fELF"})

    def test_bluetooth_replaces_the_vendor_module_and_needs_wifi(self):
        wifi = {name: b"\x7fELF" for name in (*tool.WIFI_DEPENDS, *tool.WIFI_REPLACES)}
        bluetooth = {tool.BT_MODULE: b"\x7fELFbt"}
        files = [(b"overlay.d", b""), (b"fstab.x", FSTAB.encode())]
        result = {name: body for _, name, body in tool.entries(tool.transform(archive(files), wifi, bluetooth=bluetooth))}
        self.assertEqual(result[b"overlay.d/sbin/bt_drv_connac1x.ko"], b"\x7fELFbt")
        self.assertEqual(result[tool.RC_NAME], tool.RC + tool.WIFI_RC + tool.BT_RC + tool.NO_MODEM_RC)
        self.assertNotIn("$", tool.BT_RC.decode().replace("${MAGISKTMP}", ""))
        self.assertEqual(re.findall(r"^on .*", tool.BT_RC.decode(), re.M), ["on post-fs"])
        command = shlex.split(next(line for line in tool.BT_RC.decode().split("\n") if "exec " in line))[-1]
        self.assertLess(command.index("chcon"), command.index("-o bind"))
        self.assertTrue(command.endswith(" /vendor/lib/modules/bt_drv_connac1x.ko"))
        self.assertNotIn("insmod", command)
        for arguments in ((None, bluetooth), (wifi, {"other": b"\x7fELF"})):
            with self.assertRaises(ValueError):
                tool.transform(archive(files), arguments[0], bluetooth=arguments[1])

    def test_wifi_modules_are_ready_before_the_vendor_loads_them(self):
        names = (*tool.WIFI_DEPENDS, *tool.WIFI_REPLACES)
        modules = {name: b"\x7fELF" + name.encode() for name in names}
        files = [(b"overlay.d", b""), (b"fstab.x", FSTAB.encode())]
        result = {name: (fields, body) for fields, name, body in tool.entries(tool.transform(archive(files), modules))}
        inodes = [fields[0] for path, (fields, _) in result.items() if path == tool.RC_NAME or path.endswith(b".ko")]
        self.assertEqual(sorted(inodes), list(range(2, 3 + len(names))))
        for name in names:
            self.assertEqual(result[b"overlay.d/sbin/%s.ko" % name.encode()][1], modules[name])
        script = result[tool.RC_NAME][1].decode()
        self.assertEqual(script, (tool.RC + tool.WIFI_RC + tool.NO_MODEM_RC).decode())
        self.assertEqual(re.findall(r"^on .*", tool.WIFI_RC.decode(), re.M),
                         ["on post-fs", "on property:debug.a31.wifi=2", "on property:debug.a31.wifi=3"])
        self.assertNotIn("insmod", tool.RC.decode())
        self.assertEqual(re.findall(r"insmod (\w+)\.ko", script), [*tool.WIFI_DEPENDS])
        command = shlex.split(next(line for line in script.split("\n") if "insmod" in line))[-1]
        self.assertLess(command.index("chcon"), command.index("-o bind"))
        self.assertLess(command.rindex("-o bind"), command.index("insmod"))
        for wrong in ({"wmt_drv": b"\x7fELF"}, {**modules, "wmt_drv": b"text"}):
            with self.assertRaises(ValueError):
                tool.transform(archive(files), wrong)

    def test_efs_is_read_once_and_used_from_ram(self):
        line = next(line for line in tool.MODEM_RC.decode().split("\n") if tool.EFS in line)
        command = shlex.split(line)[-1]
        self.assertNotIn("@", command)
        mounts = [part.split()[1:] for part in command.split(" && ") if "/mount " in part]
        self.assertEqual(mounts, [["-t", "tmpfs", "-o", "mode=0755,nosuid,nodev,noexec", "tmpfs", "/dev/a31_efs"],
                                  ["-t", "ext4", "-o", tool.READ_ONLY, tool.EFS, "/dev/a31_efs_ro"],
                                  ["-o", "bind", "/dev/a31_efs/efs", "/efs"]])
        self.assertTrue({"ro", "noload"} <= set(tool.READ_ONLY.split(",")))
        # The real partition is not mounted any more when Android gets the copy.
        self.assertLess(command.index("umount /dev/a31_efs_ro"), command.index("-o bind"))
        self.assertEqual(tool.MODEM_RC.decode().count(tool.EFS), 1)

    def test_modem_works_on_a_copy_of_the_radio_data(self):
        modules = {name: b"\x7fELF" + name.encode() for name in tool.MODEM_MODULES}
        files = [(b"overlay.d", b""), (b"fstab.x", FSTAB.encode())]
        result = {name: body for _, name, body in tool.entries(tool.transform(archive(files), modem=modules))}
        for name in tool.MODEM_MODULES:
            self.assertEqual(result[b"overlay.d/sbin/%s.ko" % name.encode()], modules[name])
        script = result[tool.RC_NAME].decode()
        self.assertEqual(script, (tool.RC + tool.MODEM_RC).decode())
        self.assertEqual(re.findall(r"^on .*", tool.MODEM_RC.decode(), re.M),
                         ["on fs", "on post-fs", "on property:debug.a31.modem=3"])
        # With a modem Android keeps its radio HAL and the modem services.
        self.assertNotIn(tool.VINTF, script)
        self.assertEqual(re.findall("    stop (.*)", script), ["a31_66_log", "vpud"])
        # The modem must never start before the copies are in place.
        self.assertLess(script.index("/dev/a31_nv/ready\"\n"), script.index("insmod"))
        load = shlex.split(next(line for line in script.split("\n") if "insmod" in line))[-1]
        self.assertEqual(re.findall(r"insmod (\S+)\.ko", load), list(tool.MODEM_MODULES))
        command = shlex.split(next(line for line in script.split("\n") if "a31_nv &&" in line))[-1]
        for path in ("nvdata", "nvcfg", "protect_f", "protect_s"):
            self.assertIn(path, command)
        # Nothing is loaded unless every copy is in place.
        self.assertTrue(command.endswith(" && : > /dev/a31_nv/ready"))
        self.assertIn("; [ -e /dev/a31_nv/ready ] && cd", load)
        for text in (command[command.index("mkdir"):], load[load.index("[ -e"):]):
            self.assertNotIn(";", text)
            self.assertNotIn("||", text)
        self.assertEqual([command.count(word) for word in ("cp -a", "-o bind", "restorecon -RF")], [4, 4, 4])
        # init expands the arguments of exec twice.
        for line in (tool.RC + tool.WIFI_RC + tool.MODEM_RC).decode().split("\n"):
            if line.lstrip().startswith("exec "):
                self.assertNotIn("$", line.replace("${MAGISKTMP}", ""))
        with self.assertRaises(ValueError):
            tool.transform(archive(files), modem={"ccmni": b"\x7fELF"})

    def test_sound_modules_load_before_the_audio_service_in_order(self):
        modules = {name: b"\x7fELF" + name.encode() for name in tool.SOUND_MODULES}
        files = [(b"overlay.d", b""), (b"fstab.x", FSTAB.encode())]
        result = {name: body for _, name, body in tool.entries(tool.transform(archive(files), sound=modules))}
        for name in tool.SOUND_MODULES:
            self.assertEqual(result[b"overlay.d/sbin/%s.ko" % name.encode()], modules[name])
        script = result[tool.RC_NAME].decode()
        self.assertEqual(script, (tool.RC + tool.NO_MODEM_RC + tool.SOUND_RC).decode())
        self.assertEqual(re.findall(r"^on .*", tool.SOUND_RC.decode(), re.M), ["on post-fs", "on property:debug.a31.sound=1"])
        self.assertEqual(re.findall(r"insmod (\S+)\.ko", script), list(tool.SOUND_MODULES))
        self.assertNotIn("$", tool.SOUND_RC.decode().replace("${MAGISKTMP}", ""))
        with self.assertRaises(ValueError):
            tool.transform(archive(files), sound={"sma1303": b"\x7fELF"})

    def test_unsafe_lines_are_found_anywhere(self):
        self.assertEqual(len(tool.unsafe_lines(FSTAB.encode())), 4)


if __name__ == "__main__":
    unittest.main()
