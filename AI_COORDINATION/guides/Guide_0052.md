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
