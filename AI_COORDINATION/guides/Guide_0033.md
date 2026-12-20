# Guide 0033 — SM-A315F matched private boot-v2 packaging

[Previous](Guide_0032.md) · [13cdb7b222fd5f18e182e68fd577610d0c86d934](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/13cdb7b222fd5f18e182e68fd577610d0c86d934) · [Preflight #150, 50562976639](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50562976639) · [job 156017494494](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50562976639/job/156017494494) · [bundle 17341146585](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50562976639/artifacts/17341146585)

One implementation authored and pushed this interval, one accepted for offline packaging, zero failed or pending this interval. Strict total 20/20 from the previous 19. The implementation milestone is complete. Physical testing remains blocked.

Preflight built Image and modules, passed 83 discovered tests including revision and unpinned donor rejection, six placement tests and matched input validation on the recovered archive. Local six packer tests passed. On a private copy of #149, separate one-byte mutations of Image, reserved DTB, irq-dbg.ko, modules.dep and placement JSON were all rejected.

Verified the #150 ZIP sha256:052024f25089b64dbf9e509d9e6aba38505fbab09df8e01ab2cd1457128956e9 and internal SHA256SUMS. Two independent invocations with the same extracted inputs produced identical reports and identical 33554432-byte images with SHA256 bf39b6ebaaf9b39c727daebbb39da21666f4cf7fdd0661981b39d9df2b5ac6b3. A separate parser recovered the exact raw Image, original compressed ramdisk and reserved A315F DTB at the expected header addresses. This checks packaging reproducibility with fixed inputs only.

## Reproduce privately

Use the checkout at the implementation commit, the extracted bundle directory B, and the original private A315FXXU5DXJ1 boot file STOCK. Check the archive against the external digest above before extracting. The manifest alone cannot authenticate an archive.

```sh
set -eu
(cd "$B" && sha256sum --quiet -c SHA256SUMS)
python3 tools/a31_66_repack_boot.py --stock-boot "$STOCK" \
  --bundle "$B" --commit 13cdb7b222fd5f18e182e68fd577610d0c86d934 \
  --out offline.img --report offline.json
sha256sum offline.img
```

The matched mode requires the stock hash from the [pinned evidence](../../sources/a31-6.6-first-stage-ramdisk-evidence.json). It preserves the ramdisk and checks placement hashes, module inventory and indexes. Direct raw input mode remains available for legacy offline tests. No private payload was published.

## Remaining blockers

The 11 modules are separate. The available vendor fstab lists EXT4 for /vendor and /system but does not establish init load paths, release selection or policy. Obtain matching A315F vendor init module directives and directory metadata before selecting a delivery layout. Do not install the full diagnostic set automatically. Compare firmware-adjusted RAM and mblock reservations with the ION request from Guide 0031. Boot chain acceptance and hardware operation remain untested. No A315G or Android version compatibility claim. Unsigned, DO NOT FLASH.
