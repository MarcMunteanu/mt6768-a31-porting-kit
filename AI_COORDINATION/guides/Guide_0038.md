# Guide 0038 — A315F boot-v2 reproduction and VCOREFS mismatch

[Previous](Guide_0037.md)

[577731504a73370e14f206a780553f75c1cee335](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/577731504a73370e14f206a780553f75c1cee335) · [#156 (50583318861)](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50583318861) · [bundle 17349071850](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50583318861/artifacts/17349071850)

20 December 2026. Offline evidence only. No additional implementation pushes, failed or pending builds in this interval. The accepted count remains 24 after Guide 6. See Guide 37 for cumulative test and archive verification.

## Private matched build

Use an extracted and checksum-verified #156 bundle B and local SM-A315F stock boot STOCK with SHA256 af9ef4265e3d15bb0cc3ff8c0b968eeb6da0253db305e37908aa649cfba176f1. Keep payloads private.

```bash
set -eu
umask 077
for i in 1 2; do
  python3 tools/a31_66_repack_boot.py --stock-boot "$STOCK" \
    --bundle "$B" --commit 577731504a73370e14f206a780553f75c1cee335 \
    --out "offline-$i.img" --report "offline-$i.json"
done
cmp offline-1.img offline-2.img
sha256sum offline-1.img
```

Both 33554432-byte outputs matched SHA256 aa7f051cde3a5a81a77c454facf888977a372c707ab13ea4e6f9e7176c27d905. Payload round trip passed, including unchanged ramdisk and matched Image and DTB. Unsigned, no AVB footer, no modules installed and no physical boot. Reproducibility here covers repacking the same inputs.

## Firmware gate

The [locked ARM64 stock API](https://github.com/Mouhamad10/SM-A315F/blob/7094c6dc05cfe30576d0f01bf0109bcc1c369ed5/drivers/misc/mediatek/include/mt-plat/mtk_secure_api.h) uses 0xc2000226. The [stock common driver](https://github.com/Mouhamad10/SM-A315F/blob/7094c6dc05cfe30576d0f01bf0109bcc1c369ed5/drivers/misc/mediatek/base/power/spm/common/mtk_vcore_dvfs.c) initializes firmware and supplies [platform flags](https://github.com/Mouhamad10/SM-A315F/blob/7094c6dc05cfe30576d0f01bf0109bcc1c369ed5/drivers/misc/mediatek/base/power/spm/mt6768/mtk_spm_vcore_dvfs.c). [MT6768 voltage selection](https://github.com/Mouhamad10/SM-A315F/blob/7094c6dc05cfe30576d0f01bf0109bcc1c369ed5/drivers/devfreq/helio-dvfsrc-v2/helio-dvfsrc-opp-mt6768.c) includes bin-dependent values. The pinned DXB1 source is a reference distinct from the DXJ1 boot sample.

Independent read-only check of the DXJ1 decompressed kernel found the same service ID passed with commands 0 and 1 to the same SMC wrapper. In #156 vmlinux, disassemble mtk_dvfsrc_probe and mtk_dvfsrc_start_probe. Both construct 0xc2000506 (low 1286, high 49664), with commands 0 and 1. The new core expects a DRAM index in a1. These observations do not establish whether the firmware accepts another service. Do not substitute the ID, infer DRAM type or opt in via DT. Require documented service, arguments, result semantics and board-specific voltage mapping before activation.

## Remaining inputs

Obtain a matching A315F firmware interface reference or verified platform implementation. Use the [Guide 34](Guide_0034.md) sanitized FDT comparison to check firmware banks, mblocks and the unresolved ion-carveout-heap. Obtain only the matching vendor init module directives and module directory layout per [Guide 33](Guide_0033.md). Verify boot-chain requirements separately. No A315G or Android release compatibility is inferred. DO NOT FLASH.
