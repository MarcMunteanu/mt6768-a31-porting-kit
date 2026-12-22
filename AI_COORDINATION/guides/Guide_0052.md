# Guide0052 — Compiled LUXURY identity, pending CI

Predecessor: Guide0051, implementation 12241ae02d2d79df5e0ef465d49c30619a4cf9d5 / passing cumulative #165 (51031972317); documentation HEAD e87bdabfebab9dfde42770a6bb7345644ffc47aa.

The owner identifies the first tester as A315F and the second as A315G. Neither variant alone explains missing logs. The first tester's supplied console explicitly reports 4.14, not 6.6. Variant-specific DT/firmware compatibility and recovery-reader geometry remain physical gates. Current private v4/v4.1 Image embeds genuine Linux 6.6.144; no version spoofing was used.

Requested branding is `LUXURY KERNEL made by ML`. The boot config now uses CONFIG_LOCALVERSION="-4k-LUXURY-KERNEL-made-by-ML"; CI sets standard KBUILD_BUILD_USER=ML and KBUILD_BUILD_HOST=LUXURY-KERNEL. Upstream VERSION/PATCHLEVEL/SUBLEVEL and source pins are unchanged. The release uses hyphens to retain valid module paths; it preserves the Git suffix and dirty marker. KBUILD_BUILD_VERSION is deliberately left numeric/default to avoid breaking Android proc/version parsers.

The Image and every module must be rebuilt together: do not reuse modules with the previous vermagic. A new post-build gate checks actual compiled banner, exact upstream 6.6.144, branding, generated compile identity and UTS release length <=64. Its JSON is included in the integration manifest/checksum artifact. Android Settings rendering is ROM dependent and cannot be certified before physical boot. This is identity only, not a boot-loop fix or A315G hardware certification.

Local validation: 89 general tests passed, including a gate test accepting native tabbed compile.h syntax and rejecting absent/duplicate banner, wrong upstream version, wrong compile identity, whitespace and excessive release length. The pinned donor's scripts/mkcompile_h was inspected to confirm its tabbed macro format. Full cumulative CI and actual branded Image/module artifact evidence are pending. One authored branding implementation; zero accepted additional changes until these gates pass. Prior accepted total remains 31.

Next: monitor the automatically triggered preflight; verify real artifact identity and all module vermagic, then privately package a clearly named branded diagnostic candidate using the pinned stock and matched new bundle. Do not relabel the old v4.1 binary. Physical logging/boot/reset cause and A315G compatibility remain unverified.

## #166 failure and root cause repair

Commit b2c4436e7d52ce2f14708b51a0e8f3c05ba2631d triggered preflight #166 / 51036749311. Unit tests and full kernel compilation passed, but the newly introduced identity gate incorrectly demanded exactly one banner prefix. The already verified #164 Image actually contains two: temporary `# SMP PREEMPT` and final timestamped `#1 SMP PREEMPT`. The pinned init/version.c and init/version-timestamp.c sources were inspected. The corrected gate requires both matching branded prefixes (exactly two), retains all release/user/host/length checks, and regression tests now use both native banner forms, rejecting either missing banner or duplicated pairs. This repairs the acceptance test, not a kernel runtime failure. #166 remains failed, with zero accepted branding changes. The replacement cumulative run will be recorded after it is assigned and passes.

Repair commit 4aae86a4171f2a12c2fbf251bcff6c7665d6c321 passed all 89 local tests. Its helper/test paths were absent from preflight push filters, so it triggered no A31 full build. The workflow filter is now extended for both branding and diagnostic helpers/tests; the next commit triggers exactly one cumulative validation, not a redundant manual dispatch. None of these pending commits is counted as accepted.

## Verified final result

Corrective/filter commit 019b314a8e8ac70f3fba9e59851106625a2aa18b triggered [#167 / 51040678434](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/51040678434), which passed the entire cumulative preflight. Actual job 157587748000 logs confirm 89 general and 28 helper tests. Image build, corrected two-banner identity gate, module symbols/CRCs, module release checks and remaining cumulative gates passed. #166 remains a failed historical run.

Downloaded integration artifact 17539943368 (166634644 bytes) matches archive SHA256 c90bb7718db80ed9ec06bd42fb5baf1689e8924dad13bba05e0f62f0b99cb0d0. All 53 internal checksums, manifest commit, actual Image banner and compiled identity JSON were checked locally. Real release: `6.6.144-4k-LUXURY-KERNEL-made-by-ML-g6b8fa3c7e38b-dirty`; builder ML@LUXURY-KERNEL. Image SHA256 1bd965906f7995edeaaca6cd00e5652318182fbe771f3b679f8236cbcc342f7e. All eleven delivered modules have this exact release in their ARM64 vermagic; no old module reuse is claimed.

Two independent private matched packaging passes with the #167 bundle and pinned stock boot reproduced identical `a315f-6.6.144-LUXURY-v4.1.img`: 33554432 bytes, SHA256 264bda355fb73d57cecd64148ab36b9a976f891959a052da0697c5408c4ca05a. The existing system-erofs and v4.1-diagnostics profiles are retained. Round-trip payload/config/manifest checks passed. No donor binaries enter Git.

The three source commits b2c4436e, 4aae86a4 and 019b314a form one corrected branding/CI batch, not three new ordinary hardware-integration milestones. Branding is accepted offline; count it separately from the prior 31 ordinary implementation milestones. No pending gate in this branding batch. No physical settings display, A315G hardware compatibility, persistent logging or boot-loop fix is established. The remaining project/device gates from Guide0051 are unchanged. The next required evidence is an attributable 6.6 recovery capture after an owner-authorized A315F test, not another unsupported runtime-success claim.
