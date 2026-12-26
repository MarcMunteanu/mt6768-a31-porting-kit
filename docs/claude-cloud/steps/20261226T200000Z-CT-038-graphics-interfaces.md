# CT-038 - Graphics interfaces for Android on 6.6

Status: works on SM-A315G. Android 16 draws with the Mali GPU on 6.6. The boot was still going on when the test timer ended it.

## What was added
| Interface | Source | Notes |
|---|---|---|
| `/dev/mali0` | stock kbase r25p0 (release string r26p0-01eac0), ported by `tools/a31_66_mali.py` | own supply driver `a31_gpu_power.c`: 484 MHz, vgpu 0.7 V, vsram 0.85 V, no frequency scaling |
| `/dev/ion` | own driver `kernel/a31-6.6/ion/a31_ion.c` on the DMA-BUF heaps | stock command numbers and structures, 32 and 64 bit; the IOMMU address is only an identifier |
| `/proc/ged` | own driver `a31_ged.c` | data that gralloc attaches to each image; commands about GPU speed do nothing |
| `/dev/mtk_disp_mgr`, `/dev/graphics/fb0` | own driver `kernel/a31-6.6/disp_mgr/a31_disp_mgr.c` | one layer: the GPU composes everything and the CPU copies the image to the framebuffer of the bootloader |

The structures of the display commands come from the pinned stock `disp_session.h` at build time.
The display devices exist only with `a31_disp_mgr.enable=1`. `a31_66_donor_boot.py` adds it to Android images, never to TWRP.

## Limits
- Vsync is a 60 Hz timer, not a signal of the panel.
- "Screen off" draws black; the panel stays on.
- Secure video, HDMI/virtual displays, picture quality (PQ/AAL) and hardware layers are not supported.

## Builds
- Quick compile (`a31-gfx-quick.yml`, branch `a31-6.6-gfx-quick` of the fork): 51994622183 and 51995081931 failed on
  porting errors, 51995588060 passed.
- f02d88c, run 51995945047: success, 14 min 50 s. Not used: Mali declares its list of external images with one element,
  and the bounds check of 6.6 would stop the kernel at the second one (same kind of error as in CT-035).
- bde8587, run 51997928877: success, 9 min 19 s. Fix included.

## Test on SM-A315G, image `eb080664ae83e70df5406383faa6c95d00cb17ab2c47590e0794ecb4127d7299` (bde8587), 2026-12-26
- No panic. surfaceflinger and hwcomposer ran without a restart until the timer (300 s) started TWRP.
- Mali: `Kernel DDK version r26p0-01eac0`, `GPU identified as 0x2 arch 7.4.0 r1p0`, 484 MHz at 0.7 V / 0.85 V.
- Frames of 1080x2400 are accepted by the panel path, 4 to 20 ms each including the wait for the panel. `screencap` over
  adb shows the "Powered by Android" boot picture. Nobody has confirmed the panel itself by eye.
- hwcomposer reports 11 to 12 frames per second during the boot animation. Not known yet if the animation is that slow.
- system_server started its services. `UpdatePackagesIfNeeded` took 227 s: `/data` is empty, so every app is compiled
  as on a first boot. It ended about 1 s before the timer. This was not a hang.
- 17 partitions are unchanged on the chip. The cached view of `nvcfg` differed in one byte: the 4.14 TWRP had it mounted
  and changed a flag of the ext4 journal in memory. A read through the whole disk gave the original hash, and the
  partition had no writes. Hash the partitions through mmcblk0 from now on.

## Next image, not flashed
SHA-256 `b382842a9cdeed68d897357c3e843cb1446c238e65d2c89961db48344e97239d`: the same kernel, DTB and ramdisk, only the timer is 600 s.

## Other errors, not blocking yet
`/dev/ccci_aud` is retried every 10 ms by the audio service, `/dev/wmtdetect` (Wi-Fi), RIL and modem devices.

Images with the Android ramdisk are not published. Unit tests: the new ones pass; the known failures on Windows are the same.
