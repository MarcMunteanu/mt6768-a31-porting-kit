#!/usr/bin/env python3
"""Make the ramdisk of an owner-supplied A31 boot image safe for a first Android test on 6.6.

The fstab files inside the ramdisk change:
- every ext4 partition on the eMMC is mounted read-only, without journal replay, check or formatting
- /data becomes an ext4 file system of its own; the real userdata file system is not mounted at all
One Magisk overlay script is added. It formats the RAM disk, hides the checkpoint state of the real /data and
copies the Android errors to the kernel log, the only log that survives the restart. 6.6 has no modem driver yet, so the
script also hides the radio HAL from Android and stops the services that would retry for ever.
The kernel write block (a31_66_storage_guard.py) stays the real protection. This lets Android get
further with that block on.
"""
import argparse
import gzip
import struct
from pathlib import Path
if __package__:
    from .a31_66_repack_boot import parse_boot_v2
    from .a31_66_rtc_dedup import check
else:
    from a31_66_repack_boot import parse_boot_v2
    from a31_66_rtc_dedup import check

BLOCK = "/by-name/"
# Android uses zram0 for swap. zram1 has the same SELinux label as an ordinary RAM disk. "discard" gives the
# memory of deleted files back.
DISK = "zram1"
# /data is always the device "a31data". a31_data.sh puts it on the reserved part of the storage (mmc_block.a31_window) if there is
# one with the right label, and on an empty zram1 otherwise. fs_mgr must never format it.
MAPPED = "a31data"
DATA = "/dev/block/mapper/" + MAPPED + " /data ext4 noatime,nosuid,nodev wait,latemount"
LABEL = "a31data66"
SETUP_NAME = b"overlay.d/sbin/a31_data.sh"
# The storage is never formatted here: a wrong window must not destroy anything. If a part was added at the end of the window, the
# file system (blocks of 4096 bytes) grows once. The first MiB of the added part is cleared: with the whole partition in the window
# that is the head of the old f2fs, which TWRP would otherwise still mount and write to. "-f" because the clock may be wrong here. With a shorter window e2fsck refuses it (result 8), and /data stays in memory. All other partitions are set read-only, too; the
# kernel refuses writes to them anyway.
SETUP = """#!/system/bin/sh
exec > /dev/kmsg 2>&1
D=/dev/block/mmcblk0p52
for p in /dev/block/mmcblk0p*; do [ $p = $D ] || blockdev --setro $p; done
W=$(cat /sys/module/mmc_block/parameters/a31_window)
P=$(cat /sys/class/block/mmcblk0p52/start)
E=$((P + $(cat /sys/class/block/mmcblk0p52/size)))
T= ; at=0
for w in $(echo $W | tr , ' '); do
  s=${w%+*}; n=${w#*+}
  [ $s -ge $P ] && [ $((s + n)) -le $E ] || { echo "A31 data: window $w is outside userdata"; T= ; break; }
  T="$T linear $at $n $D $((s - P))"; at=$((at + n))
done
if [ -n "$T" ] && dmctl create @MAPPED@ $T; then
  V=$(dmctl getpath @MAPPED@)
  if [ "$(dd if=$V bs=1 skip=1144 count=16 2>/dev/null | tr -d '\\0')" = @LABEL@ ]; then
    e2fsck -y $V; r=$?
    if [ $r -lt 4 ]; then
      b=$(dd if=$V bs=1 skip=1028 count=4 2>/dev/null | od -An -tu4 | tr -d ' ')
      if [ $b -lt $((at / 8)) ]; then
        e2fsck -fy $V; r=$?
        if [ $r -lt 4 ]; then
          dd if=/dev/zero of=$V bs=4096 seek=$b count=256 conv=notrunc,fsync
          resize2fs -f $V; echo "A31 data: grown from $b blocks, result $?"
          e2fsck -fy $V; r=$?
        fi
      fi
    fi
    if [ $r -lt 4 ]; then echo "A31 data: storage, $at sectors, check $r"; exit 0; fi
  fi
  echo "A31 data: the reserved storage is not usable"
  dmctl delete @MAPPED@
fi
echo lz4 > /sys/block/@DISK@/comp_algorithm; echo 2G > /sys/block/@DISK@/disksize
mke2fs -F -t ext4 -b 4096 -e continue /dev/block/@DISK@
dmctl create @MAPPED@ linear 0 $(cat /sys/block/@DISK@/size) /dev/block/@DISK@ 0
echo "A31 data: memory"
""".replace("@MAPPED@", MAPPED).replace("@LABEL@", LABEL).replace("@DISK@", DISK).encode()
RC_NAME = b"overlay.d/a31_66_test.rc"
# The kernel restarts the phone when this script is silent (a31_66_diag_restart.py). It writes only after an answer of the system
# server, for which it has to start programs and use binder. In CT-054 the kernel lived and Android could not start a program.
# The first 600 s are for the boot. init starts the script again if it ends.
BEAT_NAME = b"overlay.d/sbin/a31_beat.sh"
BEAT = b"""#!/system/bin/sh
P=/sys/module/a31_diag_restart/parameters
while :; do
  ok=0
  if timeout 20 dumpsys -t 15 power | grep -q mWakefulness=; then
    echo 300 > $P/heartbeat && ok=1
  fi
  echo "A31 beat ok=$ok up=$(cut -d. -f1 /proc/uptime) $(dumpsys -t 15 power | grep -m1 mWakefulness=)" \
    "$(grep -E '^(MemAvailable|SwapFree):' /proc/meminfo | tr -s ' \n' ' ')" \
    "bat=$(cat /sys/class/power_supply/battery/capacity) cpu=$(cat /sys/class/thermal/thermal_zone0/temp)" \
    "$(grep full /proc/pressure/memory)" > /dev/kmsg
  sleep 30
done
"""
# The heartbeat of the kernel restarts the phone after 600 s. With /data in RAM every start is a first start: Android prepares more
# than 279 apps before it is complete. The time is extended only while apps are being prepared and the system server never
# restarted, and not after 20 minutes. A start that hangs or crashes again and again still ends in recovery.
# The status line names the version and is repeated, because pstore may keep only the last 20 s of a start (CT-084).
WAIT_NAME = b"overlay.d/sbin/a31_wait.sh"
WAIT = b"""#!/system/bin/sh
P=/sys/module/a31_diag_restart/parameters
while [ "$(getprop sys.boot_completed)" != 1 ]; do
  up=$(cut -d. -f1 /proc/uptime)
  [ $up -lt 1200 ] || break
  n=$(getprop sys.system_server.start_count)
  b=0
  if [ "$n" = 1 ] && { pidof dex2oat64 || pidof dex2oat32; } > /dev/null; then
    echo 600 > $P/heartbeat
    b=1
  fi
  m=$(grep -c '/a31_meta/m /metadata ' /proc/self/mountinfo)
  f=$(ls /metadata/aconfig/maps 2> /dev/null | grep -c 'package.map$')
  echo "A31 status CT-085: up=$up system_server=$n preparing=$b metadata=$m flags=$f" > /dev/kmsg
  sleep 10
done
echo "A31 wait: end, complete=$(getprop sys.boot_completed) system_server=$(getprop sys.system_server.start_count)" > /dev/kmsg
"""
# /metadata is read-only on the storage, but Android needs to write there: without /metadata/aconfig it cannot read its feature
# flags, the permission RANGING stays undefined and the system server crashes (CT-083). Android gets a copy in RAM. The pending
# checkpoint of the real /data (vold) is left out. This runs in "early-init" before aconfigd.rc, and again in "post-fs-data", where
# init has changed the mount namespace. A file that cannot be copied is only reported. The copy is a plain directory of /dev, as for the
# fstab: a mount of its own may be missing in the second namespace, and then the script of image 86 would give up there (CT-085).
META_NAME = b"overlay.d/sbin/a31_meta.sh"
META = b"""#!/system/bin/sh
exec > /dev/kmsg 2>&1
umask 022
R=/dev/a31_meta
if [ ! -e $R/ready ]; then
  mkdir -p $R/m && chmod 0700 $R || exit 1
  for f in /metadata/*; do
    case $f in */vold|*/lost+found|*/'*') continue;; esac
    cp -a $f $R/m/ || echo "A31 metadata: $f is not complete"
  done
  mkdir -p $R/m/vold
  chmod 0700 $R/m/vold
  chown 0:1000 $R/m
  chmod 0771 $R/m
  : > $R/ready
fi
grep -q '/a31_meta/m /metadata ' /proc/self/mountinfo || mount -o bind $R/m /metadata || echo "A31 metadata: the copy is not mounted"
restorecon -RF /metadata
grep ' /metadata ' /proc/self/mountinfo
"""
# Which CPUs the threads of SystemUI may use, for tests. "info" only reads how the scheduler sees the CPUs.
CORES_NAME = b"overlay.d/sbin/a31_cores.sh"
CORES_MODES = ("any", "draw", "split", "info")
CORES = b"""#!/system/bin/sh
if [ "$1" = info ]; then
  O=/data/local/tmp/a31_cores.txt
  cd /sys/kernel/debug/sched || exit 1
  umask 022
  (grep -H . domains/cpu[06]/domain*/* features /dev/cpuset/cpuset.sched_load_balance /dev/cpuset/sched_load_balance
    ls /sys/kernel/debug/energy_model; grep -A12 -E "^cpu#[06]" debug) > $O 2>&1
  chcon u:object_r:shell_data_file:s0 $O
  exit 0
fi
case $1 in
  any) draw=ff; clean=ff;;
  draw) draw=c0; clean=ff;;
  split) draw=c0; clean=3f;;
  *) exit 1;;
esac
p=$(pidof com.android.systemui) || exit 1
for t in /proc/$p/task/*; do
  case $(cat $t/comm) in
    RenderThread) taskset -p $draw ${t##*/};;
    HeapTaskDaemon) taskset -p $clean ${t##*/};;
  esac
done > /dev/kmsg 2>&1
"""
# How the accelerometer and gyroscope (one chip) sit on the board. Samsung's tree says 0, but with it left and right and front and
# back are swapped on the SM-A315G. The sensor hub knows eight positions, and the shell chooses one.
#   "apply" takes the number in /data/local/tmp/a31_axis, in every boot; without the file nothing changes
#   "scan"  writes what the accelerometer says in each position to a31_axis.txt; the phone must lie still
AXIS_NAME = b"overlay.d/sbin/a31_axis.sh"
AXIS = b"""#!/system/bin/sh
T=/data/local/tmp
S=/sys/class/sensors
cd $S/ssp_sensor || exit 1
old=$(sed -n 's/^1: //p' sensor_axis)
place() { echo 1,$1 > sensor_axis; echo 4,$1 > sensor_axis; }
case $1 in
  apply)
    n=$(head -c 1 $T/a31_axis) || exit 0
    case $n in [0-7]) place $n;; esac;;
  scan)
    umask 022
    { echo 11 > enable
      for n in 0 1 2 3 4 5 6 7 0; do
        place $n; sleep 1
        echo "$n: $(cat $S/accelerometer_sensor/raw_data) $(sleep 0.3; cat $S/accelerometer_sensor/raw_data)"
      done
      echo 10 > enable; place $old; cat sensor_axis
    } > $T/a31_axis.txt 2>&1
    chcon u:object_r:shell_data_file:s0 $T/a31_axis.txt;;
esac
"""
# The RAM disk is formatted here and not by fs_mgr: vold sends new uevents for all disks when it starts,
# and ueventd then restores a label that the SELinux domain of mke2fs may not open.
# The kernel log refuses lines of about 1000 bytes, and logcat stops at the first refused line.
# init turns "$$" into "$".
# /metadata/vold can hold a pending checkpoint of the real /data. Android must remove it after the boot and
# restarts when it cannot, so this test gets an empty directory in RAM.
#
# Without the modem modules (NO_MODEM_RC):
# - com.android.phone waits for ever for a declared radio HAL, and rild exits before it registers one. Android gets
#   a copy of the vendor manifest without radio names. This must come before hwservicemanager reads the manifest.
#   A tmpfs with context= does not mount this early (image 35), so the copy is a labelled file in /dev.
# - init restarts the modem services every 5 s; they stop after the first failure.
# - The audio HAL tries to open the modem every 10 ms and writes two log lines each time; that tag is silent.
# The rescue party must not react if a persistent app fails.
VINTF = "/vendor/etc/vintf/manifest.xml"
# Magisk puts the changed fstab over the vendor's one before SELinux has a policy, so it ends without a usable label and
# vold and nvram_daemon may not read it (image 44). This puts a labelled copy of the same file on top. nvram_daemon is not
# root, so the copy also needs the mode of the original (image 45).
# Android has two mount namespaces: init changes to the second one in post-fs-data. Magisk's mount is private, so what is
# put on top of it before that stays in the first one (image 46). It is mounted again there.
FSTAB = "/vendor/etc/fstab.mt6768"
MODEM_SERVICES = ("ril-daemon", "ril-daemon1", "cass", "SMD-daemon")
RC = b"""on early-init
    exec u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_meta.sh
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec 2> /dev/kmsg; set -x; umask 022; mkdir /dev/a31_fstab && cp @FSTAB@ /dev/a31_fstab/f && [ -s /dev/a31_fstab/f ] && chmod 0644 /dev/a31_fstab/f && /system/bin/chcon u:object_r:vendor_configs_file:s0 /dev/a31_fstab/f && /system/bin/mount -o bind /dev/a31_fstab/f @FSTAB@"
    setprop persist.sys.disable_rescue true

on early-fs
    exec u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_data.sh
    exec u:r:magisk:s0 root root -- /system/bin/mount -t tmpfs -o mode=0700,nosuid,nodev,noexec,rootcontext=u:object_r:vold_metadata_file:s0 tmpfs /metadata/vold
    start a31_66_log

on post-fs-data
    exec u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_meta.sh
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec > /dev/kmsg 2>&1; set -x; grep fstab /proc/self/mountinfo; /system/bin/mount -o bind /dev/a31_fstab/f @FSTAB@; grep fstab /proc/self/mountinfo; ls -lZ @FSTAB@"

on zygote-start
    exec_background u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_wait.sh

service a31_66_log /system/bin/sh -c "set -f; /system/bin/logcat -v brief -b main,system,crash *:E 2>&1 | while read -r l; do echo $${l:0:900}; done > /dev/kmsg"
    user root
    seclabel u:r:magisk:s0
    disabled

service a31_66_crash /system/bin/sh -c "set -f; /system/bin/logcat -v brief -b crash 2>&1 | while read -r l; do echo $${l:0:900}; done > /dev/kmsg"
    user root
    seclabel u:r:magisk:s0
    disabled

on property:sys.boot_completed=1
    start a31_beat
    stop a31_66_log
    start a31_66_crash

on property:debug.a31.log=1
    start a31_66_log

service a31_beat /system/bin/sh ${MAGISKTMP}/a31_beat.sh
    user root
    seclabel u:r:magisk:s0
    disabled
""".replace(b"@FSTAB@", FSTAB.encode())
# Copying every error costs about 7 % of one CPU in the first minutes (image 77), so after the boot only crashes are copied.
#   setprop debug.a31.log 1    copies all errors again
# Settings of the system for speed. The shell may only read a few of them.
#   setprop debug.a31.info 1   writes them to /data/local/tmp/a31_info.txt
#   setprop debug.a31.boost N    least CPU speed for the open app (cpuctl top-app), one of BOOSTS in %
#   setprop debug.a31.uiboost N  the same for the group of the notification shade and SurfaceFlinger (cpuctl foreground)
#   setprop debug.a31.cores M    a31_cores.sh: "draw" keeps SystemUI's drawing thread on the large CPUs, "split" also its garbage
#                                collector on the small ones, "any" = as at the start, "info" writes /data/local/tmp/a31_cores.txt
# sched_energy_aware and sched_util_clamp_min_rt_default changed nothing for the shade (image 83).
# A small CPU has 420 of 1024 of the speed of a large one, so only values above 41 % move a task to a large CPU.
# init expands the arguments of exec twice, so the choices are written out without a shell variable (image 80).
# Nothing is changed at boot unless the shell left a file: the lines "app=N" and "ui=N" in /data/local/tmp/a31_boost.
INFO = " ".join(("/dev/cpuctl/*/cpu.uclamp.*", "/dev/cpuset/*/cpus", "/sys/block/mmcblk0/queue/*", "/sys/block/dm-0/queue/read_ahead_kb",
                 "/sys/block/zram0/comp_algorithm", "/sys/block/zram0/disksize", "/sys/block/zram0/mm_stat",
                 "/sys/kernel/mm/lru_gen/*", "/sys/kernel/mm/transparent_hugepage/enabled", "/proc/swaps",
                 "/proc/sys/kernel/sched_energy_aware", "/proc/sys/kernel/sched_util_clamp_m*", *("/proc/sys/vm/" + name for name in ("swappiness", "page-cluster", "watermark_scale_factor", "min_free_kbytes",
                                                       "vfs_cache_pressure", "dirty_ratio", "dirty_background_ratio")),
                 "/sys/devices/system/cpu/cpufreq/policy*/scaling_*", "/sys/devices/system/cpu/cpufreq/policy*/stats/time_in_state"))
BOOSTS = (0, 10, 20, 30, 40, 50, 60)
BOOST_GROUPS = {"boost": "top-app", "uiboost": "foreground"}
BOOST_FILE = "/data/local/tmp/a31_boost"
SPEED_RC = ("""
on property:debug.a31.info=1
    exec_background u:r:magisk:s0 root root -- /system/bin/sh -c "umask 022; grep -sH . @INFO@ > /data/local/tmp/a31_info.txt; /system/bin/chcon u:object_r:shell_data_file:s0 /data/local/tmp/a31_info.txt; setprop debug.a31.info 0"
""".replace("@INFO@", INFO) + "".join("""
on property:debug.a31.%s=%d
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "echo %d > /dev/cpuctl/%s/cpu.uclamp.min; grep -H . /dev/cpuctl/%s/cpu.uclamp.min > /dev/kmsg"
""" % (name, value, value, group, group) for name, group in BOOST_GROUPS.items() for value in BOOSTS) + "".join("""
on property:debug.a31.cores=%s
    exec u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_cores.sh %s
""" % (mode, mode) for mode in CORES_MODES) + """
on property:sys.boot_completed=1
    exec_background u:r:magisk:s0 root root -- /system/bin/sh -c "@CHOICES@"
""".replace("@CHOICES@", "; ".join("grep -qsx %s=%d %s && setprop debug.a31.%s %d" % (key, value, BOOST_FILE, name, value)
                                   for key, name in (("app", "boost"), ("ui", "uiboost")) for value in BOOSTS))).encode()
RC += SPEED_RC
# 6.6 has no driver for the video block of the chip, so vpud ends at once and init starts it again every 5 s. Android uses its
# software codecs.
RC += b"""
on property:init.svc.vpud=restarting
    stop vpud
"""
# Sleep in steps ("freeze" with pm_test): the kernel wakes up by itself after 5 s. No step may run without the guard.
#   setprop debug.a31.sleep 1   stops the programs, 2 also the devices, 3 also their interrupts
SLEEP_STEPS = ("freezer", "devices", "platform")
SLEEP_RC = "".join("""
on property:debug.a31.sleep=%d
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec > /dev/kmsg 2>&1; echo A31 sleep test %s; cd /sys/power; echo N > /sys/module/printk/parameters/console_suspend; echo 1 > pm_print_times; echo 25 > /sys/module/a31_diag_restart/parameters/sleep_guard && echo %s > pm_test && echo freeze > state; echo A31 sleep test end; echo none > pm_test; echo 0 > pm_print_times; echo 0 > /sys/module/a31_diag_restart/parameters/sleep_guard; grep . suspend_stats/success suspend_stats/fail suspend_stats/last_failed_dev suspend_stats/last_failed_step; setprop debug.a31.sleep 0"
""" % (number, step, step) for number, step in enumerate(SLEEP_STEPS, 1)).encode()
# 4 = the real thing, ended by the alarm of the clock after 10 s. The deep CPU states need firmware work that is not done, and
# "freeze" would pick the deepest one, so they are turned off first; without that, or without an alarm, it does not sleep.
CPU_STATES = "/sys/devices/system/cpu/cpu*/cpuidle/state[1-9]/disable"
ALARM = "/sys/class/rtc/rtc0/wakealarm"
# Traffic on the USB cable and the modem may end a sleep, as on 4.14. USB is unbound during the test, and the phone goes back to
# sleep until the alarm has fired: the alarm file is empty from then on.
UDC = "/config/usb_gadget/g1/UDC"
SLEEP_RC += ("""
on property:debug.a31.sleep=4
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec > /dev/kmsg 2>&1; echo A31 sleep test alarm; cd /sys/power; echo N > /sys/module/printk/parameters/console_suspend; echo none > pm_test; echo 1 | tee @STATES@ > /dev/null; cat /sys/class/rtc/rtc0/time; echo 0 > @ALARM@; ! cat @STATES@ | grep -q 0 && echo +10 > @ALARM@ && echo 25 > /sys/module/a31_diag_restart/parameters/sleep_guard && echo > @UDC@ && for i in 1 2 3 4 5 6 7 8 9 10 11 12; do grep -q . @ALARM@ || break; echo freeze > state; cat pm_wakeup_irq; sleep 0.3; done; echo musb-hdrc > @UDC@; echo A31 sleep test end; cat /sys/class/rtc/rtc0/time; grep rtc /proc/interrupts; echo 0 > /sys/module/a31_diag_restart/parameters/sleep_guard; echo 0 > @ALARM@; echo 0 | tee @STATES@ > /dev/null; grep . suspend_stats/success suspend_stats/fail; setprop debug.a31.sleep 0"
""".replace("@STATES@", CPU_STATES).replace("@ALARM@", ALARM).replace("@UDC@", UDC)).encode()
# 5 = Android sleeps by itself: screen off, nothing keeps it awake for 20 s of running time. Only "s2idle", only with the guard, whose
# alarm ends each sleep after 20 s. Afterwards suspend is blocked again. In the background, because init must keep working.
SLEEP_RC += ("""
on property:debug.a31.sleep=5
    exec_background u:r:magisk:s0 root root -- /system/bin/sh -c "exec > /dev/kmsg 2>&1; echo A31 sleep test android; cd /sys/power; echo N > /sys/module/printk/parameters/console_suspend; echo 0 > pm_print_times; echo none > pm_test; echo s2idle > mem_sleep; echo 1 | tee @STATES@ > /dev/null; echo 25 > @DIAG@/sleep_guard; grep -qF [s2idle] mem_sleep && grep -qx 25 @DIAG@/sleep_guard && ! cat @STATES@ | grep -q 0 && input keyevent 223 && echo > @UDC@ && echo N > @DIAG@/stay_awake && sleep 10 && dumpsys power | grep _LOCK; sleep 10; echo Y > @DIAG@/stay_awake; echo musb-hdrc > @UDC@; input keyevent 224; echo A31 sleep test end; echo 0 > @DIAG@/sleep_guard; echo 0 | tee @STATES@ > /dev/null; grep rtc /proc/interrupts; grep . suspend_stats/success suspend_stats/fail; setprop debug.a31.sleep 0"
""".replace("@STATES@", CPU_STATES).replace("@UDC@", UDC).replace("@DIAG@", "/sys/module/a31_diag_restart/parameters")).encode()
RC += SLEEP_RC
NO_MODEM_RC = b"""
on early-init
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec 2> /dev/kmsg; set -x; umask 022; mkdir /dev/a31_vintf && /system/bin/sed s/hardware.radio/hardware.noradio/ @VINTF@ > /dev/a31_vintf/m && [ -s /dev/a31_vintf/m ] && /system/bin/chcon u:object_r:vendor_configs_file:s0 /dev/a31_vintf/m && /system/bin/mount -o bind /dev/a31_vintf/m @VINTF@"
    setprop log.tag.SpeechMessengerNormal S
""".replace(b"@VINTF@", VINTF.encode())
NO_MODEM_RC += "".join("\non property:init.svc.%s=restarting\n    stop %s\n" % (name, name) for name in MODEM_SERVICES).encode()
# Optional Wi-Fi modules, loaded during the boot since they passed the manual test (image 39). After a crash the phone
# goes to recovery (a31_diag_restart.to_recovery), so it does not repeat.
# "post-fs" comes before "boot", where init.wmt_drv.rc loads wmt_drv: the new files hide the 4.14 ones by then.
# wmt_loader (class early_hal) powers the chip and init.wlan_drv.rc loads the rest.
#   setprop debug.a31.wifi 2   runs wmt_loader again
# As in 4.14, ueventd gives the firmware in /vendor/firmware to the kernel; 6.6 asks it only with force_sysfs_fallback.
#   setprop debug.a31.wifi 3   copies the kernel log to /data/local/tmp (in RAM), where adb can read it
# The new files take the names of the old ones, because the vendor's init scripts load them by name.
WIFI_DEPENDS = ("a31_conn_power", "connadp", "btif_drv", "mtk_disp_notify")
WIFI_REPLACES = {"wmt_drv": "wmt_drv", "wmt_chrdev_wifi": "wmt_chrdev_wifi", "wlan_drv_gen4m_6768": "wlan_drv_gen4m"}
WIFI_RC = b"""
on post-fs
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec 2> /dev/kmsg; set -x; umask 022; echo 1 > /proc/sys/kernel/firmware_config/force_sysfs_fallback && cd ${MAGISKTMP} && mkdir /dev/a31_wifi && cp @FILES@ /dev/a31_wifi && cd /dev/a31_wifi && /system/bin/chcon u:object_r:vendor_file:s0 *.ko && @BIND@ && @LOAD@"

on property:debug.a31.wifi=2
    start wmt_loader

on property:debug.a31.wifi=3
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "umask 022; dmesg > /data/local/tmp/a31_dmesg.txt; /system/bin/chcon u:object_r:shell_data_file:s0 /data/local/tmp/a31_dmesg.txt; setprop debug.a31.wifi 0"
""".replace(b"@FILES@", " ".join(name + ".ko" for name in (*WIFI_DEPENDS, *WIFI_REPLACES)).encode()).replace(
    b"@BIND@", " && ".join("/system/bin/mount -o bind /dev/a31_wifi/%s.ko /vendor/lib/modules/%s.ko" % pair
                           for pair in WIFI_REPLACES.items()).encode()).replace(
    b"@LOAD@", " && ".join("/system/bin/insmod %s.ko" % name for name in WIFI_DEPENDS).encode())
# Optional Bluetooth module on top of the Wi-Fi ones. init.bt_drv.rc loads it by name after wmt_loader ("post-fs" is earlier). Without
# /dev/stpbt the Bluetooth service crashes and starts again every 3 s as soon as an app asks for it.
BT_MODULE = "bt_drv_connac1x"
BT_RC = b"""
on post-fs
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec 2> /dev/kmsg; set -x; umask 022; mkdir /dev/a31_bt && cp ${MAGISKTMP}/@NAME@.ko /dev/a31_bt && /system/bin/chcon u:object_r:vendor_file:s0 /dev/a31_bt/@NAME@.ko && /system/bin/mount -o bind /dev/a31_bt/@NAME@.ko /vendor/lib/modules/@NAME@.ko"
""".replace(b"@NAME@", BT_MODULE.encode())
# Optional modem modules, loaded during the boot since the modem stays alive (images 59 and 60). The vendor's services
# ccci_mdinit and ccci_rpcd (class core) then find the driver and start the modem, and rild (class main) finds the modem.
# Do not hold a log port (/dev/ccci_ccb_dhl) open here: before the start the driver waits 42 s for it to close (image 48).
#   setprop debug.a31.modem 3   copies the driver's own logs to /data/local/tmp (in RAM); private, never publish them
# The modem writes to its files (calibration, IMEI). It gets copies, so the real ones cannot change even without the
# kernel write block. If a copy fails, nothing is loaded. The copies are made in "post-fs", because nvram_daemon (class
# core) prepares these files, and ccci_mdinit waits until it says that they are ready.
# init expands the arguments of exec twice, so the commands use no shell variables ("$$" is not enough, image 41).
MODEM_MODULES = ("a31_ccci_compat", "rps_perf", "ccci_util_lib", "ccmni", "ccci_auxadc", "ccci_md_all", "ccci_ccif", "ccci_cldma")
# /efs (sec_efs) holds the region code of the telephony service. Android mounts it only for writing, which the write block
# refuses. It gets a copy in RAM too, already in "fs".
READ_ONLY = "ro,noatime,nosuid,nodev,noload"
EFS = "/dev/block/platform/bootdevice/by-name/sec_efs"
RADIO_DATA = ("nvdata", "nvcfg", "protect_f", "protect_s")
MODEM_RC = b"""
on fs
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec 2> /dev/kmsg; set -x; umask 022; mkdir /dev/a31_efs /dev/a31_efs_ro && /system/bin/mount -t tmpfs -o mode=0755,nosuid,nodev,noexec tmpfs /dev/a31_efs && /system/bin/mount -t ext4 -o @EFS_OPTIONS@ @EFS@ /dev/a31_efs_ro && /system/bin/cp -a /dev/a31_efs_ro /dev/a31_efs/efs && /system/bin/umount /dev/a31_efs_ro && /system/bin/mount -o bind /dev/a31_efs/efs /efs && /system/bin/restorecon -RF /efs"

on post-fs
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec 2> /dev/kmsg; set -x; umask 022; mkdir /dev/a31_nv && /system/bin/mount -t tmpfs -o mode=0755,nosuid,nodev,noexec tmpfs /dev/a31_nv && @COPY@ && : > /dev/a31_nv/ready"
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec 2> /dev/kmsg; set -x; [ -e /dev/a31_nv/ready ] && cd ${MAGISKTMP} && @LOAD@"

on property:debug.a31.modem=3
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "umask 022; cat /sys/module/a31_ccci_compat/parameters/spm /sys/module/a31_ccci_compat/parameters/rails > /dev/kmsg; cd /data/local/tmp; timeout 4 cat /proc/ccci_dump > a31_ccci_dump.txt; timeout 4 cat /proc/ccci_log > a31_ccci_log.txt; /system/bin/chcon u:object_r:shell_data_file:s0 a31_ccci_dump.txt a31_ccci_log.txt; setprop debug.a31.modem 0"
""".replace(b"@LOAD@", " && ".join("/system/bin/insmod %s.ko" % name for name in MODEM_MODULES).encode()).replace(b"@EFS@", EFS.encode()).replace(b"@EFS_OPTIONS@", READ_ONLY.encode()).replace(
    b"@COPY@", " && ".join("/system/bin/cp -a /mnt/vendor/%s /dev/a31_nv/%s && /system/bin/mount -o bind /dev/a31_nv/%s /mnt/vendor/%s"
                           " && /system/bin/restorecon -RF /mnt/vendor/%s" % ((name,) * 5) for name in RADIO_DATA).encode())
# Optional sound modules, loaded during the boot since they passed the manual test (image 52): the audio service looks for
# the card only once, when it starts ("early-boot"). A failure here only leaves the phone without sound.
#   setprop debug.a31.sound 1   writes the card, its streams and its parts to the kernel log
SOUND_MODULES = ("a31_snd_devices", "mt635x-efuse", "mt635x-auxadc", "mtk-afe-external", "snd-soc-mtk-common", "mtk-sp-spk-amp",
                 "snd-soc-mt6358-a31", "sma1303", "snd-soc-mt6768-afe", "mt6768-mt6358")
SOUND_RC = b"""
on post-fs
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec > /dev/kmsg 2>&1; set -x; cd ${MAGISKTMP} && @LOAD@"

on property:debug.a31.sound=1
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec > /dev/kmsg 2>&1; cat /proc/asound/cards /proc/asound/pcm /sys/kernel/debug/devices_deferred /sys/kernel/debug/asoc/components; ls /dev/snd"
""".replace(b"@LOAD@", " && ".join("/system/bin/insmod %s.ko" % name for name in SOUND_MODULES).encode())
# Optional sensor modules. The vendor's init gives /sys/class/sensors to Android in "post-fs-data" (this file comes before it) and
# the sensor service looks for the sensors only once, so they must be there by then. Not proven yet, so the shell must ask:
#   touch /data/local/tmp/a31_sensors          loads them in the next boot only (the file is removed first, a crash cannot repeat)
#   touch /data/local/tmp/a31_sensors_always   loads them in every boot
#   setprop debug.a31.sensors 1                writes their state to /data/local/tmp/a31_sensors.txt
SENSOR_MODULES = ("sensor_core", "scp", "shub")
SENSORS = "/sys/class/sensors"
SENSOR_RC = b"""
on post-fs-data
    exec u:r:magisk:s0 root root -- /system/bin/sh -c "exec > /dev/kmsg 2>&1; cd /data/local/tmp && { [ -e a31_sensors_always ] || rm a31_sensors; } && sync && set -x && cd ${MAGISKTMP} && @LOAD@ && timeout 10 /system/bin/sh -c 'until [ -e @SENSORS@/accelerometer_sensor ]; do sleep 0.2; done'; ls @SENSORS@"

on property:sys.boot_completed=1
    exec_background u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_axis.sh apply

on property:debug.a31.axis=apply
    exec_background u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_axis.sh apply

on property:debug.a31.axis=scan
    exec_background u:r:magisk:s0 root root -- /system/bin/sh ${MAGISKTMP}/a31_axis.sh scan

on property:debug.a31.sensors=1
    exec_background u:r:magisk:s0 root root -- /system/bin/sh -c "umask 022; cd /data/local/tmp; { cat /sys/class/misc/scp/scp_A_status; grep SCP /proc/interrupts; ls -lZ /dev/shub_sensorhub /dev/iio:device*; ls -l @SENSORS@/ssp_sensor/; for i in 1 2 3 4 5; do cat @SENSORS@/accelerometer_sensor/raw_data; sleep 1; done; grep -H . @SENSORS@/*/name @SENSORS@/*/vendor; timeout 3 cat /dev/scp; dmesg | grep -E 'SCP|SHUB|SENSOR|scp|iio'; } > a31_sensors.txt 2>&1; /system/bin/chcon u:object_r:shell_data_file:s0 a31_sensors.txt; setprop debug.a31.sensors 0"
""".replace(b"@LOAD@", " && ".join("/system/bin/insmod %s.ko" % name for name in SENSOR_MODULES).encode()).replace(b"@SENSORS@", SENSORS.encode())
KEPT_FLAGS = ("wait", "nofail", "first_stage_mount")
MAGIC = b"070701"


def entries(data):
    """Yield (header fields, name, content) of a newc archive."""
    pos = 0
    while True:
        check(data[pos:pos + 6] == MAGIC, "ramdisk is not a newc archive")
        fields = [int(data[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        start = pos + 110
        name = data[start:start + fields[11] - 1]
        body = (start + fields[11] + 3) & ~3
        yield fields, name, data[body:body + fields[6]]
        if name == b"TRAILER!!!":
            return
        pos = (body + fields[6] + 3) & ~3


def pack(items):
    out = bytearray()
    for fields, name, content in items:
        fields = [*fields[:6], len(content), *fields[7:11], len(name) + 1, fields[12]]
        out += MAGIC + b"".join(b"%08x" % value for value in fields) + name + b"\0"
        out += bytes(-len(out) % 4) + content
        out += bytes(-len(out) % 4)
    return bytes(out) + bytes(-len(out) % 512)


def fstab(text):
    lines, data = [], 0
    for line in text.split("\n"):
        columns = line.split()
        if len(columns) >= 5 and not line.startswith("#") and BLOCK in columns[0]:
            source, target, kind, options, flags = columns[:5]
            if target == "/data":
                data += 1
                line = DATA
            elif kind in ("ext4", "f2fs", "erofs") and "ro" not in options.split(","):
                check(kind == "ext4", "cannot mount read-only: " + target)
                flags = ",".join(f for f in flags.split(",") if f in KEPT_FLAGS)
                line = " ".join((source, target, kind, READ_ONLY, flags or "defaults"))
        lines.append(line)
    check(data == 1, "expected one /data entry")
    return "\n".join(lines)


def unsafe_lines(ramdisk):
    """Lines that let Android format or mount the owner's data. Works on the unpacked archive."""
    return [line for line in ramdisk.split(b"\n") if BLOCK.encode() in line and not line.startswith(b"#")
            and (b"formattable" in line or b" /data " in line.replace(b"\t", b" "))]


def transform(ramdisk, modules=None, modem=None, sound=None, bluetooth=None, sensors=None):
    """modules maps the names in WIFI_DEPENDS and WIFI_REPLACES to the module files, modem, sound and sensors those in their lists."""
    modules, modem, sound, bluetooth, sensors = modules or {}, modem or {}, sound or {}, bluetooth or {}, sensors or {}
    check(not modules or set(modules) == {*WIFI_DEPENDS, *WIFI_REPLACES}, "wrong set of Wi-Fi modules")
    check(not modem or set(modem) == set(MODEM_MODULES), "wrong set of modem modules")
    check(not sound or set(sound) == set(SOUND_MODULES), "wrong set of sound modules")
    check(not bluetooth or modules and set(bluetooth) == {BT_MODULE}, "Bluetooth needs its module and the Wi-Fi modules")
    check(not sensors or set(sensors) == set(SENSOR_MODULES), "wrong set of sensor modules")
    files = {**modules, **modem, **sound, **bluetooth, **sensors}
    check(all(body.startswith(b"\x7fELF") for body in files.values()), "a module is not an ELF file")
    script = RC + (WIFI_RC if modules else b"") + (BT_RC if bluetooth else b"") + (MODEM_RC if modem else NO_MODEM_RC) + (SOUND_RC if sound else b"") + (SENSOR_RC if sensors else b"")
    added = [(RC_NAME, 0o100644, script)]
    added += [(b"overlay.d/sbin/" + name.encode() + b".ko", 0o100644, body) for name, body in files.items()]
    added += [(BEAT_NAME, 0o100750, BEAT), (CORES_NAME, 0o100750, CORES), (AXIS_NAME, 0o100750, AXIS), (WAIT_NAME, 0o100750, WAIT), (META_NAME, 0o100750, META), (SETUP_NAME, 0o100750, SETUP)]
    changed, items = 0, []
    original = list(entries(ramdisk))
    names = [name for _, name, _ in original]
    check(b"overlay.d" in names and RC_NAME not in names, "ramdisk has no Magisk overlay or is already changed")
    for fields, name, content in original:
        if name == b"TRAILER!!!":
            inode = max(f[0] for f, _, _ in original)
            items += [([inode + i, mode, 0, 0, 1] + [0] * 8, path, body) for i, (path, mode, body) in enumerate(added, 1)]
        if name.split(b"/")[-1].startswith(b"fstab."):
            content = fstab(content.decode()).encode()
            changed += 1
        items.append((fields, name, content))
    check(changed, "ramdisk has no fstab")
    result = pack(items)
    check(not unsafe_lines(result), "ramdisk can still format or mount user data")
    return result


def rebuild(boot, modules=None, modem=None, sound=None, bluetooth=None, sensors=None):
    info = parse_boot_v2(boot)
    page, start = info["page_size"], info["ramdisk_offset"]
    ramdisk = gzip.compress(transform(gzip.decompress(boot[start:start + info["ramdisk_size"]]), modules, modem, sound, bluetooth, sensors), 9, mtime=0)
    header = bytearray(boot[:page])
    struct.pack_into("<I", header, 16, len(ramdisk))
    out = bytes(header) + boot[page:start] + ramdisk + bytes(-len(ramdisk) % page) + boot[info["second_offset"]:]
    check(not any(out[len(boot):]), "boot image has no room for the new ramdisk")
    return out[:len(boot)].ljust(len(boot), b"\0")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("boot", type=Path)
    parser.add_argument("out", type=Path, help="intermediate donor for a31_66_donor_boot.py, not for flashing")
    parser.add_argument("--wifi-modules", type=Path, nargs="+", metavar="KO", help="the seven Wi-Fi modules")
    parser.add_argument("--modem-modules", type=Path, nargs="+", metavar="KO", help="the eight modem modules")
    parser.add_argument("--sound-modules", type=Path, nargs="+", metavar="KO", help="the ten sound modules")
    parser.add_argument("--bluetooth-module", type=Path, nargs=1, metavar="KO", help="the Bluetooth module")
    parser.add_argument("--sensor-modules", type=Path, nargs="+", metavar="KO", help="the three sensor modules")
    args = parser.parse_args()
    modules, modem, sound, bluetooth, sensors = ({path.stem: path.read_bytes() for path in paths or ()}
                             for paths in (args.wifi_modules, args.modem_modules, args.sound_modules, args.bluetooth_module, args.sensor_modules))
    args.out.write_bytes(rebuild(args.boot.read_bytes(), modules, modem, sound, bluetooth, sensors))


if __name__ == "__main__":
    main()
