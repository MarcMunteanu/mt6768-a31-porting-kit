#!/usr/bin/env bash
# Real time clock of the MT6358: the clock of Android and the alarm that ends its sleep.
#   configure KERNEL | verify KERNEL
# The upstream driver keeps the high bits of the alarm registers, where LK and the battery gauge store values.
# a31_66_rtc_alarm.py also keeps the other interrupt enables when an alarm ends.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
case "$1" in
  configure)
    driver="$2/drivers/rtc/rtc-mt6397.c" work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    grep -q 'mediatek,mt6358-rtc' "$2/drivers/mfd/mt6397-core.c"
    python3 "$here/a31_66_rtc_alarm.py" "$driver" "$work/rtc-mt6397.c" "$work/reports"
    cp "$work/rtc-mt6397.c" "$driver"
    "$2/scripts/config" --file "$2/.config" -e RTC_DRV_MT6397
    make -C "$2" ARCH=arm64 LLVM=1 olddefconfig
    grep -qx CONFIG_RTC_DRV_MT6397=y "$2/.config"
    # Fail in seconds here instead of at the end of the full build.
    make -C "$2" ARCH=arm64 LLVM=1 -j"$(nproc)" drivers/rtc/rtc-mt6397.o
    ;;
  verify)
    grep -E "[[:space:]][tT][[:space:]]mtk_rtc_probe$" "$2/System.map"
    ;;
  *) echo 'expected configure or verify' >&2; exit 2 ;;
esac
