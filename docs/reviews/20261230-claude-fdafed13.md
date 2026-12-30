# Review: Claude fork fdafed13 — 2026-12-30

Read-only source/build/artifact review. No source merge, flash or device write performed.

## Branch divergence
Owner a31-6.6-claude-turbo: 68a8c14c0a7ddf72d6baf93f022c741455d53fc8. Fork MarcMunteanu/a31-6.6-claude-turbo: fdafed13bb7279ed1a31e5ea5dd0870399be1f65. Four new fork commits since common da6bf7f; owner branch contains a separate series. CT-057 through CT-060 labels were reused independently: identify work by commit/repository, not CT number alone. Do not blindly overwrite or apply both key patchers sequentially.

## New fork commits
- b985c4459ccaeccd0d812e61d4f38c971deb6f2c: correct MT6358 reset bits and log readback; heartbeat-driven emergency recovery; native watchdog .stop operation removed and ping suppressed after lost heartbeat; softlockup panic; test charge cap30%.
- 14e578be230f75c5370b96c28385835f7e54cd14: optional writable sector windows in mmcblk0; pinned F2FS file reservation helper; diagnostic /data mapping and RAM fallback.
- 827e27f4a3e90cbbe873818eb5cca0d4c0802795: two display buffers when LK reserved enough space, fallback to one; GPU fixed frequency484→586MHz at unchanged700000uV (stock table reference). No runtime performance/thermal validation supplied.
- fdafed13bb7279ed1a31e5ea5dd0870399be1f65: compile Bluetooth bt_drv_connac1x and optional ramdisk integration; stop repeated vpud failures. This does not implement hardware video decoding or prove Bluetooth pairing.

## Independently verified latest build
[Integration52632763889](https://github.com/MarcMunteanu/mt6768-a31-porting-kit/actions/runs/52632763889), exact head fdafed13, completed successfully. All four integration runs for these commits report success. Latest logs show270 general tests and28 helper tests passing.
Downloaded integration artifact18192342821 and source-inventory18192752939; ZIP SHA256 matched GitHub digests, ZIP integrity passed. All66 integration-manifest payload hashes matched.
The actual latest vmlinux passes the independent compiled MT6358 table gate: power0x200, home0x100, register0x14c, timeout0x3000. Image includes heartbeat, charge-cap, storage-window and reset-readback code.
Source-inventory exit-code files: Wi-Fi0, Bluetooth0, modem0, sound0. Bluetooth module vermagic matches6.6.144 release, depends on wmt_drv, license Dual BSD/GPL. These are compilation/link results, not radio/audio hardware tests.

## Essential cautions
1. Latest real build emits: A315F physical test blocked by DT RAM map: /reserved-memory/ion-carveout-heap. Integration a315f-placement.json reports independent_fit=false/no_fit for that reservation. Do not declare A315F flash-ready based on green CI.
2. Optional storage window changes the earlier all-eMMC-write-blocked boundary. The reservation helper reads F2FS_IOC_GET_PIN_FILE as a GC failure count. In the actual pinned4.14 file.c, that ioctl returns0 both when unpinned and when pinned with0 failures; show does not independently prove the file remains pinned. A stale raw extent map therefore cannot be assumed to preserve unrelated user data. Do not enable the optional window in the first recovery test. This is a functional data-integrity concern, not evidence that existing data was already corrupted. Default no-window retains blocked writes/RAM fallback.
3. A30% charge cap does not prove timely battery discharge or recovery while USB can supply power.
4. Reset heartbeat/watchdog changes need physical button-reset, heartbeat-loss and watchdog-expiry verification. Existing fork RESUME/manifest still identify image70 as last hardware-tested image; no independent new71/72 hardware evidence found.
5. Display/GPU performance changes should be kept distinguishable from the first reset/USB-recovery acceptance test; unchanged voltage does not establish thermal stability.

## Preserve prior local evidence
The owner's previous local cumulative attempt at source7fe509e failed at kernel/kheaders_data.tar.xz because cpio was missing (step27 exit2,1107.57s). It is not a passing full build. Keep its logs; do not repeat the old build as proof of the newer fork. The fork's passing artifact is newer and independently checked.

## Next integration boundary
Retain verified work from both branches. Reconcile the key fix (one writer plus compiled gate/readback), evaluate heartbeat/watchdog recovery first, preserve read-only diagnostic storage for the initial device test. Resolve A315F RAM/ION blocker and obtain correct private donor/model before producing a controlled-test candidate. No claim that SIM/camera/fingerprint/GPS or other untested v65 graphic rows are fixed.
