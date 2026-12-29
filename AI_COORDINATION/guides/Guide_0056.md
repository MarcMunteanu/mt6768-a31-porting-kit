# CT-059 / Guide0056 — rootless local ARM64 reset-driver compilation

## Result (2026-12-29)
Hosted Actions minutes are unavailable per owner. Continued actual compilation inside this execution environment without GitHub minutes or the owner's laptop.

- Reused clean pinned kernel source 6b8fa3c7e38bbd7e08a5b8cfa49879c34f10b4b2 (Linux6.6.144); made a separate local checkout, leaving the reference source unchanged.
- Installed Debian Clang/LLD18.1.8 and build dependencies into a private rootless prefix. Package index signatures and HTTPS certificate verification remained enabled; supplied the environment's trusted CA bundle to APT. No system package installation or root access.
- Applied the exact CT-057 MT6358-only transform from implementation616718ffd06c4c9cd2f242dd24289ee1c330d9e4.
- Built gki_defconfig, enabled MFD_MT6397/MTK_PMIC_WRAP/INPUT_KEYBOARD/KEYBOARD_MTK_PMIC, ran olddefconfig and compiled drivers/input/keyboard/mtk-pmic-keys.o with ARCH=arm64 LLVM=1 -j4.
- Compilation passed. ELF header confirms ELF64/AArch64/REL. The compiled-table reader verified power0x200, home0x100, reset register0x14c, duration0x3000 inside the actual object.
- Object SHA256: 3b2725a7135c391bb7f04d5403afc895fee62caa27bb2a1fc3651ca888261b7e (126320 bytes).
- Config SHA256: d328901e7a11c835135d84835e9fec863bf8c62b4fed04ef85bf08297b8d07a0.

## Scope limits and failed attempt
This is a **targeted native-source ARM64 object probe**, not the complete Claude integration workflow, not a full Image/vmlinux and not a boot candidate. Clang18.1.8 differs from the earlier CI18.1.3; do not label the output identical/reproducible against that CI binary.
First local attempt failed during Kconfig because rootless bison could not find its compiled-in m4 path. Set M4 to the extracted binary and BISON_PKGDATADIR to the extracted data directory; rerun passed. Both failed and successful logs are retained below. No compiler diagnostics or tests disabled.

## Evidence
See docs/claude-cloud/evidence/CT-059/ for sanitized build.log, result.json, attempt1 logs, ELF header and exact package version/SHA manifest. No device/donor binaries, credentials or private transcripts are included.

## Local space preparation
Three inactive reference trees (openola, a31-stock, mt6768-mainline) were compressed into separate .tar.zst archives. Each passed zstd integrity and tar content/metadata comparison before its unpacked source tree was removed. Archives and .git histories retained locally; other sources/uploads and existing work preserved. These are reversible local cache operations, not repository deletions. Source archives total1412.9MiB. After toolchain provisioning and the separate native source checkout, approximately12.1GiB remained free.

## Reproduce the probe
Use the pinned kernel source and repository tools/a31_66_pmic_reset.py. Run the helper with --source drivers/input/keyboard/mtk-pmic-keys.c, then:

```sh
make -C "$kernel" O="$out" ARCH=arm64 LLVM=1 gki_defconfig
"$kernel/scripts/config" --file "$out/.config" -e MFD_MT6397 -e MTK_PMIC_WRAP -e INPUT_KEYBOARD -e KEYBOARD_MTK_PMIC
make -C "$kernel" O="$out" ARCH=arm64 LLVM=1 olddefconfig
make -C "$kernel" O="$out" ARCH=arm64 LLVM=1 -j4 drivers/input/keyboard/mtk-pmic-keys.o
```

Put the LLVM bin and bison/flex/m4/bc tools on PATH. In the rootless prefix set LD_LIBRARY_PATH, BISON_PKGDATADIR and M4 as recorded by package manifest/build setup. Keep output outside the source tree.

## Acceptance and next work
CT-057 now has actual ARM64 object compilation evidence in addition to its9 focused local tests. **Completed cumulative implementation increment remains zero**: complete project tests, cumulative Image/module build and corrected integrated artifact checks still pending. Physical PMIC readback/reset and recovery remain unverified. No new source feature batch or flash image until those gates pass. Existing Git checkpoints preserve source only, not guaranteed device recovery.
