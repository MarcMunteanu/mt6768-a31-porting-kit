# CT-001 Stock DTBO merge and test images (20261224T232427Z)

**Objective.** Find why the 6.6 boot image resets early on real hardware, and package a test that cannot reach Android's formatting paths.

**Base.** cbb42aa965fbaacd5c309b900fffab56fdfd7fda (B-Turbo). Stock sources: Mouhamad10/SM-A315F 7094c6dc05cfe30576d0f01bf0109bcc1c369ed5.

**Investigated.** Read-only over adb on an SM-A315G (A315GXXU5DXJ1) in TWRP: dtbo, boot and recovery partitions, /proc/last_kmsg (LK log), live reserved memory, expdb strings. Repository: DT composition steps, repack, ramoops and isolation tools.

## Root cause (offline)
- The dtbo partition has two entries (hw_rev 0-2 and 3-32) that differ only in root identity. Each has 50 external labels.
- The V3 6.6 DTB lacks five: msdc1, mt6358_snd, mt6370_pmu, mt_pmic_vsim1_ldo_reg, mt_pmic_vsim2_ldo_reg. A 4.14 image's DTB has all 50.
- libfdt rejects the complete merge when a label is missing. CI reproduces this with fdtoverlay on the tree without anchors.
- **Not proven:** that A31 LK fails in the same way. No LK log from a 6.6 boot attempt was captured.

## Changes
- ffa31c1b670f243159700398bc818742d8c4bf85: inert label anchors, contract checker, stock overlay build from GPL sources, negative control and real merge in CI.
- 5024cce: donor packager and release workflow. The commit that adds this record fixes its ramdisk detection (Android init embeds the string system/bin/recovery).

## Tests
| Run | Result | Duration |
|---|---|---|
| [DTBO contract](https://github.com/MarcMunteanu/mt6768-a31-porting-kit/actions/runs/51682330347) | success | 44 s |
| [Parallel gates](https://github.com/MarcMunteanu/mt6768-a31-porting-kit/actions/runs/51682329673) | success | 39 s |
| [Integration build](https://github.com/MarcMunteanu/mt6768-a31-porting-kit/actions/runs/51682329676) | success | 23 min 3 s, no cache |

Bundle: [claude-turbo-20261225-dtbo](https://github.com/MarcMunteanu/mt6768-a31-porting-kit/releases/tag/claude-turbo-20261225-dtbo). Image SHA256 fefdda56d6ff60fd4bd89b9005e4ab19d196363c54409b75274d4976d91a3f3b, DTB a717251350a08124b613f035e00503c97cc25879a905bb74643a2f15c48d5ab0.

Boot images contain owner-supplied ramdisks and are not published. They were packaged on the owner's PC from the CI bundle; nothing was compiled there.

## Other findings
- This SM-A315G has 4 GB (LK: two 0x80000000 ranks). Do not infer RAM size from F/G.
- In a recovery boot LK adds mblock-15-pstore at 0x4d010000/0xe0000, the same range as our static ramoops node. Duplicate ownership is real there; its effect on 6.6 is untested.
- The Image ends at 0x42510000, inside LK's first free block (0x40000000-0x4bc80000). Size is not a likely cause.
- The boot partition already held the V3 image (9751a92d...), so that image was written to this phone.
- The stock overlay adds s2mu106@3D beside our s2mu106@3d on i2c3. Expect an address conflict after a successful merge.

## Rejected
- Pointing msdc1 at /mmc@11240000: the stock overlay would replace the reviewed SD card-detect GPIO.
- Testing on the recovery partition: it holds this phone's only working system.

## Next action
Owner tests the recovery-ramdisk image on the boot partition, then collects /sys/fs/pstore and /proc/last_kmsg. Depends on the owner; nothing was flashed by the agent.
