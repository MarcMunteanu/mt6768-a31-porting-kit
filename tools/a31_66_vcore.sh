#!/usr/bin/env bash
# Compile the guarded provider into the cumulative Image.
set -euo pipefail
k=$PWD/source-bundle/kernel-6.6
d=$PWD/source-bundle/kernel-modules-6.6
rel=drivers/soc/mediatek/a31-vcore
stage=$k/$rel
out=$PWD/reports/a31-vcore
mkdir -p "$stage" "$out"
cp "$d"/drivers/soc/mediatek/mtk-dvfsrc{,-start}.c "$stage/"
cp "$d/drivers/regulator/mtk-dvfsrc-regulator.c" "$stage/"
(cd "$stage" && sha256sum *.c) > "$out/inputs.sha256"
python3 tools/a31_66_vcore.py "$stage/mtk-dvfsrc.c" "$out/opp.patch"
python3 tools/a31_66_vcore_lifetime.py "$stage" "$out/lifetime.patch"
cat > "$stage/Makefile" <<EOF
obj-y := mtk-dvfsrc.o mtk-dvfsrc-start.o mtk-dvfsrc-regulator.o
ccflags-y += -DCONFIG_MTK_DVFSRC=1 -I$d/drivers/soc/mediatek -I$d/include -I$k/drivers/regulator
EOF
# Keep MediaTek's matching SIP and DVFSRC declarations local to these objects.
for h in mtk_dvfsrc.h mtk_sip_svc.h; do
  if test -f "$d/include/linux/soc/mediatek/$h"; then
    sed -i "s|<linux/soc/mediatek/$h>|\"$d/include/linux/soc/mediatek/$h\"|" "$stage"/*.c
  fi
done
parent="$k/drivers/soc/mediatek/Makefile"
if ! grep -Fxq 'obj-y += a31-vcore/' "$parent"; then
  printf '\nobj-y += a31-vcore/\n' >> "$parent"
fi
make -C "$k" ARCH=arm64 LLVM=1 -j2 "$rel/"
ld.lld -r "$stage"/mtk-dvfsrc{,-start,-regulator}.o -o "$out/providers.o"
llvm-readelf -h "$out/providers.o" | grep AArch64
llvm-nm --defined-only "$out/providers.o" > "$out/defined.txt"
llvm-nm --undefined-only "$out/providers.o" > "$out/undefined.txt"
for name in mtk_dvfsrc_send_request mtk_dvfsrc_query_info; do
  grep -E " T $name$" "$out/defined.txt"
done
strings "$out/providers.o" > "$out/strings.txt"
grep -Fx mediatek,mt6768-dvfsrc "$out/strings.txt"
grep -Fx dvfsrc-vcore "$out/strings.txt"

if grep -w register_scpsys_notifier "$out/undefined.txt"; then
  echo "unresolved SCPSYS dependency" >&2
  exit 1
fi
grep -Fx samsung,a315f-vcore-verified "$out/strings.txt"
for name in platform_get_irq devm_request_threaded_irq enable_irq disable_irq unregister_die_notifier atomic_notifier_chain_unregister; do
  grep -E " U $name$" "$out/undefined.txt"
done
