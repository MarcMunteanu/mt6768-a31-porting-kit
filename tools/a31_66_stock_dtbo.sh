#!/usr/bin/env bash
# Build the stock A31 overlays from pinned GPL sources, then optionally merge
# them into a 6.6 DTB: a31_66_stock_dtbo.sh STOCK OUT [BASE_DTB PRE_COMPAT_DTB]
set -euo pipefail
stock=$1 out=$2 base=${3:-} before=${4:-}
ready=${5:-}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out"
for rev in r00 r03; do
  overlay="$out/a31-stock-$rev.dtbo"
  cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp \
    -I "$stock/include" -I "$stock/arch/arm64/boot/dts" \
    "$stock/arch/arm64/boot/dts/mediatek/a31/a31_cis_ser_w00_$rev.dts" \
    -o "$out/a31-stock-$rev.preprocessed.dts"
  dtc -q -@ -I dts -O dtb -o "$overlay" "$out/a31-stock-$rev.preprocessed.dts"
  python3 "$here/a31_66_stock_dtbo.py" --overlay "$overlay" --report "$out/a31-stock-$rev-labels.json"
  if [ -n "$base" ]; then
    # Negative control: the tree without anchors must reproduce the failure.
    if fdtoverlay -i "$before" -o "$out/unexpected.dtb" "$overlay" 2> "$out/a31-stock-$rev-before.txt"; then
      echo "stock $rev overlay merged without anchors; review the root cause" >&2
      exit 1
    fi
    cat "$out/a31-stock-$rev-before.txt"
    fdtoverlay -i "$base" -o "$out/a31-stock-$rev-merged.dtb" "$overlay"
    python3 "$here/a31_66_stock_dtbo.py" --base "$base" --overlay "$overlay" \
      --merged "$out/a31-stock-$rev-merged.dtb" --report "$out/a31-stock-$rev-merge.json"
    if [ -n "$ready" ]; then
      merged="$out/a31-stock-$rev-lk-ready-merged.dtb"
      fdtoverlay -i "$ready" -o "$merged" "$overlay"
      python3 "$here/a31_66_stock_dtbo.py" --base "$ready" --overlay "$overlay" --merged "$merged" --report "$out/a31-stock-$rev-lk-ready-merge.json"
      python3 "$here/a31_66_lk_handoff.py" "$merged" --report "$out/a31-stock-$rev-lk-ready-memory.json"
      python3 "$here/a31_66_fixed_vcore.py" "$merged" --report "$out/a31-stock-$rev-lk-ready-vcore.json"
    fi
  fi
done
