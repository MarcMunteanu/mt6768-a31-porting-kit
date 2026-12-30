#!/usr/bin/env bash
# Buttons: power and volume down on the MT6358, volume up on the key matrix.
#   configure KERNEL | dtb DTB | verify KERNEL
# This checks compilation and wiring, not working buttons.
set -euo pipefail
here=$(cd "$(dirname "$0")/../kernel/a31-6.6" && pwd)
case "$1" in
  configure)
    dir="$2/drivers/input/keyboard"
    grep -q 'mediatek,mt6358-keys' "$2/drivers/mfd/mt6397-core.c"
    # Correct the MT6358 register mapping before compilation; other PMICs unchanged.
    python3 "$(dirname "$0")/a31_66_pmic_reset.py" --source "$dir/mtk-pmic-keys.c"
    # Mode 2 must keep both reset bits; see a31-keys.dts.
    grep -q 'LP_DISABLE,' "$dir/mtk-pmic-keys.c"
    grep -A1 'case LP_TWOKEY:' "$dir/mtk-pmic-keys.c" | grep -q 'value |= kregs_home->rst_en_mask;'
    # Log the register after the driver writes it; this refuses a table that is not corrected (CT-056).
    python3 "$here/../../tools/a31_66_key_reset.py" "$dir/mtk-pmic-keys.c"
    cp "$here/input/a31_keypad.c" "$dir/"
    printf '\nobj-$(CONFIG_KEYBOARD_A31)\t+= a31_keypad.o\n' >> "$dir/Makefile"
    # The entry must stay inside the keyboard menu block.
    python3 - "$dir/Kconfig" <<'P'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text().rstrip()
assert text.endswith("\nendif"), "unexpected end of the keyboard Kconfig"
path.write_text(text[:-len("endif")] + """config KEYBOARD_A31
	bool "Galaxy A31 key matrix"
	depends on OF && HAS_IOMEM && COMMON_CLK

endif
""")
P
    "$2/scripts/config" --file "$2/.config" -e INPUT_KEYBOARD -e KEYBOARD_A31 -e KEYBOARD_MTK_PMIC -d KEYBOARD_MT6779
    make -C "$2" ARCH=arm64 LLVM=1 olddefconfig
    grep -qx CONFIG_KEYBOARD_A31=y "$2/.config"
    grep -qx CONFIG_KEYBOARD_MTK_PMIC=y "$2/.config"
    # Fail in seconds here instead of at the end of the full build.
    make -C "$2" ARCH=arm64 LLVM=1 -j"$(nproc)" drivers/input/keyboard/a31_keypad.o drivers/input/keyboard/mtk-pmic-keys.o
    ;;
  dtb)
    dtb=$2 keys=$(fdtget -t s "$2" /__symbols__ mt6358keys) matrix=$(fdtget -t s "$2" /__symbols__ keypad)
    test "$(fdtget -t s "$dtb" "$keys" compatible)" = mediatek,mt6358-keys
    # The driver takes the first child as the power key and the second one as the other key.
    test "$(fdtget -l "$dtb" "$keys" | tr '\n' ' ')" = 'power home '
    test "$(fdtget -t u "$dtb" "$keys/power" linux,keycodes)" = 116
    test "$(fdtget -t s "$dtb" "$matrix" compatible)" = mediatek,kp
    test "$(fdtget -t s "$dtb" "$matrix" clock-names)" = kpd
    read -r type spi _ < <(fdtget -t u "$dtb" "$matrix" interrupts)
    test "$type $spi" = '0 73'
    dtc -@ -I dts -O dtb -o "$dtb.keys.dtbo" "$here/dts/a31-keys.dts"
    fdtoverlay -i "$dtb" -o "$dtb.keys" "$dtb.keys.dtbo"
    test "$(fdtget -l "$dtb.keys" "$keys" | tr '\n' ' ')" = 'power home '
    test "$(fdtget -t u "$dtb.keys" "$keys/power" linux,keycodes)" = 116
    test "$(fdtget -t u "$dtb.keys" "$keys/home" linux,keycodes)" = 114
    test "$(fdtget -t u "$dtb.keys" "$keys" mediatek,long-press-mode)" = 2
    test "$(fdtget -t u "$dtb.keys" "$matrix" interrupts)" = '0 73 2'
    test "$(fdtget "$dtb.keys" "$matrix" interrupt-parent)" = "$(fdtget "$dtb" /mmc@11230000 interrupt-parent)"
    mv "$dtb.keys" "$dtb"
    rm "$dtb.keys.dtbo"
    ;;
  verify)
    python3 "$(dirname "$0")/a31_66_pmic_reset.py" --vmlinux "$2/vmlinux"
    for symbol in a31_keypad_probe mtk_pmic_keys_probe; do
      grep -E "[[:space:]][tT][[:space:]]$symbol$" "$2/System.map"
    done
    grep -aFq 'mediatek,kpd-hw-init-map' "$2/arch/arm64/boot/Image"
    grep -aFq 'A31 button reset' "$2/arch/arm64/boot/Image"
    ;;
  *) echo 'expected configure, dtb or verify' >&2; exit 2 ;;
esac
