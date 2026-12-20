#!/usr/bin/env bash
# Native MT6577 UART support for the enabled MT6768 DT UARTs.
# This verifies compilation and binding support, not a working console.
set -euo pipefail
mode=${1:?expected configure or verify}
kernel=${2:-"$PWD/source-bundle/kernel-6.6"}
report=${3:-"$PWD/reports/a31-native-uart"}
case "$mode" in
  configure)
    test -f "$kernel/drivers/tty/serial/8250/8250_mtk.c"
    grep -Fq '"mediatek,mt6577-uart"' "$kernel/drivers/tty/serial/8250/8250_mtk.c"
    # Do not change command line, DT, pin mux, baud rate or voltage settings.
    "$kernel/scripts/config" --file "$kernel/.config" -e SERIAL_8250_MT6577
    make -C "$kernel" ARCH=arm64 LLVM=1 olddefconfig
    grep -qx 'CONFIG_SERIAL_8250_MT6577=y' "$kernel/.config"
    ;;
  verify)
    for option in ARCH_MEDIATEK SERIAL_8250 SERIAL_8250_MT6577; do
      grep -qx "CONFIG_${option}=y" "$kernel/.config"
    done
    mkdir -p "$report"
    grep -E '[[:space:]][tT][[:space:]]mtk8250_probe$' "$kernel/System.map" > "$report/linked-symbols.txt"
    test -s "$report/linked-symbols.txt"
    grep -aFq 'mediatek,mt6577-uart' "$kernel/arch/arm64/boot/Image"
    printf '%s\n' 'Native MT6577 UART driver and DT binding linked. Runtime console unverified.' > "$report/status.txt"
    ;;
  *)
    printf '%s\n' 'expected configure or verify' >&2
    exit 2
    ;;
esac
