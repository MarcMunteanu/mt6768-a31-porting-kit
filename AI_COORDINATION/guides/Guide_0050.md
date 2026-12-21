# Guide 0050 — A315F legacy ramoops layout compatibility, v4 pending validation

[Previous](Guide_0049.md). The owner supplied effective read-only ramoops parameters from the working 4.14.186 Atrocious V6-public0 kernel. Private capture and boot payloads remain outside the repository. The normalized geometry and pinned GPL source provenance are in sources/a31-6.6-ramoops-layout-evidence.json.

One coherent implementation is authored in this batch; cumulative ARM64 CI and candidate packaging are pending. Accepted total remains 29 after Guide6. No physical logging or boot success is claimed.

The native 6.6 layout differs from Samsung's dump, console, bootloader-console, ftrace, pmsg order. Add an explicit A315F DT opt-in and reject any marked geometry other than the observed address 0x4d010000, span 0xe0000, record 0x1000, console 0x40000, ftrace 0x1000, pmsg 0x10000, memory type 0, ECC 0 and flags 0. This produces 79 dump slots, console at 0x4d05f000, preserves the second console 0x4d09f000..0x4d0df000 without mapping or writing it, and places pmsg at 0x4d0e0000. Ftrace reader compatibility is not claimed because the old per-CPU flags were not captured. Native unmarked device behavior stays unchanged.

The first-stage DT retains all other properties, the full no-map reservation and the FDT header reservation map. The source transformer rejects allocation-order/anchor drift and duplicate application. The cumulative workflow patches and compiles actual source-locked fs/pstore/ram.c, checks its marker and linked ramoops_probe, and includes the source diff and DT report in the checksummed bundle.

Local verification passed 85 existing general tests and 28 helper tests, including a compiled C allocator probe with -Wall -Wextra -Werror, exact old/new address assertions, preservation of the bootloader interval, wrong-board rejection and nine invalid-geometry rejections before allocation. This does not prove that the device reaches ramoops initialization or preserves memory across reset.

Next: inspect the cumulative run for this commit; repair actual failures before acceptance. Verify matched artifact hashes, source/DT reports, Image marker, boot packaging twice and private payload round-trip. Keep the v3 EROFS ramdisk profile and all verification flags unchanged. Deliver v4 only after those gates pass. The reported reset root cause remains unknown; v4 targets diagnostic readability, not a guaranteed boot cure.
