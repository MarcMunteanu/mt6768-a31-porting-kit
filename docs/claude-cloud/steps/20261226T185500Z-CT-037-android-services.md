# CT-037 - Android 16 services run on 6.6, display service missing

## Test on SM-A315G, image `af04432d5f5c38d73eb294ce8c23540e4e7547f8158d3e3b5c9605f7de6c1fb0` (kernel 33de3c8, script of 8589059)
- No kernel panic. The timed restart at 120 s started TWRP without buttons. 17 partitions are unchanged.
- adb answered from Android 44 s after the reboot command, about 95 s long. `uname -r` was the 6.6.144 kernel.
- zygote, surfaceflinger, audio, camera, netd, RIL and other services started. `sys.boot_completed` stayed empty.
- The log keeps only the last 11 s, so the `/data` mount itself was not seen. Android got past the stage that needs it.

## Blocker
`hwcomposer: Failed to open display device: No such file or directory`, then abort in `DispDevice::DispDevice()`.
init then restarts surfaceflinger and zygote, about every 5 s. Nothing can be drawn.

Missing kernel interfaces for the picture:
| Interface | User | State in 6.6 |
|---|---|---|
| `/dev/mtk_disp_mgr` | vendor hwcomposer | missing; the vendor image contains this path |
| `/dev/ion` | gralloc4, MediaTek ION | missing, refused at run time |
| `/dev/mali0`, `/proc/ged` | libGLES_mali r26p0-01eac0 | missing |

## Other errors, not blocking yet
`/dev/ccci_aud` (976 lines, fills the log), modem devices, Wi-Fi netlink, video codec, iptables `qbox_mangle`,
CPU frequency tables.

## Next
Port ION, the Mali r26p0 driver and the display manager interface. With adb available in Android, the next tests can
save the full log live instead of only the last 256 KB.
