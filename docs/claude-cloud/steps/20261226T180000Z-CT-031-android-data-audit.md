# CT-031 - What would Android do to the data on a first 6.6 boot?

Read-only audit on SM-A315G, 2026-12-26. Nothing was written to the phone. No kernel change.
Sources: the installed `system` and `vendor`, the 4.14 boot image of the same setup, and the CT-030 config.

## Setup on the phone
- System: LumiROM 8.7.0 (Android 16, One UI 8.5), EROFS. Vendor: stock Android 12, ext4.
- `/data`: f2fs with file encryption (`aes-256-xts:aes-256-cts:v1`, `inlinecrypt`). The keys need the TEE keymaster.
- The 4.14 boot image has an overlay fstab that turns this encryption on. The vendor fstab does not have it.

## Findings
1. **High risk: `/data` would probably be wiped.** Kernel 6.6 has no Trustonic TEE driver (no such option in the
   config, no such symbol in System.map), so the vendor keymaster cannot unlock the keys.
   `init` contains `--wipe_data`, `--prompt_and_wipe_data`, `--reason=set_policy_failed` and
   `--reason=fs_mgr_mount_all`: on such a failure it can ask recovery for a wipe. The TWRP binary contains
   the same options, so it may do it without asking. This path was read in the binaries, not tested.
2. **Serious but unlikely: calibration and IMEI partitions.** `efs`, `nvdata`, `nvcfg`, `persist`, `protect1`,
   `protect2`, `keydata`, `keyrefuge`, `metadata` and `cache` are `formattable`. `libfs_mgr.so` formats such a partition
   when it looks wiped (`is wiped and ... is formattable. Format it.`). None of the ten has an empty first
   4 KiB and all are marked clean, so this should not trigger. The loss could not be undone, so do not rely on it.
3. **Normal writes.** A read-write mount also changes journals, runs `e2fsck` and may upgrade encryption keys.
4. **Image 2 is not usable.** It has the plain Android ramdisk with all of the above enabled.
5. The 10 vendor modules are built for 4.14, so Wi-Fi, Bluetooth and GPS cannot start from them.

## Way back to Android
A backup made on 2026-12-06 has the boot image that ran this same LumiROM build (boot completed that day).
- boot SHA-256 `844c53c51fbf6c9c5bf0f2cd039d15144d99c48e2cf470434ebfada6acf7f283`, kernel 4.14.186, copied and verified.
- `dtbo`, `vbmeta`, `vbmeta_samsung` and `recovery` on the phone still match that backup.
- The system files that its overlay needs are present.
Not tested since then: `/data` may have changed after that date.

## Rules for the first Android boot
- Block every write, discard and erase to the eMMC inside the kernel, also for `misc`, so that no wipe
  request can reach TWRP. A changed fstab is not enough, because user space could still write.
- Check that block in the TWRP image first, before any Android ramdisk.
- Back up `efs`, `sec_efs`, `nvdata`, `nvcfg`, `nvram`, `persist`, `protect1` and `protect2` off the phone. They are private: never publish them.
- Have someone next to the phone: leaving a stuck Android needs the buttons.
- With writes blocked Android cannot finish booting. The goal is the log: how far it gets and what fails.

## Next
CT-032: eMMC write block, tested in TWRP. Then the Trustonic driver, which `/data` needs.
