# CT-063 - No heartbeat while the phone charges switched off

Code 1c8fa35. Not run on a phone yet.

- Cause of CT-061, from the saved log: "magiskinit: Charger mode or ramdisk is recovery, abort". Magisk loads no overlay.d in charger mode, so a31_beat.sh cannot run there. A service in the overlay would not start either.
- LK adds androidboot.mode=charger to the kernel command line of that start (seen in the LK log).
- The kernel now looks for that whole option and does not start the heartbeat timer. A later write to the parameter still starts it.
- Kept in charger mode: hardware watchdog, restart after a panic or a stuck CPU, button reset, 30 % charge limit. Lost there: the restart when only user space hangs.
- A normal Android start is unchanged: the heartbeat stays required.
- Read-only check in TWRP: the reserved /data file is still one piece at 51374080+23306240, the window of image 73.
- fork CI of the joined branches (b70dda4, run 52789513063): success.

Next: package image 74 from the CI build of 1c8fa35 and let the phone charge switched off for more than 10 minutes.
