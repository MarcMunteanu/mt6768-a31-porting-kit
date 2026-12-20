#!/usr/bin/env bash
# Build the original standalone MediaTek display notifier, without DRM activation.
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
source=$device/drivers/gpu/drm/mediatek/mediatek_v2
out=$root/reports/a31-display-notifier
mkdir -p "$out"
test -s "$kernel/Module.symvers"
test -s "$kernel/vmlinux"
test -s "$kernel/include/config/kernel.release"
test -s "$source/mtk_disp_notify.c"
test -s "$source/mtk_disp_notify.h"
grep -Fqx 'obj-$(CONFIG_DEVICE_MODULES_DRM_MEDIATEK) += mtk_disp_notify.o' "$source/Makefile"
for chain in disp_notifier_list disp_sub_notifier_list disp_3rd_notifier_list; do
  grep -Fq "BLOCKING_NOTIFIER_HEAD($chain)" "$source/mtk_disp_notify.c"
done
for operation in blocking_notifier_chain_register blocking_notifier_chain_unregister blocking_notifier_call_chain; do
  grep -Fq "$operation" "$source/mtk_disp_notify.c"
done
# The original Makefile owns this as a standalone module. Build just that target,
# retain its basename/exports and override its blanket -Wno-error setting.
make -C "$kernel" ARCH=arm64 LLVM=1 -j2 M="$source" \
  DEVICE_MODULES_PATH="$device" CONFIG_DEVICE_MODULES_DRM_MEDIATEK=m \
  subdir-ccflags-y=-Werror mtk_disp_notify.ko 2>&1 | tee "$out/build.log"
test -s "$source/mtk_disp_notify.ko"
test -s "$source/Module.symvers"
cp "$source/mtk_disp_notify.ko" "$out/"
cp "$source/Module.symvers" "$out/Module.symvers"
cp "$kernel/include/config/kernel.release" "$out/kernel.release"
llvm-readelf -h "$out/mtk_disp_notify.ko" > "$out/elf.txt"
grep -Eq 'Machine:.*AArch64' "$out/elf.txt"
modinfo -F vermagic "$out/mtk_disp_notify.ko" > "$out/vermagic.txt"
modinfo -F depends "$out/mtk_disp_notify.ko" > "$out/depends.txt"
modinfo -F license "$out/mtk_disp_notify.ko" > "$out/license.txt"
grep -Eq '^GPL( v2)?$' "$out/license.txt"
test "$(cut -d ' ' -f 1 "$out/vermagic.txt")" = "$(cat "$out/kernel.release")"
for sym in mtk_disp_notifier_register mtk_disp_notifier_unregister mtk_disp_notifier_call_chain; do
  awk -v wanted="$sym" '$2==wanted {n++; if ($4!="EXPORT_SYMBOL_GPL") exit 1} END {if(n!=1) exit 1}' "$out/Module.symvers"
done
# A notifier-chain provider does not produce display events by itself.
printf '%s\n' 'Original notifier module compiled. DRM event production and device loading remain unverified.' > "$out/status.txt"
(cd "$out" && find . -type f ! -name SHA256SUMS ! -name SHA256SUMS.tmp -print0 | sort -z | xargs -0 sha256sum) > "$out/SHA256SUMS.tmp"
mv "$out/SHA256SUMS.tmp" "$out/SHA256SUMS"
