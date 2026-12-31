#!/usr/bin/env bash
# Sensors of the A31: build the pinned donor's SCP driver (without its voltage control) and Samsung's sensor hub converted to
# this kernel. This loads nothing.
#   try   only compile, for a kernel tree without an Image: missing symbols are listed and not an error
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
stock=$root/source-bundle/a31-stock/drivers/sensorhub
out=$root/reports/a31-sensors-loadable
tree=$root/reports/a31-sensors-src
rm -rf "$tree"
mkdir -p "$out" "$tree"
for option in IIO IIO_BUFFER INPUT; do grep -qx "CONFIG_$option=y" "$kernel/.config"; done
if [ ! -f "$stock/vendor/shub_mtk.c" ]; then
  stock=$root/reports/a31-sensors-stock
  rm -rf "$stock"
  read -r url revision < <(python3 -c 'import json
s = next(s for s in json.load(open("sources/a31-6.6.lock.json"))["sources"] if s["name"] == "a31-stock")
print(s["url"], s["revision"])')
  # The commit ID covers every file, so nothing else has to be pinned.
  git init -q "$stock"
  git -C "$stock" remote add origin "$url"
  git -C "$stock" config remote.origin.promisor true
  git -C "$stock" config remote.origin.partialclonefilter blob:none
  git -C "$stock" sparse-checkout set drivers/sensorhub
  git -C "$stock" fetch -q --depth 1 --filter=blob:none origin "$revision"
  git -C "$stock" checkout -q "$revision"
  stock=$stock/drivers/sensorhub
fi
cp kernel/a31-6.6/sensors/Makefile "$tree/"
python3 tools/a31_66_sensors.py "$device/drivers/misc/mediatek/scp" "$stock" "$tree"
cp kernel/a31-6.6/sensors/a31_scp_clock.c "$tree/scp/"
options=()
[ "${1:-}" != try ] || options=(KBUILD_MODPOST_WARN=1)
failed=0
make -C "$kernel" ARCH=arm64 LLVM=1 -j"$(nproc)" -k M="$tree" DEVICE_MODULES_PATH="$device" "${options[@]}" modules 2>&1 |
  tee "$out/build.log" || failed=1
if [ "${1:-}" = try ]; then
  for name in scp sensor_core shub; do
    [ -s "$tree/$name.o" ] || continue
    echo "$name needs: $(llvm-nm -u "$tree/$name.o" | awk '{print $2}' | sort -u | tr '\n' ' ')"
  done
  exit "$failed"
fi
for name in scp sensor_core shub; do
  file=$out/$name.ko
  if [ ! -s "$tree/$name.ko" ]; then failed=1; continue; fi
  cp "$tree/$name.ko" "$out/"
  llvm-strip --strip-debug "$file"
  for field in vermagic depends license; do printf '%s: %s\n' "$field" "$(modinfo -F "$field" "$file")"; done > "$file.txt"
  grep -Fq "vermagic: $(cat "$kernel/include/config/kernel.release") " "$file.txt"
done
# Nothing in these modules may change a voltage.
if [ -s "$out/scp.ko" ] && llvm-nm -u "$out/scp.ko" | grep -E 'regulator_|regmap_|arm_smccc|pmic|dvfsrc'; then
  echo "scp.ko can reach a voltage" >&2
  failed=1
fi
if [ "$failed" = 0 ]; then (cd "$out" && sha256sum ./*.ko > SHA256SUMS); fi
exit "$failed"
