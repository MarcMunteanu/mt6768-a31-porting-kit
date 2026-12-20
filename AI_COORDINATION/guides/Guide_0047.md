# Guide 0047 — First-stage diagnostic candidate v2

[Previous](Guide_0046.md). [Commit a62c06e8246ecddd29a8d79d09fee0298f02f896](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/a62c06e8246ecddd29a8d79d09fee0298f02f896), [preflight#162](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50646784839) passed. One new implementation commit verified for offline integration, strict total28 since Guide6. No physical boot credit.

## Verified implementation

Enable native TMPFS_XATTR while retaining SELinux. Verify shmem_initxattrs and shmem_xattr_handlers in the linked Image. This improves filesystem xattr support; earlier absence was not proof that all security labels or first-stage init would fail, because LSM may provide limited support separately.

Add exactly one zero-length no-map property to the exact A315F ramoops node at0x4d010000+0xe0000. No addresses, sizes, strings or FDT reservation-map entries change. Four new negative/positive tests enforce the12-byte semantic/layout delta. This matches the live MediaTek pstore attribute and avoids the particular normal-then-no-map reservation ordering conflict. Firmware ownership and LK handoff are still unverified. Conservative comparisons are retained.

CI ran83 general tests,19 helper tests and9 placement tests. All four original connectivity provider/consumer modules again passed full compilation and imported CRC checks. Native UART and tmpfs xattr symbols are present.

[Inventory 17374847425](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50646784839/artifacts/17374847425), ZIP SHA256 7b75baed3278b9a4a524e79b3014e13d3c161ecb85baf30b8e8dc41c7221998f. [Bundle 17375251365](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50646784839/artifacts/17375251365), ZIP SHA256 7dce8bbac00f3548e446e34c0fb1d32a149f7ab8f49780b9afd08d4b492ed034. Both archives matched their GitHub digests. All internal bundle and WMT checksum entries passed locally. Re-ran WMT CRC/dependency checks, matched the exported symbol table byte-for-byte to bundle Module.symvers, checked config and manifest commit.

Image SHA2565633ca3bf07763313bb437378cc95da8977d94c51fac5e43cc0a0660d365249b. Final DTB SHA256775a9750649172565b8319d03f941366b762bffc282c3a41d8fb01ef59be310f. Cache restore and save worked; no compiler errors or safety checks were bypassed.

## Private image reproduction

A local stock SM-A315F boot with SHA256af9ef4265e3d15bb0cc3ff8c0b968eeb6da0253db305e37908aa649cfba176f1 and exact checksum-verified bundle#162 were repacked twice with tools/a31_66_repack_boot.py matched mode and commit a62c06e8246ecddd29a8d79d09fee0298f02f896. Outputs were identical32MiB boot-v2 images, SHA256f515d23e0682bcb9b0578d261f717b03e768c3fb1cc590966ac3f3a8a42a2def. Payload round-trip passed. Stock ramdisk remains unchanged. The derived images and reports were delivered privately, without publishing proprietary payloads in this repository.

This is a diagnostic candidate for kernel entry, static first-stage init, eMMC discovery/mount attempt and recoverable ramoops logs. It is unsigned, has no verified boot result, and the report retains flashable_release=false. It is not a general-use release. Main bundle11 modules and four new WMT modules remain separate; vendor or ramdisk module installation was not performed.

## Physical-test boundary and outstanding work

Before any physical attempt the owner needs a restorable backup of the currently working boot and confirmed access to their existing recovery/Download-mode restoration method. Do not assume the supplied stock boot can boot their ported ROM. No automatic flash or repartition is authorized here.

A black screen cannot alone establish a kernel failure, because display delivery and legacy ION graphics ABI are unfinished. VCOREFS remains guarded, so reliable storage timing/firmware behavior remains unproven. Collect recovery pstore privately after a bounded test, alongside observed restart timing. Never relax validation or wipe data to force success. Actual handoff/logs are needed to continue first-stage boot diagnosis. Full ION, multimedia IOVA, voltage firmware and hardware stabilization remain separate implementation work.
