# CT-034 - Android second stage runs on 6.6

First Android test on SM-A315G, 2026-12-26, with the CT-033 image `3da6fc4a89080e08d75dd06f469a5f6d8c80ad334e763a0e965971f206bb1dcb`, written from TWRP
and read back equal. No kernel change in this step.

## Result
- Android 16 (LumiROM 8.7.0) passed the first stage, mounted system, vendor and odm from `super`, loaded its services
  and ran `init` up to `late-fs` at 13.87 s.
- It then waited. The timed restart fired at 120 s and the phone started TWRP without buttons, with the full log.
- No panic and no oops. The whole console log fits in ramoops.

## Data
- 17 partitions had the same SHA-256 before and after: efs, sec_efs, nvram, nvdata, nvcfg, persist, protect1, protect2,
  proinfo, keydata, keyrefuge, md_udc, cache, misc, dtbo, vbmeta and vbmeta_samsung.
- userdata was not mounted. It cannot be compared, because TWRP mounts it read-write at each start.
- Android did ask for a wipe: "wiping data via recovery". Writing that request to `misc` failed, so TWRP never got it.
  The risk described in CT-031 is real, and the block works. The trigger here was our RAM disk, not the encryption.

## Blockers, in order
1. `vendor/etc/init/pa_daemon_kinibi.rc` waits without limit for `vendor.sys.mobicoredaemon.enable`. `mcDriverDaemon`
   exits with status 1 because there is no Trustonic driver, and init restarts it every 5 s. The keymaster service
   never becomes available either.
2. `/data` in RAM was not formatted: `mke2fs` got "Permission denied" on `/dev/block/ram0`. SELinux is enforcing.
   Probable cause: the node lacks the userdata label. To be checked.
3. Not reached yet: zygote, SurfaceFlinger (there is no Mali driver) and the 4.14 vendor modules.

## Next
Port the Trustonic driver to 6.6. The stock kernel uses version 410 (`drivers/misc/mediatek/gud/410`, device
`trustonic,mobicore`, SPI 297). Label the RAM disk for `/data` in the test ramdisk.
