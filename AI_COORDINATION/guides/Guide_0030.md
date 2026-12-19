# Guide 0030 — A315F dynamic reservations

[Previous](Guide_0029.md) · [64350fcdb615f0282c0765744952236036d14ffe](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/64350fcdb615f0282c0765744952236036d14ffe) · [Preflight #147, 50548588879](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50548588879) · [job 155972293434](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50548588879/job/155972293434) · [bundle 17335327176](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50548588879/artifacts/17335327176)

One authored implementation pushed this interval, one accepted for offline diagnostics, zero pending or failed this interval. Strict total 17/20 from Guide 0029's 16. The existing [range helper](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/f2b64a2656a80fd727b58d600a6a4dc0f6a05f48) and test relocations are part of this one integration, with no separate credit. Hardware acceptance remains blocked.

CI passed 81 discovered tests and four placement tests, full Image and module validation. Locally ran the four placement and thirteen helper tests. Verified ZIP sha256:1df11e1c624b26447b5d82112e143ff01b0a2ca3e40cee3a6d2895e3a97d2a9a and internal SHA256SUMS. Recomputed a315f-placement.json from the extracted Image, .config and dt/mt6768-a315f-reserved.dtb and matched the complete report. Reproduce from repo root with B set to the extracted bundle directory.

```sh
(cd "$B" && sha256sum -c SHA256SUMS) || exit 1
PYTHONPATH=tools python3 - "$B" <<'PY'
from pathlib import Path
import json, sys
from a31_66_a315f_placement import verify
b = Path(sys.argv[1])
r = verify((b/'Image').read_bytes(), (b/'dt/mt6768-a315f-reserved.dtb').read_bytes(), (b/'.config').read_text())
assert json.loads(json.dumps(r)) == json.loads((b/'a315f-placement.json').read_text())
print(r['dynamic_layout']['no_fit'])
PY
```

Five of six requests fit independently after excluding all fixed reservations including ramoops, effective Image, stock compressed ramdisk and DT table. No simultaneous allocation or bootloader fixups assumed. The only no-fit is ion-carveout-heap (0x9000 bytes aligned to 0x1000), starting at or above 0xc0000000, beyond declared RAM [0x40000000, 0x7e605000). CI warns on this known blocker and rejects new failures. No reservation was moved or removed.

Compared the private [A315FXXU5DXJ1 reference](../../sources/a31-stock-boot-a315fxxu5dxj1.json) after matching boot and DT hashes. Stock has identical RAM and ION geometry. SSPM and SCP agree. CONSYS sizes differ (stock 0x440000, candidate 0x400000), as do Wi-Fi (0x300000 vs 0x410000) and the SSMR/ZMC arrangement. Do not copy legacy CMA sizes blindly.

Repeated Guide 0028 private packaging twice. Identical 33554432-byte boot-v2 outputs with SHA256 35d7f6e316e386cd767dda55b4cb8673e60c198414d91f9430128265bb1d5c6d. Independently recovered exact Image, original compressed ramdisk and candidate DT. No binary published.

Next inspect pinned consumers and compare the running A315F firmware-adjusted FDT RAM banks and reserved nodes against the static input. Confirm simultaneous allocation, early module delivery, storage, display and boot chain acceptance before controlled tests. No physical boot, signing or Android compatibility verified. DO NOT FLASH.
