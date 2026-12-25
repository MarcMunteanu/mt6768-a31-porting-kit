#!/usr/bin/env bash
# Upstream MUSB and T-PHY support for A31 USB device mode.
#   configure KERNEL | dtb DTB | verify KERNEL
# This checks compilation and wiring, not a working USB connection.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
options=(NOP_USB_XCEIV USB_MUSB_HDRC USB_MUSB_DUAL_ROLE USB_MUSB_MEDIATEK MUSB_PIO_ONLY PHY_MTK_TPHY)
check_config() {
  for option in "${options[@]}"; do
    grep -qx "CONFIG_${option}=y" "$1/.config" || { echo "missing $option" >&2; exit 1; }
  done
}
case "$1" in
  configure)
    glue="$2/drivers/usb/musb/mediatek.c"
    # Android writes "musb-hdrc" to the gadget UDC file, so the name must have no suffix.
    test "$(grep -c 'PLATFORM_DEVID_AUTO' "$glue")" = 1
    sed -i 's/PLATFORM_DEVID_AUTO/PLATFORM_DEVID_NONE/' "$glue"
    args=()
    for option in "${options[@]}"; do args+=(-e "$option"); done
    "$2/scripts/config" --file "$2/.config" "${args[@]}"
    make -C "$2" ARCH=arm64 LLVM=1 olddefconfig
    check_config "$2"
    ;;
  dtb)
    dtb=$2 usb=/usb0@11200000 phy=/usb-phy@11cc0000/usb-phy@11cc0800
    test "$(fdtget -t s "$dtb" $usb clock-names)" = 'sys_clk ref_clk src_clk'
    test "$(fdtget -t x "$dtb" $phy reg)" = '0 11cc0800 0 100'
    dtc -@ -I dts -O dtb -o "$dtb.usb.dtbo" "$here/../kernel/a31-6.6/dts/a31-usb-gadget.dts"
    fdtoverlay -i "$dtb" -o "$dtb.usb" "$dtb.usb.dtbo"
    # T-PHY v1 ignores this eFuse cell, but it delays the PHY until the 10 s probe timeout.
    for name in nvmem-cells nvmem-cell-names nvmem-cell-masks; do fdtput -d "$dtb.usb" $phy $name; done
    test "$(fdtget -t s "$dtb.usb" $usb compatible)" = 'mediatek,mt6768-musb mediatek,mtk-musb'
    test "$(fdtget -t s "$dtb.usb" $usb dr_mode)" = peripheral
    test "$(fdtget -t u "$dtb.usb" $usb interrupts)" = '0 97 8'
    test "$(fdtget "$dtb.usb" $usb interrupt-parent)" = "$(fdtget "$dtb" /mmc@11230000 interrupt-parent)"
    test "$(fdtget "$dtb.usb" $usb clocks)" = "$(fdtget "$dtb" $usb clocks)"
    if fdtget "$dtb.usb" $phy nvmem-cells 2>/dev/null; then exit 1; fi
    mv "$dtb.usb" "$dtb"
    rm "$dtb.usb.dtbo"
    ;;
  verify)
    check_config "$2"
    for symbol in mtk_musb_probe musb_gadget_setup mtk_tphy_probe; do
      grep -E "[[:space:]][tT][[:space:]]$symbol$" "$2/System.map"
    done
    grep -aFq 'mediatek,mtk-musb' "$2/arch/arm64/boot/Image"
    grep -aFq 'mediatek,generic-tphy-v1' "$2/arch/arm64/boot/Image"
    ;;
  *) echo 'expected configure, dtb or verify' >&2; exit 2 ;;
esac
