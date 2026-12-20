#!/usr/bin/env bash
# Build the original locked MediaTek BTIF module, without loading it.
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
btif=$device/drivers/misc/mediatek/btif
out=$root/reports/a31-btif-loadable
mkdir -p "$out"
test -s "$kernel/Module.symvers"
test -s "$kernel/vmlinux"
test -s "$btif/Makefile"
test -s "$btif/common/Makefile"
grep -Fq 'btif_drv-objs := mtk_btif.o mtk_btif_exp.o btif_dma_plat.o btif_plat.o' "$btif/common/Makefile"
grep -Fq 'MODULE_LICENSE("GPL")' "$btif/common/mtk_btif.c"
grep -qx 'CONFIG_MODULES=y' "$kernel/.config"
grep -qx 'CONFIG_MODVERSIONS=y' "$kernel/.config"

preserve() {
  local status=$?
  trap - EXIT
  for file in common/btif_drv.ko common/btif_drv.o Module.symvers; do
    if test -s "$btif/$file"; then
      cp "$btif/$file" "$out/$(basename "$file")"
    fi
  done
  if test -s "$out/btif_drv.o"; then
    llvm-nm -u "$out/btif_drv.o" > "$out/undefined.txt"
  fi
  printf '%s\n' "$status" > "$out/build-exit-code.txt"
  exit "$status"
}
trap preserve EXIT

# The upstream nested Makefile prefixes $(src) with $(srctree). For an
# absolute external M= path, supply the real header directories explicitly.
# This changes include lookup only, preserving all compiler diagnostics.
make -C "$kernel" ARCH=arm64 LLVM=1 -j2 M="$btif" \
  DEVICE_MODULES_PATH="$device" CONFIG_MTK_BTIF=m \
  KCFLAGS="-I$btif/common/inc -I$btif/common/plat_inc" modules \
  2>&1 | tee "$out/build.log"
test -s "$btif/common/btif_drv.ko"
test -s "$btif/Module.symvers"
for symbol in mtk_wcn_btif_open mtk_wcn_btif_close mtk_wcn_btif_write \
  mtk_wcn_btif_dpidle_ctrl mtk_wcn_btif_rx_cb_register \
  mtk_wcn_btif_wakeup_consys mtk_wcn_btif_loopback_ctrl \
  mtk_wcn_btif_dbg_ctrl mtk_wcn_btif_parser_wmt_evt \
  mtk_btif_exp_rx_has_pending_data mtk_btif_exp_tx_has_pending_data \
  mtk_btif_is_tx_complete mtk_btif_exp_rx_thread_get; do
  awk -v name="$symbol" '$2==name {count++} END {exit count!=1}' "$btif/Module.symvers"
done
cp "$btif/common/btif_drv.ko" "$out/"
cp "$btif/Module.symvers" "$out/Module.symvers"
llvm-readelf -h "$out/btif_drv.ko" > "$out/elf.txt"
grep -Eq 'Machine:.*AArch64' "$out/elf.txt"
modinfo -F vermagic "$out/btif_drv.ko" > "$out/vermagic.txt"
modinfo -F license "$out/btif_drv.ko" > "$out/license.txt"
modinfo -F depends "$out/btif_drv.ko" > "$out/depends.txt"
modprobe --dump-modversions "$out/btif_drv.ko" > "$out/versions.txt"
python3 - "$out" "$kernel" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, "tools")
from a31_66_wmt_versions import exports, check_imports
out, kernel = map(Path, sys.argv[1:])
release = (kernel / "include/config/kernel.release").read_text().strip()
magic = (out / "vermagic.txt").read_text().split()
if not magic or magic[0] != release or not {"modversions", "aarch64"} <= set(magic):
    raise ValueError("BTIF vermagic does not match the cumulative kernel")
check_imports((out / "versions.txt").read_text().splitlines(),
              exports((kernel / "Module.symvers").read_text().splitlines()))
if (out / "license.txt").read_text().strip() != "GPL":
    raise ValueError("unexpected BTIF license")
PY
(cd "$btif/common" && sha256sum mtk_btif.c mtk_btif_exp.c btif_dma_plat.c btif_plat.c) > "$out/source.sha256"
sha256sum "$kernel/.config" "$kernel/Module.symvers" > "$out/kernel-inputs.sha256"
printf '%s\n' 'Original BTIF compiled and offline module checks passed. Hardware operation unverified.' > "$out/status.txt"
