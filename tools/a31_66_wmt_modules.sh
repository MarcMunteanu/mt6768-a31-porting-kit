#!/usr/bin/env bash
# Build the pinned original connectivity modules against the complete A31 Image.
# This does not load modules or alter the vendor, ramdisk, kernel config or DT.
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
common=$root/source-bundle/mt6768-connectivity-6.6/common
adapter=$device/drivers/misc/mediatek/connectivity
out=$root/reports/a31-wmt-loadable
mkdir -p "$out"
test -s "$kernel/Module.symvers"
test -s "$kernel/vmlinux"
test -s "$kernel/include/config/kernel.release"
grep -qx 'CONFIG_MODULES=y' "$kernel/.config"
grep -qx 'CONFIG_MODVERSIONS=y' "$kernel/.config"
test -s "$common/Kbuild"
test -s "$adapter/Makefile"

# Keep the original composite module recipes, including all providers. A
# relocatable link of osal/ring alone is not the WMT driver.
options=(ARCH=arm64 LLVM=1 -j2 DEVICE_MODULES_PATH="$device"
         CONFIG_MTK_COMBO=m CONFIG_MTK_COMBO_CHIP_CONSYS_6768=y
         CONFIG_WLAN_DRV_BUILD_IN=n MTK_PLATFORM=mt6768
         TARGET_BOARD_PLATFORM_WMT=mt6768 TARGET_BUILD_VARIANT=user)
make -C "$kernel" "${options[@]}" M="$adapter" modules 2>&1 | tee "$out/connadp-build.log"
test -s "$adapter/connadp.ko"
test -s "$adapter/Module.symvers"
make -C "$kernel" "${options[@]}" M="$common" \
  KBUILD_EXTRA_SYMBOLS="$adapter/Module.symvers" modules 2>&1 | tee "$out/wmt-build.log"
test -s "$common/wmt_drv.ko"
test -s "$common/Module.symvers"

cp "$adapter/connadp.ko" "$common/wmt_drv.ko" "$out/"
cp "$adapter/Module.symvers" "$out/connadp.symvers"
cp "$common/Module.symvers" "$out/wmt.symvers"
cp "$kernel/Module.symvers" "$out/kernel.symvers"
cp "$kernel/include/config/kernel.release" "$out/kernel.release"
sha256sum "$kernel/vmlinux" "$kernel/.config" "$kernel/Module.symvers" > "$out/kernel-inputs.sha256"
for name in connadp wmt_drv; do
  llvm-readelf -h "$out/$name.ko" > "$out/$name.elf.txt"
  grep -Eq 'Machine:.*AArch64' "$out/$name.elf.txt"
  modinfo -F vermagic "$out/$name.ko" > "$out/$name.vermagic"
  modinfo -F depends "$out/$name.ko" > "$out/$name.depends"
  modinfo -F license "$out/$name.ko" > "$out/$name.license"
  modprobe --dump-modversions "$out/$name.ko" > "$out/$name.versions"
done
python3 tools/a31_66_wmt_versions.py "$out"
printf 'connadp.ko\nwmt_drv.ko\n' > "$out/modules.load"
(cd "$out" && find . -type f ! -name SHA256SUMS ! -name SHA256SUMS.tmp -print0 | sort -z | xargs -0 sha256sum) > "$out/SHA256SUMS.tmp"
mv "$out/SHA256SUMS.tmp" "$out/SHA256SUMS"
