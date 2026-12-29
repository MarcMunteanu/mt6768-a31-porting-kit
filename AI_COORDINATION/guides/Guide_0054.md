# CT-057 — MT6358 reset mapping repair (offline only)

Implementation: [616718ffd06c4c9cd2f242dd24289ee1c330d9e4](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/616718ffd06c4c9cd2f242dd24289ee1c330d9e4).
Parent: da6bf7fdaf27b6024a5d92d252b4455532ea6190. No unrelated hardware changes.

## Recovery reference
Branch `checkpoints/claude-before-mt6358-reset-20261229-da6bf7f` points to the pre-change HEAD.
This preserves source history, NOT an always-available device recovery route. Old images including 65–67 retain the reset defect. Do not label this checkpoint safe to flash or promise permanent availability.

## Change and evidence
- Repair only the MT6358 table in staged drivers/input/keyboard/mtk-pmic-keys.c: power BIT(9), home BIT(8), duration GENMASK(13,12). Other PMICs and global constants remain unchanged.
- Reference: Mouhamad10/SM-A315F, commit 7094c6dc05cfe30576d0f01bf0109bcc1c369ed5, drivers/misc/mediatek/include/mt-plat/mt6768/include/mach/upmu_hw.h; register0x14c, shifts9/8/12. Native source remains pinned to mt6768-dev/kernel-6.6 6b8fa3c7e38bbd7e08a5b8cfa49879c34f10b4b2.
- Exact per-table transform is idempotent and refuses missing, duplicate, partial or incompatible mappings.
- Existing configure step now repairs mapping before targeted key object compile.
- Existing verify step now reads the actual ARM64 vmlinux symbol table and rejects missing, ambiguous or incorrect 48-byte key tables. Other local symbols named mt6358_regs exist (actual image70 also has a 232-byte unrelated table); these are not the key table.
- Rename old DTS-only test so it no longer claims a stuck phone physically resets.

## Tests performed locally
`python3 -m unittest discover -s tests -p 'test_a31_66_*.py' -v` in the focused working snapshot: **9 tests passed** (4 existing key tests +5 new regression tests). This is NOT the full repository suite.
Host C compilation with -Wall -Wextra -Werror evaluates the repaired C table. Exhaustive mode2/time0 replay of all65,536 16-bit register values preserves unrelated bits and enables both real reset bits.
Actual pinned C source was transformed and compared: only MT6358 table changed, second application unchanged.
New compiled gate was run against the actual old image70 vmlinux from artifact17990917091, run52144923111: **correctly rejected old masks**. No corrected full kernel artifact exists yet.
`bash -n tools/a31_66_keys.sh` passed.

## Risk review and acceptance
No boot image generated or released; no flash, data/partition operation, voltage, USB, clocks, charger, watchdog or ramdisk change.
This repairs a diagnosed loss of hardware button-reset configuration; it does NOT establish the original hang cause or guarantee freedom from soft/hard brick.
Actual PMIC readback, long-press reset, watchdog behavior and full cumulative Image build are still required. Do not publish a test boot until these gates are resolved.
Authored: one coherent implementation commit. **Accepted/completed implementation increment: zero** until cumulative CI and relevant artifact inspection pass. Do not revise historical milestone counts from this pending change.

## CI blocker
Fork writes to MarcMunteanu/mt6768-a31-porting-kit returned HTTP403 Resource not accessible by integration on git/trees. Primary-repository writes work.
Per existing SYNC-POLICY, hosted builds remain fork-only; journal push to primary uses [skip ci]. No duplicate or primary hosted build was launched.
To resume: grant this connection repository Contents read/write access to the fork (or have its owner fast-forward the branch to the implementation commit above without [skip ci]). Then inspect the resulting integration run; do not count a pushed commit as CI success.
Phone remains unrecovered per owner. Offline source work is allowed; no device test authorized by this journal.

## User-supplied v65 status image
Retain as user-reported historical context, not a replacement for raw logs. It lists Android/CPU/display/USB/battery progress and partial or untested hardware. The graphic's ~68% is not a measured acceptance result. RAM/device variants, writable storage, daily-use boot and physical-reset safety require their own evidence.
