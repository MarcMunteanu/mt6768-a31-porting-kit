#!/usr/bin/env bash
# Touchscreen driver for the IST40XX chip. The stock overlay already describes the chip.
#   configure KERNEL | verify KERNEL
# This checks compilation and linking, not working touch.
set -euo pipefail
source=$(cd "$(dirname "$0")/../kernel/a31-6.6/input" && pwd)
case "$1" in
  configure)
    dir="$2/drivers/input/touchscreen"
    cp "$source/a31_ist40xx.c" "$dir/"
    printf '\nobj-$(CONFIG_TOUCHSCREEN_A31_IST40XX)\t+= a31_ist40xx.o\n' >> "$dir/Makefile"
    # The entry must stay inside the touchscreen menu block.
    python3 - "$dir/Kconfig" <<'P'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text().rstrip()
assert text.endswith("\nendif"), "unexpected end of the touchscreen Kconfig"
path.write_text(text[:-len("endif")] + """config TOUCHSCREEN_A31_IST40XX
	bool "Galaxy A31 IST40XX touchscreen"
	depends on I2C=y && OF && GPIOLIB && REGULATOR

endif
""")
P
    "$2/scripts/config" --file "$2/.config" -e INPUT_TOUCHSCREEN -e TOUCHSCREEN_A31_IST40XX
    make -C "$2" ARCH=arm64 LLVM=1 olddefconfig
    grep -qx CONFIG_TOUCHSCREEN_A31_IST40XX=y "$2/.config"
    # Fail in seconds here instead of at the end of the full build.
    make -C "$2" ARCH=arm64 LLVM=1 -j"$(nproc)" drivers/input/touchscreen/a31_ist40xx.o
    ;;
  verify)
    grep -E '[[:space:]][tT][[:space:]]a31_touch_probe$' "$2/System.map"
    grep -aFq 'imagis,ist40xx-ts' "$2/arch/arm64/boot/Image"
    ;;
  *) echo 'expected configure or verify' >&2; exit 2 ;;
esac
