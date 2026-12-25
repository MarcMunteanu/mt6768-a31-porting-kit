# CT-004 Restart that preserves the Linux log

## Why CT-003 left no Linux log
expdb shows that an abnormal reset (0x6 or 0x400) is followed within seconds by a full power reset (0x800),
reported as "Cold Reset". ramoops lives in DRAM, so its contents are lost.

## Experiment on SM-A315G, 4.14 TWRP, no partition written
A unique marker was written to the kernel log, then the phone was restarted with `adb reboot recovery`.
The reset status was 0x2, no cold reset followed, and TWRP recovered 262132 bytes of console-ramoops with the marker.

## Change
- tools/a31_66_diag_restart.py adds a timer that prints the state of PID 1 and all blocked tasks, then restarts by software.
- It is off unless a31_diag_restart.restart_after is on the command line, and limited to samsung,a31.
- tools/a31_66_donor_boot.py --restart-after N also adds initcall_debug and panic=3. It rejects delays above 17 s,
  because the watchdog LK leaves running expires about 19 s after kernel entry.

## Test method
The phone restarts in a loop. Hold Volume Up and Power during one of those restarts to enter TWRP. Never use
Volume Down and Power first: that reset clears the log. Then read /sys/fs/pstore/console-ramoops.

## Not verified
The 6.6 restart path on hardware, ramoops probing at the DTB root, and whether the timer fires during the stall.
