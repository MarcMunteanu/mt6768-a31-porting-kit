# Guide 0050 — Verified A315F legacy ramoops layout and private diagnostic v4

[Previous](Guide_0049.md). [Implementation e82bc06e1c254130fdf39ffe52b0263163f6154f](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/e82bc06e1c254130fdf39ffe52b0263163f6154f), [cumulative preflight #164 / 50863947435](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50863947435) passed. One coherent implementation accepted for offline diagnostic-layout compatibility. Strict accepted total is 30 after Guide6; this batch has one authored, one accepted, zero pending implementation changes. No physical logging or boot success.

## Evidence and change

The owner supplied read-only ramoops parameters from the working 4.14.186 Atrocious V6-public0 kernel. The private capture and boot payloads remain outside the repository. Normalized geometry and pinned GPL source provenance are in sources/a31-6.6-ramoops-layout-evidence.json. A second tester reports three consecutive failed v3 boots without restoring the old boot. The supplied console still identifies 4.14, so this is not proof of 6.6 entry or its failure location.

Samsung's source allocates dump, console, bootloader-console, ftrace, pmsg. Native 6.6 uses one console and places pmsg before ftrace. The v4 opt-in rejects marked geometry other than address 0x4d010000, span 0xe0000, record 0x1000, console 0x40000, ftrace 0x1000, pmsg 0x10000, memory type 0, ECC 0 and flags 0. It additionally requires the samsung,a31 machine compatibility. Unmarked native behavior remains unchanged.

| Region | Base | Size | Policy |
|---|---|---|---|
| dump | 0x4d010000 | 0x4f000 | 79 slots of 4 KiB |
| console | 0x4d05f000 | 0x40000 | match legacy reader |
| bootloader-console | 0x4d09f000 | 0x40000 | reserved, never mapped/wiped/written by this change |
| ftrace | 0x4d0df000 | 0x1000 | allocation order retained; old per-CPU reader compatibility unverified |
| pmsg | 0x4d0e0000 | 0x10000 | match legacy reader |

The first-stage DT retains all unrelated properties, no-map and the full reservation range. Source transformation rejects native allocation-order/anchor drift and duplicate application. The actual source-locked fs/pstore/ram.c was patched and compiled on ARM64; input SHA256 fb62dea6d9296e257b97ca35da92c976218bf94d5a318099b7f67007cbea0429, patched cc14989afa03eb28a058e3dd6aa1780f9df65f87212405ccc49580c47af22461. The real diff and provenance reports are included in the integration artifact.

## Verification

CI passed 85 general tests, 28 helper tests, placement tests, complete Image/vmlinux/modules and cumulative module validation. A host C allocator test compiled with -Wall -Wextra -Werror independently checks exact old/new addresses, the untouched bootloader interval, wrong-board rejection, and nine invalid geometry cases before allocation. The Image marker and linked ramoops_probe passed. Local comparison against the actual #163 DT additionally confirmed unchanged RAM banks and fixed/dynamic reservations.

[Integration artifact 17466825482](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50863947435/artifacts/17466825482) ZIP SHA256 1d222b5a77ace9dd493f4348cf978da356ccf689a5bc53324ba1537a99003f72 and every internal checksum were verified. Actual first-stage layout report, final DT properties, no-map, Image marker, manifest SHA and linked symbol were checked. Source inventory artifact 17466236890 has recorded ZIP digest f3018af707b865bac63025097b5acb9898271bccf502eb989c1ea45ebd165732; only its metadata digest is claimed here.

Two complete private v4 boot images were byte-identical, 33554432 bytes, SHA256 0b6ae9c48453ae0567b58c3dc4ad3a4f3b61465450b53031c823219d85951b32. Matched payload round-trip passed. Image SHA256 1b5d777992235563e23cf7c5d889ff41dbd7cfd9f5dafedc9a4da16e2e9f71b1; final DTB dab3b22b0f280df4fc4a77c49b08e90fb8cdb676da4941f4d8e06a4a363315c9. Private pinned stock boot and the v3 EROFS ramdisk profile were retained. Boot header addresses, command line and ramdisk verification policy were checked unchanged. No vendor partition or voltage policy was changed. The image and private notes/report/checksum are delivered privately, not published with donor payloads.

Reproduce privately:
```bash
python3 tools/a31_66_repack_boot.py --stock-boot "$STOCK" \
  --bundle "$B" --commit e82bc06e1c254130fdf39ffe52b0263163f6154f \
  --ramdisk-profile system-erofs --out private-v4.img --report private-v4.json
```

## Physical gate

Output remains unsigned, physical_boot_verified=false and flashable_release=false. Eleven modules remain separate. This fixes a demonstrated diagnostic mismatch, not a proven cause of reset. If the kernel stops before ramoops registers, no log is guaranteed. Full graphics/legacy ION, firmware voltage and vendor module delivery remain unfinished.

Next evidence is one controlled A315F attempt with the known-working boot and recovery path retained. Collect pstore directly from recovery before rebooting Android; record the recovery kernel identity, mount list and dmesg if pstore stays empty. The identifying console marker is `A31 v4 ramoops: legacy console/pmsg layout`. Do not format data, disable verification or repeat blind attempts. Continue diagnosis from an attributable 6.6 trace or an explicit no-log result; do not claim first-stage init based on the retained logo.
