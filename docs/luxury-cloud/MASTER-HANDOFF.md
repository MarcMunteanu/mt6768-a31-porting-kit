# LUXURY — Claude Cloud Engineering Master Handoff
2026-12-24 | Active branch a31-6.6-b-turbo | verified baseline a92397835c3a437d90ef9ec054a5457b187b4d6b

## Binding instructions (override historical instructions below)
Cloud only: use authorized GitHub API/connector and GitHub-hosted Actions runners. No user laptop, WSL, local phone, Codespaces or local builds. Ephemeral hosted runner workspace is permitted. Never ask for confirmation for ordinary scoped code edits, tests, commits or documentation; stop for destructive changes, missing authorization, physical flashing or costs outside authorization. Never publish secrets, PATs, private logs or personal identifiers. Use fresh repository-scoped credentials via secure integration; revoke previously exposed tokens. This repository is public. A genuinely private resume file must live in a separate access-controlled private repository approved by the owner; a hidden directory is not private. Until available, maintain sanitized public checkpoint only.

## Autonomous execution protocol
B: fetch HEAD, read actual source, diagnose, implement, commit, verify CI, fix failures. B-Turbo: parallel independent investigations and patches; serialize ref updates, use optimistic concurrency and reconcile competing changes. B-Turbo 100X: batch independent work, targeted tests first, cumulative build at dependency boundaries, cancel obsolete runs only when no evidence is lost. No cosmetic commit inflation. Continue while session/tool budget permits; persist state before stopping. Never claim ongoing work when execution stops.
For each work item assign ID, base SHA, dependency IDs, exact files, hypothesis, implementation, test and acceptance. Use isolated agent branches when other agents write; merge reviewed nonconflicting patches. No force pushes or changes to unrelated projects. Read latest HEAD and CI before each write. If CI fails, inspect first causal error and fix; do not mark cancelled runs passed. Record UTC queue time, start/end, wall duration, conclusion, artifact IDs/digests. Compare real timing; 100X is a name, not benchmark.

## Mandatory durable journal
Maintain docs/luxury-cloud/README.md as chronological index. Every substantive step (including failed experiments) gets docs/luxury-cloud/steps/<UTC>-<task-id>.md with objective, source citations/pins, base SHA, diff paths, implementation, commands executed on hosted runner, test output summary, CI URLs, artifact hashes, result, blockers, next steps. Append index entry and update docs/luxury-cloud/RESUME.md automatically after each batch and before session end. Link code commit SHA from subsequent journal commit; do not attempt self-referential SHA. Preserve previous entries. Record pending CI and update when observed. Do not trigger full kernel build for documentation-only edits; inspect actual workflow path filters. Private continuation, when authorized private repo exists, mirrors sanitized state plus restricted evidence, never credentials. No hidden instructions or undisclosed actions.

## Acceptance and next work
Current 2/12 initial development, not physical readiness. Execute stages 3–8 concurrently where independent, stage 9 after required early hardware gates, stage 10 in parallel for source audit but integrate only after prerequisites, stages 11–12 after dependency closure. For donor audit compare actual Kconfig definitions, Makefiles, source paths, DT bindings, register maps, clocks, reset IDs, IRQs, ABI and firmware; compile selected drivers against pinned ACK. For dynamic DRAM use runtime LK FDT evidence, compare 4/6GB banks and fixed/dynamic allocations, avoid static assumptions. For pstore implement one owner of firmware region with preserved Samsung layout; test duplicate aliases and bootloader console preservation. Audit exact stock DT node names and DTBO fixups. Minimal boot should isolate optional peripherals while retaining boot-critical storage and USB. Package separate diagnostic variants changing one hypothesis at a time; no automatic flash. Reuse exact stock header/ramdisk and verify all hashes. Record physical tester outcomes separately; no claim Android 16/17/18 support before evidence.
Historical sections below are retained for provenance; their old branch, local commands and milestone counts are superseded by this header and current handoff. Never blindly replay them.

## Current engineering snapshot

# LUXURY Kernel — Free Buff engineering handoff
Snapshot: 2026-12-24. Verify latest HEAD and CI before editing.

## Mission
Boot Linux 6.6.144 android15-6.6 ACK ARM64 GKI 2.0 on Galaxy A31 SM-A315F (4 GB) and SM-A315G (6 GB), MT6768. Preserve A31 boot packaging, stock recovery path, and user data. Do not flash automatically. Separate from system-only GSI porting, A41 kernel and universal MT6768 project.

## Repositories
- https://github.com/Mouhamad10/mt6768-a31-porting-kit
- Original branch: https://github.com/Mouhamad10/mt6768-a31-porting-kit/tree/a31-6.6-bringup
- Active branch: https://github.com/Mouhamad10/mt6768-a31-porting-kit/tree/a31-6.6-b-turbo
- Samsung donor: https://github.com/physwizz/A145r/tree/652449d2c4e9e18ec41a3c4277ab8b2230534878 (6.6.92; native MT6768 overlay under kernel/kernel_device_modules-6.6/kernel/configs/mt6768_overlay.config).
- LumiROM public common branch is 4.14.357, not the reported working A32 6.6.118 port. Exact A32 source not located.

## Workflow: B + B-Turbo + B-Turbo 100X
When user says اكمل or كمل: immediately read latest state, implement substantive independent fixes in batches, commit code with corresponding tests, parallelize independent work, wait only at dependency gates, verify CI and correct failures. Avoid cosmetic guard/report-only commits. Never fabricate progress. Do not use exposed tokens; use authorized connector. No automatic background work claims. 100X is a workflow name, not a measured speedup.

## Current state
2/12 development stages, not physical boot percentage. Last confirmed commit a92397835c3a437d90ef9ec054a5457b187b4d6b updates isolation test after 26abf42b2e9fa06b3ec5878ec0400762348a4662 renamed ramoops node and compatible. 4f77d20542362e93fb26548349bc453e887d66c7 fixes disabled FDT status parsing. All three runs for a923978 confirmed success: integration 51611958029, ELF audit 51611953167, parallel gates 51611953113. Timing not returned. No physical V4.4 boot proven.

## Twelve stages
1 ARM64 entry; 2 early diagnostics/pstore isolation; 3 Samsung donor integration; 4 native MT6768 configuration; 5 dynamic DRAM/reserved memory; 6 Samsung pstore/ram console; 7 DTB/DTBO/LK compatibility; 8 clocks/power/interrupts; 9 minimal boot; 10 vendor/GPU/CCCI; 11 integration validation; 12 V4.4 experimental images. First two represent initial development only.

## Evidence and root-cause candidates
V4.3.1 early A31 logo ~3 seconds, green flash, reboot. No verified 6.6 kernel log. Old recovery logs are not new-kernel evidence. A315G recovery live memory 6 GiB from 0x40000000, static stock and experimental DT memory ~998 MiB, LK expands it. Do not hardcode 4/6 GB. Recovery live DT contains mediatek,pstore at /reserved-memory/mblock-15-pstore, base 0x4d010000 size 0xe0000, no-map. Experimental DT has static ramoops at same address; potential duplicate LK reservation not proven. RAM console 0x4d000000 size 0x10000, minidump 0x4d0f0000 size 0x10000. Samsung sec_log 0x46c00000 size 0x200000. ATF protected 0x4ce00000 size 0x160000; never blindly access physical memory. Legacy pstore record 0x1000, console 0x40000, ftrace 0x1000, pmsg 0x10000; preserve bootloader console. Forced ramoops cmdline previously caused old kernel bootloop: do not add it. Recovery pstore empty. Stock and experimental image physical footprints do not overlap ramdisk in offline analysis. EFI MZ vs branch entry is a hypothesis only. Stock node naming differs from normalized experimental DT; audit LK/DTBO targets before changes.

## Relevant code
 tools/a31_66_repack_boot.py (matched bundle repack, stock v2 header, experimental legacy-entry and pstore-isolation profiles); tools/a31_66_ramoops_layout.py (legacy geometry patch); tools/a31_66_first_boot_memory.py; tools/a31_66_pstore_isolation.py; tools/a31_66_boot_markers.py; tools/a31_66_boot_diagnostics.py; tools/a31_66_rtc_dedup.py (FDT parser); tests/test_a31_66_pstore_isolation.py. Workflows .github/workflows/a31-b-turbo.yml and a31-b-turbo-integration.yml. Fetch exact files and source lock before changing. Integration uses nproc, ccache, cancel-in-progress. Do not change original branch accidentally.

## Next concrete work
Compare native Samsung 6.6 MT6768 clocks/pinctrl/EMI/power/GPU/CCCI sources with pinned A31 tree; select compatible code only. Do not copy A14 board-specific panel/camera/charger/TEE config. Investigate runtime LK pstore alias and reserved-memory handling, implement one-owner solution with tests for actual FDT geometry. Audit DTBO fixups and exact stock node names. Build minimal boot variant retaining CPU/MMU/DRAM/PSCI/GIC/timer/PMIC/storage/USB/clocks/initramfs; isolate optional peripherals safely. Keep GPIO validation before camera/audio/fingerprint. Test physical boot with consenting tester and stock boot backup, no format data. Report exact commits, run IDs, conclusions, durations, artifact hashes and blockers.

## Deliverables
Image, vmlinux, System.map, Module.symvers, DTB/DTBO, modules, config, DTS/DTSI, patches, source manifest, SHA256, logs, boot.img and recovery instructions for F/G. Android 16/17/18 compatibility unproven. Never call integration bundle flashable without verified packaging.

## Coordination
Free Buff should work on an isolated branch or submit patches to avoid concurrent conflicting writes. Send concise JSON or Markdown handoff with base SHA, files changed, patch, tests, CI URLs, blockers. Do not share secrets, device identifiers or raw private logs unnecessarily. Ask user before destructive changes.

## Historical engineering handoff (December 18)

A31 LINUX 6.6 — OPENCODE ENGINEERING HANDOFF
Historical evidence through 2026-12-18; refresh all live state before edits.

REPOSITORY
https://github.com/Mouhamad10/mt6768-a31-porting-kit
https://github.com/Mouhamad10/mt6768-a31-porting-kit/tree/a31-6.6-bringup
https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions?query=branch%3Aa31-6.6-bringup
Target ACK android15-6.6 ARM64 GKI; SM-A315F first, SM-A315G separately.
Goal: evidence-backed experimental boot.img, not a claim of physical boot success.

EXACT RESUME POINT
Last directly observed HEAD ed4cb58ddc0384656503580292f3667818b7984d (duplicate unittest discovery basename removed).
https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/ed4cb58ddc0384656503580292f3667818b7984d
ELF audit #3611 SUCCESS: https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50241197654
This is NOT proof of preflight #147 completion.
Helper commit f2b64a2656a80fd727b58d600a6a4dc0f6a05f48: tools/a31_66_dynamic_reservation.py
Tests commit edeebc89faf9e0233d17b85597e3ebf26e297957: tests/test_a31_66_dynamic_reservation.py (six tests).
Old tools/test_a31_66_dynamic_reservation.py removed to avoid duplicate discovery.
Guessed workflow .github/workflows/a31-6.6-source-preflight.yml returned 404; discover actual filename using git ls-files, not guesses.
Read Guide_0029, docs/a31-6.6-ci-progress.md, README and newer guides. Automation may have advanced HEAD; reconcile before editing.
Historical accepted implementation count 16/20, not percentage of physical readiness.

LAST CUMULATIVE BASELINE
Preflight #146 run https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50012698424
Implementation 60d9933e0fcb2de08569165ff621fa4672063112; bundle artifact 17099415666 SHA256 24bae52952bb3ff88e84049bceeef9d51f9e8cf8bee8f8a6013193c7ac708b46 (historical reported digest; verify downloaded representation).
Guide 0029 docs HEAD 135fe679800f98cccdd147f169635654e339f40d.
Private boot-v2 packaging produced two byte-identical 33554432-byte outputs SHA256 4e1a5be628290a26244248eacca844cbe663999dcd17910eb3115bdcf9fc0181. Recovered exact kernel, DTB, original gzip ramdisk, ARM64 init and stock fstab. Stock system expects ext4. No AVB edits. Not flash-certified.
ARM64 legacy placement hint 0x40080000 minus 0x80000 = 0x40000000, 2 MiB aligned; actual bootloader placement unverified.

FOUR REMAINING OFFLINE MILESTONES
17: Dynamic reserved memory. Run existing six unit tests, inspect discovery and actual preflight workflow. Decode actual compiled A315F DTB using existing FDT parser or dtc/fdtget; validate root and reserved-memory address/size cells, enabled nodes, memory banks, fixed reg intervals, size, alignment, alloc-ranges. Existing feasible_ranges evaluates each request independently; do not claim simultaneous feasibility. Distinguish absent memory banks, bootloader-provided reservations, unresolved and impossible allocations. Audit FDT reservation map too. Respect reg precedence and disabled nodes; do not invent addresses. Add malformed-cell and DTB integration fixtures, report deterministic JSON and integrate correct CI. Do not force a pass when data absent. Historical #112 found seven fixed regions and six dynamic/no-reg nodes outside fixed check; remeasure current DTB.
18: Boot chain. Compare exact stock A315F header v2, ramdisk, DTB, page size, offsets, partition capacity, ARM64 Image header and alignment. Assess existing AVB policy and bootloader requirements without changing security. Reproduce package twice, unpack and compare components, record SHA256. Separate offline checks from device-only acceptance.
19: Module delivery. Use same-build Image, vmlinux, Module.symvers, System.map and .config. Check vermagic, exported symbols, CRCs, dependencies, modules.load order, firmware and first-stage availability. Ensure storage providers available before root mount. Inspect vendor compatibility; no fake exports or assumed ABI. Verify module delivery layout against stock ramdisk/vendor.
20: Final hardware integration. Validate storage/display GPIO/pinctrl/clocks/regulators/PMIC, DSI/panel/GPU dependency closure; GPIO prerequisite before camera/audio/fingerprint. Full cumulative build and experimental packaging. Produce recovery/test plan; physical test and stability separate. Do not mark A315G supported from A315F evidence.

HISTORICAL ENGINEERING EVIDENCE (verify repository before relying on it)
#136 cumulative f834e320 run 49818193629; 75 tests. #137 six CMDQ modules; #138 11 modules offline load order; #140 native clocks/PWRAP/PINCTRL/EINT/MMC; #141 stock eMMC/SD SYSIRQ; #142 SD VMCH and pin states; #143 A315F GPIO18 SD detect, shared GPIO9 retained; #144 first-stage eMMC naming opt-in; #145 stock modem dump reservation; #146 ARM64 alignment.
Native storage full link run 49565450105 artifact 16895424297, commit d5a469fb9d06004a5871d7cc4cbf4e4c55a82a49. Native DRM composite run 49591446727, 71 objects; final providers run 49812216834; post-provider closure run 49812813120 (20 objects, 869 imports, zero missing in that audit). These are offline checks, not physical hardware proof. Panel EA8076 1080x2400 CMD, 4 lanes RGB888; stock reset GPIO45, rails GPIO25/153. Mali-G52 Bifrost, not Valhall. Donor MML SoC support not assumed. S2MU106 MFD/MUIC/fuel gauge modules compiled historically. See actual guides for source details.

SOURCE REFERENCES
Use sources/a31-6.6.lock.json as authority; do not replace pins based on this handoff.
https://gitlab.com/mt6768-dev/kernel-6.6.git historical pin 6b8fa3c7e38bbd7e08a5b8cfa49879c34f10b4b2
https://gitlab.com/mt6768-dev/kernel-modules-6.6.git historical pin 7628b5e9c3356a3cc780ff097bb2cddd5db91307
https://gitlab.com/mt6768-dev/mt6768-connectivity-6.6.git historical pin f3da62423e7995232d9b07e22f3827829ee94615
https://github.com/Mouhamad10/SM-A315F.git historical stock pin 7094c6dc05cfe30576d0f01bf0109bcc1c369ed5
https://github.com/ximi-mt6768-gki66/android_kernel_xiaomi_mt6768-k66 (reference only)
https://github.com/Theman-Fromfar/a05m-kernel-6.6 (reference only)
Donor priority: verified A31 > native 6.6 > Samsung 6.6 > MTK 6.6 > selective Samsung 5.10/5.15 references > legacy A31 forward-port. No kernel downgrade.

EXECUTION
Use git fetch, git log, git ls-files and gh run list/view to recover exact state. Read failed job logs, fix first causal error, run targeted tests, review diff, commit and push only intended paths, inspect CI. While build runs perform independent read-only audits. If Copilot is available, ask it to independently review the specific diff and tests; verify suggestions against pinned source. Never claim prior Copilot activity without logs. Do not repeat completed steps. If blocked, report exact command/error and actionable fallback. No force push, reset --hard, or concurrent overwrites. Coordinate existing hourly ChatGPT automation before writes.

DELIVERABLES
Same-build boot.img, Image, vmlinux, System.map, Module.symvers, DTB/DTBO where applicable, modules/modules.load, .config, DTS/DTSI, patches, source manifest, logs, validation reports, SHA256, controlled test and recovery instructions. Record commit/run/artifact IDs and distinguish COMPILED, OFFLINE VERIFIED, PACKAGED, EXPERIMENTAL TEST READY, PHYSICALLY BOOT VERIFIED, STABLE RELEASE. Never claim 100% hardware support before physical tests.