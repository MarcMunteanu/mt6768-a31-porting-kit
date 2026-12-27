#!/usr/bin/env bash
# MT6768 modem interface (gen93, CLDMA and CCIF): build the pinned donor modules. This loads nothing.
# ccci_util reads what LK left in memory, ccmni is the network interface, eccci starts and talks to the modem.
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
drivers=$device/drivers/misc/mediatek
out=$root/reports/a31-modem-loadable
mkdir -p "$out"
grep -qx 'CONFIG_PAGE_POOL=y' "$kernel/.config"
symbols=
failed=
# rps is the packet steering helper that ccmni calls. A part that fails does not hide the errors of the next ones.
for part in rps ccci_util ccmni eccci; do
  test -s "$drivers/$part/Makefile"
  make -C "$kernel" ARCH=arm64 LLVM=1 -j"$(nproc)" -k M="$drivers/$part" DEVICE_MODULES_PATH="$device" \
    CONFIG_MTK_CCCI_DEVICES=y CONFIG_MTK_ECCCI_DRIVER=m CONFIG_MTK_ECCCI_CLDMA=m CONFIG_MTK_ECCCI_CCIF=m \
    CONFIG_MTK_NET_CCMNI=m CONFIG_MTK_NET_RPS=m KBUILD_EXTRA_SYMBOLS="$symbols" modules 2>&1 | tee "$out/$part-build.log" || failed="$failed $part"
  [ ! -s "$drivers/$part/Module.symvers" ] || symbols="$symbols $drivers/$part/Module.symvers"
  find "$drivers/$part" -name '*.ko' -exec cp -t "$out" {} +
done
for file in "$out"/*.ko; do
  llvm-strip --strip-debug "$file"
  for field in vermagic depends license; do printf '%s: %s\n' "$field" "$(modinfo -F "$field" "$file")"; done > "$file.txt"
  grep -Fq "vermagic: $(cat "$kernel/include/config/kernel.release") " "$file.txt"
done
(cd "$out" && sha256sum ./*.ko > SHA256SUMS)
if [ -n "$failed" ]; then echo "failed:$failed"; exit 1; fi
