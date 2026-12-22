# Guide0053 — v4.2 LUXURY log identity and read-only automatic capture

Baseline: [Guide0052](Guide_0052.md), HEAD 83eb9676055716c267082070860345621a4e865e; full cumulative [#167 / 51040678434](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/51040678434) passed. Pinned private LUXURY v4.1 SHA256 264bda355fb73d57cecd64148ab36b9a976f891959a052da0697c5408c4ca05a (owner alias v4.1.1).

## New device evidence

Owner now reports testing LUXURY v4.1.1. Latest console is still byte-identical to preceding captures: SHA256 1d35b2af36a161fd1bf810b9a563b2dcaf3c34f7afb3a3bee9ff6bfee1242423, identifying 4.14.186 Atrocious. The other console contains suspend/wake records through 432 seconds without a 6.6 identity. pmsg is only 144 bytes. No attributable 6.6 failure trace or execution stage is established. Raw files remain private. Unclear collection procedure motivates automatic capture, not a claim that the tester flashed incorrectly.

## Implementation

An opt-in v4.2-luxury-logs profile retains v4.1 verbosity/initcall settings and adds a31_diag.version=v4.2 plus luxury.log_id=LUXURY_A315F_V4_2_K167. K167 identifies the reused, fully validated compiled Image. Only primary boot-header command-line bytes change; all Image/DT/ramdisk/module payloads, load addresses, boot ID and security policies remain intact. A strict upgrade function requires the exact accepted private LUXURY v4.1 SHA and argument bytes; altered inputs are rejected. No Makefile version spoof or kernel binary text patch.

The PC Python ADB collector creates a unique LUXURY_LOGS_v4.2_<UTC>_<random>.zip every invocation. It reads all pstore files, hashes, reader uname/version/cmdline/mounts/dmesg/model/ramoops parameters, and checksum of an existing known non-A/B boot partition path. It does not flash, reboot, mount, clear logs, invoke su, write to the phone or upload files. Commands are fixed or use validated pstore basenames. Binary bytes are preserved. Unavailable reads are recorded without claiming success. Duplicate/excessive/unsafe listings are rejected for capture. Outputs are private and can contain device identifiers.

Only retained pstore containing BOTH the expected Linux LUXURY banner and the exact new token receives MATCHED_V4_2_TEXT. Old 4.14, mixed identities, incomplete markers and unreadable files are explicitly separated; reader/recovery dmesg is never counted as previous-boot evidence. Matching boot partition SHA proves currently written bytes only, not execution. Matching text identifies the candidate, not necessarily the latest attempt. Empty pstore/missing token must not be reported as confirmed success. Legacy recovery decides raw pstore filenames; a kernel-only rename cannot control another kernel's reader. The host capture supplies the requested unique names without fabricating attribution.

## Local verification / pending cumulative acceptance

100 general tests passed, including strict profile upgrade/tamper rejection, byte preservation, classification of both/partial/old/mixed markers, binary preservation, missing/failed reads, unsafe names, checksum-versus-execution separation, independent capture ZIPs and ADB command construction. Existing v4.1 default output behavior is retained. Actual private input was recovered from Library after workspace maintenance and checked against pinned SHA; two v4.2 constructions are identical. Output 33554432 bytes, SHA256 3f6328ff3bb1bc34cf13eb11423aede9aaa2cce73568dfd79eb370d63d8563e5. Image SHA stays 1bd965906f7995edeaaca6cd00e5652318182fbe771f3b679f8236cbcc342f7e, and its native command-line logging prefix is present. No real ADB/physical capture test is claimed.

One coherent diagnostics/capture batch, pending its new cumulative CI; do not add pending changes to accepted ordinary hardware milestones. Existing ordinary count stays 31, with Guide0052 branding tracked separately. New source and tests are included in preflight push filters, without a duplicate manual build.

## Use / next physical gate

Reproduce with a pinned stock/#167 matched bundle and --diagnostic-profile v4.2-luxury-logs, or call upgrade_v42 on the exact accepted LUXURY v4.1 image. Prepare expected.json containing the new boot SHA, kernel release and log_id. Run tools/a31_66_collect_luxury_logs.py --expected expected.json in recovery via ADB, before booting old Android. Windows and Unix launchers accompany the private delivery. It requires Python3 and adb on the PC; this is not a flashable ZIP. A315F only; A315G compatibility remains unverified.

If candidate checksum matches but logs remain old/empty, inspect captured recovery parameters and mounts and the boot chain, rather than repeating blind flashes or claiming an early stage. This solves provenance/capture ambiguity, not a proven root cause of reset. Physical boot and persistent logging remain unverified; previous ION/graphics/voltage/vendor-delivery blockers remain.

## Verified cumulative acceptance and delivery

Implementation da7ad9873b45a92b1af4864dd24cc81b4e89fff4 passed [preflight #168 / 51143569533](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/51143569533). Actual job 157945329988 logs confirm 100 general and 28 helper tests plus full Image/modules and cumulative archive round-trip gates passed. No failed historical run is relabeled. Integration artifact 17583584912 metadata reports SHA256 0dfd39d1348bb5b7370a828ae12a2b411bf140fd20c1c1afa96560302e835489; it was checked inside CI, not downloaded locally for this packaging-only change.

The delivered candidate deliberately reuses the exact accepted #167 compiled Image/DT/ramdisk/module payloads. Local full private-input SHA, decompressed Image hash, header-only diff and deterministic two-upgrade checks passed; those actual delivered bytes have SHA256 3f6328ff3bb1bc34cf13eb11423aede9aaa2cce73568dfd79eb370d63d8563e5. The collector bundle contains the real expected image hash and ID, Windows/Unix launchers, private report/checksum and Arabic instructions. No fake demonstration logs are included. Both CLI captures were exercised with a fake ADB in regression tests; no actual phone/ADB runtime success is claimed.

This supersedes pending statements above: one authored coherent diagnostics/capture batch accepted offline. Ordinary hardware milestone count remains 31; do not count this as new hardware functionality, fixed boot loop or physical logging success. Next gate is a real recovery archive from the tester. If logs remain stale despite matching boot bytes, use the captured reader parameters, mounts and errors to choose the next diagnosis. No repeated blind build or flash is justified by a filename alone.
