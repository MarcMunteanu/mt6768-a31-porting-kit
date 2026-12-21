# Guide 0049 — Audited EROFS first-stage ramdisk profile and diagnostic v3

[Previous](Guide_0048.md). Date 2026-12-21. [Implementation44b00a21b561b8468c968d4134278d0e3ef0465e](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/44b00a21b561b8468c968d4134278d0e3ef0465e), [preflight#163](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50750457270) passed. One new implementation accepted for offline ramdisk compatibility, strict total29 after Guide6. No physical boot success.

## Evidence and scope

The supplied legacy console shows an EROFS system root. Testv2 used the pinned stock ramdisk whose system first-stage fstab supports only EXT4. Kernel CONFIG_EROFS_FS=y was already present. This establishes a compatibility gap for an EROFS system, but not the cause of the reported6.6 restart. None of the supplied logs identifies the candidate6.6 kernel. See Guide48 for attribution and logger layout mismatch.

The new opt-in --ramdisk-profile system-erofs accepts only the pinned compressed ramdisk and fstab hashes. It adds one EROFS system entry before the unchanged EXT4 fallback, with exactly the same read-only mount and AVB/key/logical/first-stage flags. All other CPIO entry encodings, order and metadata are preserved. newc and CRC archive checks reject ambiguous, duplicate, malformed or altered inputs. gzip output is deterministic.

The default stock profile still reproduces the exact prior#162 v2 image SHA256 f515d23e0682bcb9b0578d261f717b03e768c3fb1cc590966ac3f3a8a42a2def. The matched EROFS profile requires checksum-verified CONFIG_EROFS_FS=y from the selected bundle. CLI raw mode cannot select it. This does not change system/vendor partitions, AVB policy, SELinux, BPF patches, voltage policy, watchdogs or display drivers.

## Verification

CI passed85 general tests,24 helper tests and9 placement tests. [Bundle 17416777701](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50750457270/artifacts/17416777701) ZIP SHA256 d5cc8c8b5d1938bb4423e1881d7a79408973849e420c68150f9b4cdd0be16b10 and every internal SHA256SUMS entry were checked locally. [Inventory 17417037956](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50750457270/artifacts/17417037956) ZIP SHA256 2c96cf8ba1b83188a4277ffd02d551ef2b414a1268f75ffcb9c15f5ee2a1021a.

The actual private stock ramdisk transformation passed twice. Source compressed hash2fd0c06bc73a1ac50895c124816c7f547f897e97d2149427606ceb0090729f7e, replacement573b33f2067dccb1feac87a43a6dafdf7d84c8e212a81d8152153423e8c43f7b. New fstab hashc099ee9029ff108d8500396c20227c8a4e6f1fce3a895936c523d0a70abc5caf. No private payload was published.

Two complete private images from exact#163 bundle and pinned stock boot were byte-identical, 33554432bytes, SHA2569751a92dfb935e2091aa028946291a2167ccc88a5eaa20fa04361166c051273f. Payload round-trip passed. Independent CPIO inspection confirmed only fstab changed; EROFS precedes the original EXT4 line and all other entries are identical. Kernel/header/DT input contract remains the verified bundle contract. Output remains unsigned, physical_boot_verified=false and flashable_release=false.

Reproduce privately with:
```bash
python3 tools/a31_66_repack_boot.py --stock-boot "$STOCK" \
  --bundle "$B" --commit 44b00a21b561b8468c968d4134278d0e3ef0465e \
  --ramdisk-profile system-erofs --out private-v3.img --report private-v3.json
```

## Next diagnostic evidence

Request the effective ramoops module parameters from the currently working kernel before selecting legacy console compatibility sizes/order. Stock uses two console regions and ftrace-before-pmsg; native6.6 uses one console and pmsg-before-ftrace. File lengths alone cannot prove all sizes. Do not guess or repurpose another logger region. Preserve supplied logs and gather a trace attributable to6.6. The owner must retain their currently working boot and existing restoration method before further physical attempts.

A retained logo or green framebuffer does not prove native Linux display initialization. Full graphics/ION, firmware voltage and vendor module delivery remain unfinished. No new physical test result has been received.
