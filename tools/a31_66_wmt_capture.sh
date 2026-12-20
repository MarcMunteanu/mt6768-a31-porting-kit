#!/usr/bin/env bash
# Preserve partial connectivity build evidence without changing build status.
# Call from an EXIT trap that retains the original command's exit status.
set -euo pipefail
out=${1:?expected report directory}
kernel=${2:?expected complete kernel directory}
shift 2
mkdir -p "$out/partial"
test -s "$kernel/Module.symvers"
cp "$kernel/Module.symvers" "$out/partial/kernel.symvers"
if test -s "$kernel/include/config/kernel.release"; then
  cp "$kernel/include/config/kernel.release" "$out/partial/kernel.release"
fi

index=0
for directory in "$@"; do
  test -d "$directory"
  index=$((index + 1))
  dest="$out/partial/provider-$index"
  mkdir -p "$dest"
  if test -s "$directory/Module.symvers"; then
    cp "$directory/Module.symvers" "$dest/Module.symvers"
  fi
  # Top-level composites reveal all missing names even when modpost truncates
  # its diagnostic list. Do not recurse into unrelated source outputs.
  while IFS= read -r -d '' file; do
    name=$(basename "$file")
    cp "$file" "$dest/$name"
    llvm-readelf -h "$file" > "$dest/$name.elf.txt"
    llvm-nm --undefined-only "$file" > "$dest/$name.undefined.txt"
    llvm-nm --defined-only "$file" > "$dest/$name.defined.txt"
  done < <(find "$directory" -maxdepth 1 -type f \( -name '*.ko' -o -name 'wmt_drv.o' -o -name 'connadp.o' \) -print0)
done

python3 - "$out/partial" <<'PY'
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
providers = set()
for path in [root / 'kernel.symvers', *root.glob('provider-*/Module.symvers')]:
    for row in path.read_text().splitlines():
        fields = row.split()
        if len(fields) < 4:
            raise ValueError('malformed symbol table ' + path.name)
        providers.add(fields[1])
objects = {}
for path in sorted(root.glob('provider-*/*.undefined.txt')):
    undefined = {row.split()[-1] for row in path.read_text().splitlines() if row.strip()}
    defined_path = path.with_name(path.name.replace('.undefined.txt', '.defined.txt'))
    own = {row.split()[-1] for row in defined_path.read_text().splitlines() if row.strip()}
    objects[path.relative_to(root).as_posix()] = {
        'undefined_names': sorted(undefined),
        'missing_export_names': sorted(undefined - providers - own),
    }
report = {'schema': 1, 'evidence_only': True, 'objects': objects,
          'module_build_success_verified': False, 'crc_compatibility_verified': False,
          'physical_load_verified': False}
(root / 'linkage-evidence.json').write_text(json.dumps(report, indent=2) + '\n')
PY

# Create the temporary checksum file outside the enumerated directory.
temporary=$(mktemp)
trap 'rm -f "$temporary"' EXIT
(cd "$out/partial" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum) > "$temporary"
mv "$temporary" "$out/partial/SHA256SUMS"
