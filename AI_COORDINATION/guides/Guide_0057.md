# CT-060 / Guide0057 — V71 controlled test packaging (not hardware validated)

Parent: 7fe509ea83f6d91fd371222401c92528305ca6a7. V71 is being built from the current Claude source, preserving existing USB/platform integration. No new USB driver or PMIC voltage programming.

## Implementation
New tools/a31_66_v71_boot.py consumes a matched compiled integration bundle and a private already-prepared Android diagnostic donor. It requires the corrected MT6358 table inside actual vmlinux, built-in PMIC keys/watchdog, and the parameters present in Image.
The profile forces exactly one of each cmdline setting: restart_after=300, to_recovery=1, stay_awake=1, mtk_wdt.nowayout=1, mmc_block.a31_readonly=1, panic=3. Contradictory donor options are replaced; overflow is rejected; only cmdline bytes change after existing matched-payload packing.
The native watchdog exposes nowayout as a boot-only module parameter (permissions0), so this profile does not require another SoC/USB register patch. This only prevents userspace stopping the watchdog after it has started; it does NOT prove watchdog activation, firmware reset routing or PMIC recovery on the device.
The packaging CLI also rejects donor embedded .ko files whose bytes do not match a module in the same integration bundle. This prevents blindly carrying image65 modules into a rebuilt Image.
Output reports test_ready=false, hardware_reset_verified=false and usb_recovery_verified=false; no automatic release or flashing.

## Tests/evidence
-269 general tests passed locally (262 existing plus7 profile regression tests), including duplicate/conflicting cmdline normalization, unchanged payload bytes, overflow rejection, missing watchdog/key/parameter checks, invalid compiled table rejection, exact embedded-module matching, and runtime-unverified output flags.
-28 helper tests passed earlier in this same local integration attempt; helper sources unchanged.
-No new hosted CI: minutes unavailable per owner. Full local integration run for compiled source7fe509ea83f6d91fd371222401c92528305ca6a7 is still running at this checkpoint. Do not mark it passed before completion.
-One local-snapshot preparation failure occurred at step27: a tracked reports/a31-6.6-board-storage-v2-local.json was absent. Retrieved all tracked reports from exact Git blobs and resumed after already-completed CMDQ configuration. This was not a source/driver fix; failed log retained.

## Donor and runtime gates
Library boot.img (33,554,432bytes, SHA256 af9ef4265e3d15bb0cc3ff8c0b968eeb6da0253db305e37908aa649cfba176f1) is stock4.14.186 with15 ramdisk entries and no Magisk overlay. It is NOT the prepared Claude Android test donor; do not force it through the diagnostic ramdisk transform or pretend it matches the second phone's ROM.
No image65/recovery donor found by filename search in saved files. That search is not proof the owner has no copy elsewhere.
A V71 Android boot cannot be honestly packaged from an unknown/incorrect ramdisk. A prepared matching private donor is needed, then offline packaging checks; physical PMIC reset/watchdog and recovery evidence remains required. The first phone is still unrecovered. No claim of a hard-brick-proof restore point.

## Scope and count
This is one coherent packaging/recovery-profile change. Current cumulative accepted count is NOT incremented merely because it was authored/pushed. SIM, camera, Bluetooth, fingerprint, GPS, charging and suspend status in the user's v65 graphic are not newly validated by this work. Do not claim those fixed without source and device evidence.
