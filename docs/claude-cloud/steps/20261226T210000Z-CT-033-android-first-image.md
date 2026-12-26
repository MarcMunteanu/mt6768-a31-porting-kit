# CT-033 - First Android test image and automatic return to TWRP

Built from 8074dd4. The return to TWRP works on SM-A315G. The Android image is ready and not flashed.

## Return to TWRP
LK reads the restart target from a 2 KiB SRAM record that it describes in `/chosen/ram_console` (0x10dc00, size 0x800).
Samsung's 4.14 `sec_reboot.c` writes the target there; 6.6 did not, so `reboot recovery` came back to `boot`.
- `tools/a31_66_diag_restart.py` now writes the same three values when "recovery" is requested. It accepts only this record.
- The offset 0x3f8 comes from `sec_debug.h` and matches the store instruction in the phone's 4.14 kernel.
- `a31_diag_restart.to_recovery=1` does it for every restart, also a panic or the timed one.
- The timed restart accepts up to 600 s. The old 17 s limit was for the firmware reset fixed in CT-018.

Hardware test: image `6f54feefb8b270228791f15bc353412cc19437dacb2d7161958b33140d277065` written to `boot` from 6.6 and read back equal.
`adb reboot recovery` on 6.6 started the 4.14 TWRP without buttons, and the whole 6.6 console log was still in pstore.
Evidence: [CT-033-reboot-recovery.txt](../evidence/CT-033-reboot-recovery.txt).

## Android image
SHA-256 `3da6fc4a89080e08d75dd06f469a5f6d8c80ad334e763a0e965971f206bb1dcb`. Not published: it contains the owner's ramdisk.
- Ramdisk of the 4.14 boot image that runs the installed LumiROM; OS version and patch level unchanged.
- `tools/a31_66_android_ramdisk.py` changes only its three fstab files. The eMMC partitions that were mounted
  read-write are now read-only without journal replay, check or formatting. `/data` is an empty 1 GiB ext4 RAM disk.
- Command line: write block on (CT-032), every restart to recovery, `panic=3`, timed restart after 120 s.
- `tools/a31_66_donor_boot.py` refuses an Android ramdisk that can format or mount the owner's data. The original one was refused.

## What to expect
There is no Trustonic or Mali driver, so Android will not reach the home screen. After 120 s the phone should restart
into TWRP by itself, where the kernel and Android logs can be read.

## Not tested
- The timed restart and a panic together with `to_recovery`. `reboot recovery` uses the same handler.
- Android on 6.6. If the phone does not return: Volume Down + Power until the screen goes off, then Volume Up + Power.
  That way the log is lost.

## Next
Write the Android image with the owner's permission, then read pstore from TWRP.
