#!/usr/bin/env bash
# Keep the DRAM and USB PHY supplies on: a31_66_always_on.sh DTB
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dtb=$1 name=a31-always-on
regulators=/pwrap@1000d000/mt6358-pmic/mt6358regulator
dtc -@ -I dts -O dtb -o "$dtb.$name" "$here/../kernel/a31-6.6/dts/$name.dts"
fdtoverlay -i "$dtb" -o "$dtb.new" "$dtb.$name"
for node in ldo_vdram2 ldo_va09; do
  fdtget -p "$dtb.new" $regulators/$node | grep -qx regulator-always-on
  for limit in min max; do
    test "$(fdtget "$dtb.new" $regulators/$node regulator-$limit-microvolt)" = "$(fdtget "$dtb" $regulators/$node regulator-$limit-microvolt)"
  done
done
mv "$dtb.new" "$dtb"
rm "$dtb.$name"
