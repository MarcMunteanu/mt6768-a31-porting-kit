# Guide 0039 — Verified Lumi vendor module incompatibility

Previous checkpoint [Guide 0038](Guide_0038.md). Kernel implementation 577731504a73370e14f206a780553f75c1cee335, cumulative [preflight #156](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50583318861) passed. No new implementation accepted. Strict total remains 24.

Downloaded the existing [Lumi vendor](https://github.com/Mouhamad10/oneos-a31/releases/download/vendor-lumi-ext4-v1/vendor_a31_lumi.img.gz) and verified compressed SHA256 a4c0fa5756b62c7e4d55940aed2bdf33cd4077dd89c8fbc93b1365b73d0c76df and raw SHA256 5b04a1d931a461ed946fa07e6f7aef771f127253b629ce499dfe92883b267ef0. Read the ext filesystem without mounting or executing files. Fingerprint identifies A315GXXU5DXJ1.

All ten shipped modules declare vermagic 4.14.186-25681560 SMP preempt mod_unload modversions aarch64. The target is 6.6.144-4k-g6b8fa3c7e38b-dirty. The new 11-module diagnostic set does not replace this connectivity set.

Vendor modules are bt_drv_connac1x, connfem, fmradio_drv_mt6631, fpsgo, gps_drv, met, udc_lib, wlan_drv_gen4m, wmt_chrdev_wifi and wmt_drv. modules.dep requires wmt_drv for Bluetooth, FM, GPS and Wi-Fi. init.wlan_drv.rc waits for vendor.connsys.driver.ready=yes before insmod of the property-selected Wi-Fi objects from /vendor/lib/modules. Other rc files load Bluetooth, FM, GPS, connfem, UDC and WMT from that directory.

init.mt6768.rc also writes the legacy /sys/devices/platform/10012000.dvfsrc/helio-dvfsrc/dvfsrc_req_ddr_opp interface at early-init. New provider activation and this interface are not verified.

Do not copy legacy objects into the 6.6 module set or change vermagic to force loading. Next inventory pinned 6.6 connectivity sources and firmware requirements, identify a matching source implementation and preserve vendor property triggers. Keep donor binary contents private. A315F compatibility still requires evidence. Firmware service and ION placement remain unresolved. No physical boot or release-readiness claim.
