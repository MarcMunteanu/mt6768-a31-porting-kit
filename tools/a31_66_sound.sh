#!/usr/bin/env bash
# Sound of the A31: build the pinned donor's MT6768 audio front end, MT6358 codec and sound card, and Samsung's SMA1303
# speaker amplifier converted to this kernel. This loads nothing.
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
stock=$root/source-bundle/a31-stock/sound/soc/codecs
out=$root/reports/a31-sound-loadable
tree=$root/reports/a31-sound-src
rm -rf "$tree"
mkdir -p "$out" "$tree/codecs" "$tree/mediatek"
# The card, its codecs and the PCM streams use ASoC of the kernel image.
for option in SND_SOC SND_PCM IIO NVMEM; do grep -qx "CONFIG_$option=y" "$kernel/.config"; done
cp kernel/a31-6.6/sound/{Makefile,a31_snd_compat.h} "$tree/"
cp -r "$device"/sound/soc/mediatek/{common,mt6768} "$tree/mediatek/"
# Not used here, and kbuild must not read the donor's own makefiles.
rm "$tree"/mediatek/*/Makefile
cp "$device"/sound/soc/codecs/mt6358.{c,h} "$tree/codecs/"
if [ ! -f "$stock/sma1303.c" ]; then
  stock=$root/reports/a31-sound-stock
  mkdir -p "$stock"
  read -r url revision < <(python3 -c 'import json
s = next(s for s in json.load(open("sources/a31-6.6.lock.json"))["sources"] if s["name"] == "a31-stock")
print(s["url"].removesuffix(".git").replace("github.com", "raw.githubusercontent.com"), s["revision"])')
  for file in sma1303.c sma1303.h; do curl -fsSL --retry 5 "$url/$revision/sound/soc/codecs/$file" -o "$stock/$file"; done
fi
sha256sum "$stock"/sma1303.[ch]
python3 tools/a31_66_sma1303.py "$stock" "$tree"
failed=0
make -C "$kernel" ARCH=arm64 LLVM=1 -j"$(nproc)" -k M="$tree" DEVICE_MODULES_PATH="$device" modules 2>&1 |
  tee "$out/build.log" || failed=1
# modpost names only ten missing symbols of each module; list them all.
find "$tree" -maxdepth 1 -name '*.mod' | while read -r mod; do
  object=${mod%.mod}.o
  [ -s "$object" ] || continue
  llvm-nm -u "$object" | awk '{print $2}' | sort -u |
    comm -23 - <(cat "$kernel/Module.symvers" "$tree/Module.symvers" 2> /dev/null | awk '{print $2}' | sort -u) | sed "s#^#$(basename "$mod" .mod): #"
done > "$out/missing.txt"
find "$tree" -maxdepth 1 -name '*.ko' -exec cp -t "$out" {} +
for file in "$out"/*.ko; do
  [ -f "$file" ] || continue
  llvm-strip --strip-debug "$file"
  for field in vermagic depends license; do printf '%s: %s\n' "$field" "$(modinfo -F "$field" "$file")"; done > "$file.txt"
  grep -Fq "vermagic: $(cat "$kernel/include/config/kernel.release") " "$file.txt"
done
if [ "$failed" = 0 ]; then (cd "$out" && sha256sum ./*.ko > SHA256SUMS); fi
exit "$failed"
