import re
import shlex
import unittest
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
        self.assertEqual([name for _, name, _ in result], [name for name, _ in files] + [tool.RC_NAME, b"TRAILER!!!"])
        self.assertEqual(result[1][2], b"abc")
        self.assertEqual(result[4][2], tool.RC)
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
        script = tool.RC.decode()
        disk = "/dev/block/" + tool.DISK
        self.assertEqual([line.split()[-1] for line in script.split("\n") if "mke2fs" in line], [disk])
        self.assertEqual(tool.DATA.split()[0], disk)
        # A new zram disk has no size, so the size comes before the format.
        self.assertLess(script.index("/sys/block/%s/disksize" % tool.DISK), script.index("mke2fs"))
        self.assertNotIn("zram0", script)
        self.assertNotIn("${", script.replace("$$", ""))
        self.assertNotIn("by-name", script)

    def test_mounts_only_ram_and_the_copy_of_the_manifest(self):
        mounts = re.findall(r"bin/mount ([^;&\"\n]*)", tool.RC.decode())
        self.assertEqual([(line.split()[1], line.split()[-1]) for line in mounts],
                         [("bind", tool.VINTF), ("bind", tool.FSTAB), ("tmpfs", "/metadata/vold"), ("bind", tool.FSTAB)])
        self.assertIn("chmod 0644 /dev/a31_fstab/f && /system/bin/chcon u:object_r:vendor_configs_file:s0 /dev/a31_fstab/f",
                      tool.RC.decode())

    def test_manifest_copy_declares_no_radio(self):
        line = next(line for line in tool.RC.decode().split("\n") if "bin/sed" in line)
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
        self.assertLess(tool.RC.index(b"on early-init"), tool.RC.index(b"bin/sed"))
        self.assertLess(tool.RC.index(b"bin/sed"), tool.RC.index(b"on early-fs"))

    def test_modem_services_stop_after_the_first_failure(self):
        script = tool.RC.decode()
        for name in ("ril-daemon", "ril-daemon1", "cass", "SMD-daemon"):
            self.assertIn("on property:init.svc.%s=restarting\n    stop %s\n" % (name, name), script)
        self.assertEqual(script.count("    stop "), 4)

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
        self.assertEqual(script, (tool.RC + tool.WIFI_RC).decode())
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

    def test_modem_works_on_a_copy_of_the_radio_data(self):
        modules = {name: b"\x7fELF" + name.encode() for name in tool.MODEM_MODULES}
        files = [(b"overlay.d", b""), (b"fstab.x", FSTAB.encode())]
        result = {name: body for _, name, body in tool.entries(tool.transform(archive(files), modem=modules))}
        for name in tool.MODEM_MODULES:
            self.assertEqual(result[b"overlay.d/sbin/%s.ko" % name.encode()], modules[name])
        script = result[tool.RC_NAME].decode()
        self.assertEqual(script, (tool.RC + tool.MODEM_RC).decode())
        self.assertEqual(re.findall(r"^on .*", tool.MODEM_RC.decode(), re.M),
                         ["on post-fs"] + ["on property:debug.a31.modem=%d" % step for step in (1, 4, 5, 6, 7, 2, 3)])
        plain, *tests = (shlex.split(line)[-1] for line in script.split("\n") if "insmod" in line)
        self.assertEqual(len(set(tests)), len(tool.MODEM_TESTS))
        for test, options in zip(tests, tool.MODEM_TESTS.values()):
            self.assertNotEqual(test, plain)
            self.assertEqual(test.replace("a31_ccci_compat.ko %s " % options, "a31_ccci_compat.ko "), plain)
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
        self.assertEqual(script, (tool.RC + tool.SOUND_RC).decode())
        self.assertEqual(re.findall(r"^on .*", tool.SOUND_RC.decode(), re.M), ["on post-fs", "on property:debug.a31.sound=1"])
        self.assertEqual(re.findall(r"insmod (\S+)\.ko", script), list(tool.SOUND_MODULES))
        self.assertNotIn("$", tool.SOUND_RC.decode().replace("${MAGISKTMP}", ""))
        with self.assertRaises(ValueError):
            tool.transform(archive(files), sound={"sma1303": b"\x7fELF"})

    def test_unsafe_lines_are_found_anywhere(self):
        self.assertEqual(len(tool.unsafe_lines(FSTAB.encode())), 4)


if __name__ == "__main__":
    unittest.main()
