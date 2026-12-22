# Guide 0051 — v4.1 diagnostic packaging; reset cause remains unproven

Baseline: [Guide 0050](Guide_0050.md), HEAD afab26e4329d286b53736ec5dc97d1f2a1474b2d and passing cumulative [#164 / 50863947435](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50863947435).

The latest privately supplied tester console explicitly identifies `4.14.186 Atrocious Kernel V:6-public0 #1` repeatedly, spans uptime 884–891 seconds and ends with `userrequested`. Its SHA256 is 1d35b2af36a161fd1bf810b9a563b2dcaf3c34f7afb3a3bee9ff6bfee1242423. The accompanying pmsg is only 48 bytes, SHA256 242e0c9ea72ed16692465248780e08836af668c1d9196c3abf320a211e8bd6e1. Neither establishes a 6.6 crash location. Raw logs remain private. The user's report of failed v4 boots is retained; old logs do not exonerate v4.

## Change

An explicit `--diagnostic-profile v4.1-diagnostics` on the matched stock/bundle packer adds only `ignore_loglevel initcall_debug printk.time=1 log_buf_len=1M a31_diag.version=v4.1` to the known A315F header command line. Default packaging is byte-identical to v4. Unexpected existing arguments, padding, header version or image size are rejected, as is repeated application. No UART address is guessed. No memory geometry, voltage, module payload, AVB/fstab policy, partition or data setting changes. The compiled kernel still contains the v4 ramoops layout marker.

This adds initcall tracing and expands the volatile printk ring from its configured 128 KiB to 1 MiB. It does not make ramoops available before its probe, guarantee RAM retention or fix a proven reset cause. It is a diagnostic candidate, not a boot-loop fix or controlled-test-ready general release.

## Local evidence

88 general tests pass from repository root, including three diagnostic-profile regression tests covering deterministic output, default identity, exact payload/header preservation, malformed header, ambiguous padding, changed command lines and double application. The matched #164 artifact hashes and payload round-trip checks passed. A second independent packaging invocation reproduced v4 exactly before applying the new profile, then reproduced v4.1 exactly. Only 82 bytes in the primary command-line field changed; the full header identity, payloads, boot ID, Image/DT/ramdisk hashes and partition size stayed unchanged.

Private output: 33554432 bytes; SHA256 `70123476c965fb6ab2f9aa77f337a4acdef3305e0e254ea36f23d6ee021d42f7`. Not signed; physical logging and boot unverified. Eleven modules remain separate and unresolved legacy ION/graphics/voltage/vendor integration limitations from Guide0050 remain.

Authored implementation in this batch: one. Accepted additional implementations: zero until cumulative CI and relevant artifact acceptance. Existing accepted count remains 30; do not count this pending change as completed hardware work. The new cumulative run ID/result will be appended after GitHub assigns and completes it.

## Reproduce / next evidence

Use the pinned stock boot, integration #164 bundle and commit e82bc06e1c254130fdf39ffe52b0263163f6154f with `tools/a31_66_repack_boot.py --ramdisk-profile system-erofs --diagnostic-profile v4.1-diagnostics`. Keep private donor binaries out of Git.

For an owner-authorized attempt, collect all pstore files directly in recovery before starting the old Android kernel; record recovery kernel identity, mount status and read-only dmesg if empty. A useful trace must identify 6.6 and/or the `a31_diag.version=v4.1` command line. Do not infer execution stage from the logo or claim the reset is fixed. No automatic flashing, data format, verification bypass or donor redistribution.

Publication: implementation [12241ae02d2d79df5e0ef465d49c30619a4cf9d5](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/12241ae02d2d79df5e0ef465d49c30619a4cf9d5) triggered [cumulative #165 / 51031972317](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/51031972317), still pending at this checkpoint. Local helper suite also passed 28 tests. Actual compiled Image contains all four diagnostic parameter parser strings.

## Final acceptance

Cumulative #165 / 51031972317 completed successfully. Actual job 157558026304 logs confirm 88 general and 28 helper tests, full Image, module linking and integration checks passed. Downloaded integration artifact 17536126888 (166636219 bytes) matches GitHub SHA256 3794d2e4b6fe3832b20db4c8eab0f6ebdcf5b96de2517799609f0fde1e224f70; all 52 internal checksums and manifest commit were verified locally. Its final A315F DTB, ramoops source/layout reports and sources.lock.json equal #164. Its rebuilt Image is not byte-identical (build timestamp differs; other differences were not exhaustively attributed), so no cross-CI bit-reproducibility claim is made.

The delivered v4.1 intentionally retains the exact previously verified #164 kernel/DT/ramdisk to isolate the diagnostic change. Deterministic packaging was verified, not byte-reproducible full kernel compilation. The new cumulative result verifies current integrated source; it does not change the delivered image's manifest provenance. Candidate SHA256 remains 70123476c965fb6ab2f9aa77f337a4acdef3305e0e254ea36f23d6ee021d42f7.

Acceptance supersedes the pending statements above: one authored / one accepted offline diagnostic-packaging implementation, zero pending in this batch; total offline accepted implementations 31 after Guide6. Physical boot/logging remains unverified. Next gate is attributable device evidence, not another blind source patch or a claim that boot-loop root cause is fixed.
