#!/usr/bin/env bash
# MT6768 Wi-Fi (CONNAC 1.0): cfg80211 in the kernel, the two Wi-Fi modules from the pinned donor.
# a31_66_wmt_modules.sh must build connadp, btif_drv and wmt_drv first. This loads nothing.
set -euo pipefail
case ${1:?configure or modules} in
configure)
  # cfg80211 and rfkill are built in: MODULE_SIG_PROTECT refuses unsigned modules that export GKI symbols.
  "$2/scripts/config" --file "$2/.config" -e RFKILL -e CFG80211 -e NL80211_TESTMODE -e CFG80211_WEXT
  ;;
modules)
  root=$PWD
  kernel=$root/source-bundle/kernel-6.6
  device=$root/source-bundle/kernel-modules-6.6
  top=vendor/mediatek/kernel_modules/connectivity
  out=$root/reports/a31-wifi-loadable
  mkdir -p "$out" "$root/source-bundle/${top%/*}"
  for option in RFKILL CFG80211; do grep -qx "CONFIG_$option=y" "$kernel/.config"; done
  # The donor recipes expect the Android source tree next to the kernel.
  ln -sfn "$root/source-bundle/mt6768-connectivity-6.6" "$root/source-bundle/$top"
  common=$root/source-bundle/$top/common
  test -s "$common/Module.symvers"
  export KBUILD_BUILD_TIMESTAMP=${KBUILD_BUILD_TIMESTAMP:-}
  build() {
    local dir=$1 log=$2
    shift 2
    make -C "$kernel" ARCH=arm64 LLVM=1 -j"$(nproc)" -k M="../$top/$dir" DEVICE_MODULES_PATH="$device" \
      CONFIG_WLAN_DRV_BUILD_IN=n TARGET_BUILD_VARIANT=user "$@" modules 2>&1 | tee "$out/$log"
  }
  adaptor=wlan/adaptor/build/connac1x
  wlan=wlan/core/gen4m_s1
  build "$adaptor" chrdev-build.log KBUILD_EXTRA_SYMBOLS="$common/Module.symvers"
  cp "$root/source-bundle/$top/$adaptor/wmt_chrdev_wifi.ko" "$out/"
  build "$wlan" wlan-build.log MODULE_NAME=wlan_drv_gen4m_6768 SEGMENT=SP CONFIG_MTK_COMBO_WIFI=m \
    KBUILD_EXTRA_SYMBOLS="$common/Module.symvers $root/source-bundle/$top/$adaptor/Module.symvers"
  cp "$root/source-bundle/$top/$wlan/wlan_drv_gen4m_6768.ko" "$out/"
  for file in "$out"/*.ko; do
    llvm-strip --strip-debug "$file"
    for field in vermagic depends license; do printf '%s: %s\n' "$field" "$(modinfo -F "$field" "$file")"; done > "$file.txt"
    grep -Fq "vermagic: $(cat "$kernel/include/config/kernel.release") " "$file.txt"
  done
  (cd "$out" && sha256sum ./*.ko > SHA256SUMS)
  ;;
*) echo "unknown mode $1" >&2; exit 2 ;;
esac
