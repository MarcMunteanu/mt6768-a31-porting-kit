#!/usr/bin/env bash
# MT6768 Wi-Fi (CONNAC 1.0): cfg80211 in the kernel, our power domain driver and the two Wi-Fi modules of the pinned donor.
# a31_66_wmt_modules.sh must build connadp, btif_drv and wmt_drv first. This loads nothing.
set -euo pipefail
case ${1:?configure, dtb or modules} in
configure)
  # cfg80211 and rfkill are built in: MODULE_SIG_PROTECT refuses unsigned modules that export GKI symbols.
  "$2/scripts/config" --file "$2/.config" -e RFKILL -e CFG80211 -e NL80211_TESTMODE -e CFG80211_WEXT
  # wmt_drv sets the operating mode of the Wi-Fi supplies through this child of the PMIC.
  python3 - "$2/drivers/mfd/mt6397-core.c" <<'P'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
start = "static const struct mfd_cell mt6358_devs[] = {\n"
assert text.count(start) == 1 and "mt6358-consys" not in text, "unexpected mt6397-core.c"
path.write_text(text.replace(start, start + '\t{ .name = "mt6358-consys", .of_compatible = "mediatek,mt6358-consys" },\n'))
P
  ;;
dtb)
  dtb=$2
  here=$(cd "$(dirname "$0")" && pwd)
  mem=/reserved-memory/consys-reserve-memory
  pmic=/pwrap@1000d000/mt6358-pmic/mt6358regulator
  for old in ldo_vcn33_bt ldo_vcn33_wifi; do fdtget "$dtb" $pmic/$old phandle > /dev/null; done
  test "$(fdtget -t s "$dtb" /pwrap@1000d000/mt6358-pmic/mt6358_consys compatible)" = mediatek,mt6358-consys
  # Only the routing changes: the interrupt numbers of the base DT must be the stock ones already.
  for want in '/btif@1100c000 133 115 141' '/consys@18002000 284 78 287' '/wifi@18000000 285' \
              '/ccifdriver@10209000 164 165' '/mddriver 75 164 165'; do
    read -r node numbers <<< "$want"
    test "$(fdtget -t u "$dtb" "$node" interrupts | xargs -n4 | cut -d' ' -f2 | xargs)" = "$numbers"
  done
  dtc -@ -I dts -O dtb -o "$dtb.wifi.dtbo" "$here/../kernel/a31-6.6/dts/a31-wifi.dts"
  fdtoverlay -i "$dtb" -o "$dtb.wifi" "$dtb.wifi.dtbo"
  test "$(fdtget -t u "$dtb.wifi" /btif@1100c000 interrupts)" = '0 133 8 0 115 8 0 141 8'
  test "$(fdtget -t u "$dtb.wifi" /consys@18002000 interrupts)" = '0 284 8 0 78 8 0 287 1'
  test "$(fdtget -t u "$dtb.wifi" /wifi@18000000 interrupts)" = '0 285 8'
  test "$(fdtget -t u "$dtb.wifi" /ccifdriver@10209000 interrupts)" = '0 164 8 0 165 8'
  test "$(fdtget -t u "$dtb.wifi" /mddriver interrupts)" = '0 75 2 0 164 8 0 165 8'
  for node in /btif@1100c000 /consys@18002000 /wifi@18000000 /ccifdriver@10209000 /mddriver; do
    test "$(fdtget "$dtb.wifi" $node interrupt-parent)" = "$(fdtget "$dtb" /mmc@11230000 interrupt-parent)"
  done
  test "$(fdtget "$dtb.wifi" /consys@18002000 power-domains)" = "$(fdtget "$dtb.wifi" /a31-conn-power phandle) 0"
  for supply in vcn33_bt vcn33_wifi; do
    test "$(fdtget "$dtb.wifi" /consys@18002000 $supply-supply)" = "$(fdtget "$dtb.wifi" $pmic/ldo_vcn33 phandle)"
  done
  test "$(fdtget "$dtb.wifi" /mddriver power-domains)" = "$(fdtget "$dtb.wifi" /a31-conn-power phandle) 1"
  test "$(fdtget "$dtb.wifi" /md-auxadc io-channels)" = "$(fdtget "$dtb" /auxadc@11001000 phandle) 0"
  test "$(fdtget -t x "$dtb.wifi" $mem size)" = '0 440000'
  test "$(fdtget "$dtb.wifi" /consys@18002000 memory-region)" = "$(fdtget "$dtb.wifi" $mem phandle)"
  # Suppliers without a driver keep the modem in deferred probe for ever: the clock is our power domain now, and the
  # vcore regulator is off on purpose (DVFSRC). An overlay cannot delete properties.
  for property in clocks clock-names dvfsrc-vcore-supply; do
    fdtget "$dtb.wifi" /mddriver $property > /dev/null
    fdtput -d "$dtb.wifi" /mddriver $property
  done
  mv "$dtb.wifi" "$dtb"
  rm "$dtb.wifi.dtbo"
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
  adapter=$device/drivers/misc/mediatek/connectivity
  test -s "$adapter/Module.symvers"
  export KBUILD_BUILD_TIMESTAMP=${KBUILD_BUILD_TIMESTAMP:-}
  build() {
    local dir=$1 log=$2
    shift 2
    make -C "$kernel" ARCH=arm64 LLVM=1 -j"$(nproc)" -k M="../$top/$dir" DEVICE_MODULES_PATH="$device" \
      CONFIG_WLAN_DRV_BUILD_IN=n TARGET_BUILD_VARIANT=user "$@" modules 2>&1 | tee "$out/$log"
  }
  adaptor=wlan/adaptor/build/connac1x
  wlan=wlan/core/gen4m_s1
  # The donor calls connsysFwLogControl outside the option that declares it.
  python3 - "$root/source-bundle/$top/$wlan/os/linux/gl_cfg80211.c" <<'P'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
start = '\t} else if (strnicmp(cmd, "SET_DEBUG_LEVEL ", 16) == 0) {\n'
end = '\t\t\tDBGLOG(REQ, WARN, "Invalid log level.\\n");\n\t\t}\n#endif\n'
assert text.count(start) == 1 and text.count(end) == 1, "unexpected gl_cfg80211.c"
assert text.count("connsysFwLogControl") == text[text.index(start):text.index(end)].count("connsysFwLogControl") == 3
text = text.replace(start, "#ifdef CFG_MTK_CONNSYS_DEDICATED_LOG_PATH\n" + start).replace(end, end[:-len("#endif\n")] + "#endif\n#endif\n")
path.write_text(text)
P
  # The kernel has no driver for the power domain of the chip.
  power=$root/kernel/a31-6.6/wifi
  make -C "$kernel" ARCH=arm64 LLVM=1 M="$power" KCFLAGS=-Werror modules 2>&1 | tee "$out/power-build.log"
  cp "$power/a31_conn_power.ko" "$out/"
  build "$adaptor" chrdev-build.log KBUILD_EXTRA_SYMBOLS="$common/Module.symvers"
  cp "$root/source-bundle/$top/$adaptor/wmt_chrdev_wifi.ko" "$out/"
  build "$wlan" wlan-build.log MODULE_NAME=wlan_drv_gen4m_6768 SEGMENT=SP CONFIG_MTK_COMBO_WIFI=m \
    KBUILD_EXTRA_SYMBOLS="$adapter/Module.symvers $common/Module.symvers $root/source-bundle/$top/$adaptor/Module.symvers"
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
