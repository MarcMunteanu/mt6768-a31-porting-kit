# CT-032 - Block all writes to the internal storage

Needed before any Android boot test (CT-031). Works on SM-A315G when turned on from TWRP.

## Change
- `tools/a31_66_storage_guard.py` adds `mmc_block.a31_readonly` to the MMC block driver. Off by default.
- With it on, the kernel refuses writes, discards, secure erases and zeroing for every eMMC partition, and every
  raw MMC or RPMB command. Only two status reads are still allowed. SD cards are not affected.
- It can be turned on at boot (`mmc_block.a31_readonly=1`) or by root through
  `/sys/module/mmc_block/parameters/a31_readonly`. Nothing but a reboot turns it off.
- `tools/a31_66_donor_boot.py` always adds the boot option to images with an Android ramdisk and rejects a kernel
  without it. For recovery images it is optional (`--block-writes`).

## Build
98f4e0d, integration run 51973939458, success, 8 min 35 s. Configuration equal to CT-030.
Image SHA-256 `d5e00c36964a482929118e274c18191125455f716045afe9a0333828fe2b0fd5`. Only the kernel differs from the CT-030 image; the option is off at boot.

## Hardware test, 2026-12-26
Written to `boot` from 6.6 and read back equal twice. Zeros were used over an empty area of `boot`.

| Operation with the block on | Result |
|---|---|
| write | I/O error |
| discard, secure discard, zeroing | errno 5 |
| raw MMC command | errno 1 |
| turn the option off | stays on |

`boot` and `recovery` were unchanged afterwards. After a reboot the option is off again.

`adb reboot recovery` with the block on did not restart the phone: init could not write its request to `misc` and
gave up. Android would send a wipe request to TWRP the same way, so that path is blocked too.
Use a plain `adb reboot` while the block is on.

## Not tested
- The option on the kernel command line (it uses the same setter).
- An Android ramdisk.
- With the option on the command line, a new image cannot be written from 6.6. That needs the 4.14 TWRP and the buttons.

## Next
The IMEI and calibration partitions were backed up to the owner's computer with permission: efs, sec_efs, nvram,
nvdata, nvcfg, persist, protect1, protect2 and proinfo. Every copy equals the phone. They are private and not published.
Next is the first Android image with the block on. Unlocking /data still needs the Trustonic driver.
