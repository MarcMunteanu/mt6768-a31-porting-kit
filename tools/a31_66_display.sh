#!/usr/bin/env bash
# Bring-up display driver that reuses the pipeline left on by LK.
#   configure KERNEL | dtb DTB | verify KERNEL
# This checks compilation and wiring, not a working display.
set -euo pipefail
tools=$(cd "$(dirname "$0")" && pwd)
source=$(cd "$tools/../kernel/a31-6.6" && pwd)
case "$1" in
  configure)
    # The panel must keep the power that LK gave it.
    python3 "$tools/a31_66_fixed_gpio.py" "$2/drivers/regulator/fixed.c"
    tiny="$2/drivers/gpu/drm/tiny"
    cp "$source/display/a31_lk_display.c" "$source/display/a31_brightness.h" \
      "$source/display/a31_display.h" "$tiny/"
    printf '\nobj-$(CONFIG_DRM_A31_LK)\t+= a31_lk_display.o\n' >> "$tiny/Makefile"
    cat >> "$tiny/Kconfig" <<'K'

config DRM_A31_LK
	bool "Galaxy A31 display set up by the bootloader"
	depends on DRM=y && OF && MMU && BACKLIGHT_CLASS_DEVICE=y
	select DRM_KMS_HELPER
	select DRM_GEM_SHMEM_HELPER
K
    "$2/scripts/config" --file "$2/.config" -e DRM_A31_LK
    make -C "$2" ARCH=arm64 LLVM=1 olddefconfig
    grep -qx CONFIG_DRM_A31_LK=y "$2/.config"
    # Fail in seconds here instead of at the end of the full build.
    make -C "$2" ARCH=arm64 LLVM=1 -j"$(nproc)" drivers/gpu/drm/tiny/a31_lk_display.o drivers/regulator/fixed.o
    ;;
  dtb)
    dtb=$2 name=a31-lk-display
    dtc -@ -I dts -O dtb -o "$dtb.$name" "$source/dts/$name.dts"
    fdtoverlay -i "$dtb" -o "$dtb.new" "$dtb.$name"
    test "$(fdtget -t s "$dtb.new" /$name compatible)" = luxury,a31-lk-display
    # Every display clock must be one that the stock node already lists.
    stock=" $(fdtget -t u "$dtb" /dispsys clocks) "
    provider=$(fdtget -t u "$dtb" /mmsys_config@14000000 phandle)
    fdtget -t u "$dtb.new" /$name clocks | xargs -n2 | while read -r phandle id; do
      test "$phandle" = "$provider"
      [[ $stock == *" $phandle $id "* ]]
    done
    mv "$dtb.new" "$dtb"
    rm "$dtb.$name"
    ;;
  verify)
    grep -E '[[:space:]][tT][[:space:]]a31_display_probe$' "$2/System.map"
    grep -E '[[:space:]][tT][[:space:]]a31_backlight_update$' "$2/System.map"
    grep -aFq 'luxury,a31-lk-display' "$2/arch/arm64/boot/Image"
    grep -aFq 'skip-gpio-request' "$2/arch/arm64/boot/Image"
    ;;
  *) echo 'expected configure, dtb or verify' >&2; exit 2 ;;
esac
