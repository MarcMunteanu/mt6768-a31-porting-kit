#!/usr/bin/env bash
# The Bluetooth character device /dev/stpbt of the pinned donor, on top of wmt_drv. The module keeps the name of the vendor's one,
# bt_drv_connac1x, because init.bt_drv.rc loads it by that name. a31_66_wifi.sh modules must run first. This loads nothing.
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
top=vendor/mediatek/kernel_modules/connectivity
out=$root/reports/a31-bt-loadable
name=bt_drv_connac1x
mkdir -p "$out"
common=$root/source-bundle/$top/common
test -s "$common/Module.symvers"
python3 tools/a31_66_bt_quirk.py "$root/source-bundle/$top/bt/mt66xx/wmt/stp_chrdev_bt.c"
make -C "$kernel" ARCH=arm64 LLVM=1 -j"$(nproc)" M="../$top/bt/mt66xx/wmt" DEVICE_MODULES_PATH="$device" BT_PLATFORM=connac1x \
  LOG_TAG="[BT_Drv]" TARGET_BUILD_VARIANT=user KBUILD_EXTRA_SYMBOLS="$common/Module.symvers" modules 2>&1 | tee "$out/build.log"
cp "$root/source-bundle/$top/bt/mt66xx/wmt/$name.ko" "$out/"
llvm-strip --strip-debug "$out/$name.ko"
grep -aFq "A31 bluetooth: hid the erroneous data reporting commands" "$out/$name.ko"
# Without its own start function the module would load and do nothing.
llvm-nm "$out/$name.ko" | grep -Eq ' [tT] init_module$'
for field in vermagic depends license; do printf '%s: %s\n' "$field" "$(modinfo -F "$field" "$out/$name.ko")"; done > "$out/$name.ko.txt"
grep -Fq "vermagic: $(cat "$kernel/include/config/kernel.release") " "$out/$name.ko.txt"
grep -Eq '^depends: (.*,)?wmt_drv(,.*)?$' "$out/$name.ko.txt"
(cd "$out" && sha256sum ./*.ko > SHA256SUMS)
