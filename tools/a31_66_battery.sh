#!/usr/bin/env bash
# Battery monitor and safe charging for the S2MU106.
#   configure KERNEL | verify KERNEL
# This checks compilation and linking, not correct readings.
set -euo pipefail
source=$(cd "$(dirname "$0")/../kernel/a31-6.6/power" && pwd)
case "$1" in
  configure)
    dir="$2/drivers/power/supply"
    cp "$source/a31_battery.c" "$source/a31_charge_policy.h" "$dir/"
    printf '\nobj-$(CONFIG_BATTERY_A31)\t+= a31_battery.o\n' >> "$dir/Makefile"
    # The entry must stay inside the power supply menu block.
    python3 - "$dir/Kconfig" <<'P'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text().rstrip()
end = "\nendif # POWER_SUPPLY"
assert text.endswith(end), "unexpected end of the power supply Kconfig"
path.write_text(text[:-len(end)] + """

config BATTERY_A31
	bool "Galaxy A31 battery monitor"
	depends on I2C=y && OF && IIO=y
""" + end + "\n")
P
    # The battery thermistor is on the converter of the SoC.
    "$2/scripts/config" --file "$2/.config" -e BATTERY_A31 -e MEDIATEK_MT6577_AUXADC
    make -C "$2" ARCH=arm64 LLVM=1 olddefconfig
    grep -qx CONFIG_BATTERY_A31=y "$2/.config"
    grep -qx CONFIG_MEDIATEK_MT6577_AUXADC=y "$2/.config"
    # a31_battery.c converts these units back to the raw values of the stock table.
    grep -q 'VOLTAGE_FULL_RANGE  *1500' "$2/drivers/iio/adc/mt6577_auxadc.c"
    grep -q 'val \* VOLTAGE_FULL_RANGE / AUXADC_PRECISE' "$2/drivers/iio/adc/mt6577_auxadc.c"
    # Fail in seconds here instead of at the end of the full build.
    make -C "$2" ARCH=arm64 LLVM=1 -j"$(nproc)" drivers/power/supply/a31_battery.o drivers/iio/adc/mt6577_auxadc.o
    ;;
  verify)
    grep -E '[[:space:]][tT][[:space:]](a31_battery|mt6577_auxadc)_probe$' "$2/System.map" | tee /dev/stderr | grep -c . | grep -qx 2
    grep -aFq 'samsung,s2mu106-fuelgauge' "$2/arch/arm64/boot/Image"
    ;;
  *) echo 'expected configure or verify' >&2; exit 2 ;;
esac
