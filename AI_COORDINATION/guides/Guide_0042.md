# Guide 0042 — Pinned connectivity source and vendor ION consumers

[Previous](Guide_0041.md). Main accepted integration remains [#157](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50588965361), strict total 25. One source inspection workflow added, zero new accepted kernel implementations.

Source inspection commit e5f7e642b3ef787ceff86da661571efe5d7e1254, [run 50591216685](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50591216685) passed. [Artifact 17352005607](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50591216685/artifacts/17352005607) ZIP SHA256 9279a932a286208241fd265ba05cdb741329541e5bf3c618bae428080c8d5685 and internal SHA256SUMS verified. The checked revision matches the pre-existing source lock f3da62423e7995232d9b07e22f3827829ee94615 at https://gitlab.com/mt6768-dev/mt6768-connectivity-6.6.git. No donor switch.

## Concrete build entry points

- common/common_main/platform/mt6768.c contains WMT_CONSYS_IC_OPS consys_ic_ops_mt6768. Its compilation branches depend on CONFIG_MTK_EMI_LEGACY or CONFIG_MTK_EMI.
- wlan/adaptor/Makefile builds the connac1x adaptor as wmt_chrdev_wifi.
- wlan/core/gen4m/build/connac1x/6768/Makefile selects CONNAC version 1_0, requires adaptor and common Module.symvers, and sets wlan_drv_gen4m_6768.
- bt/mt66xx/wmt/Makefile selects BT_PLATFORM=connac1x and requires common Module.symvers.

Build common providers first, then adaptor, then consumers against the matching full Image Module.symvers. Do not mix symbols from earlier Image builds. The output Wi-Fi filename differs from the Lumi init expectation wlan_drv_gen4m.ko. Resolve that deliberately when producing the final delivery tree. No module compilation or device operation is established by this inventory.

## ION userspace evidence

Read-only ELF inspection of the hash-verified Lumi vendor showed /lib64/libion_mtk.so needs libion.so and libion_ulit.so and imports ion_alloc, ion_open, ion_close and ioctl. Exported interfaces include ion_alloc_camera, ion_alloc_mm, ion_alloc_camera_pool, ion_alloc_syscontig and cache maintenance wrappers. The base libion.so was absent from /vendor/lib64 and /vendor/lib, so a complete ABI review also needs the selected system/VNDK provider. The libion_mtk name alone does not identify all ioctl layouts.

Keep binary files private. Native system DMA heaps do not establish compatibility with these wrappers, multimedia heap flags or cache semantics.

## Validation and remaining work

The workflow records source file inventory, licensing declarations and Kbuild entry points. It produces no executable device images. Host GitLab source retrieval failed certificate verification; verified retrieval was completed in GitHub Actions without disabling TLS checks. No new full kernel build was launched for this source inventory.

Next integrate the already locked EMI/WMT provider dependencies, validate matching consumer modules, and inspect exact ION ABI before selecting a compatibility implementation. A31 firmware voltage initialization and memory reservation ownership remain unresolved. No physical boot or test-release readiness claim.
