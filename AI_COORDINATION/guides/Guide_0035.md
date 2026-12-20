# Guide 0035 — Guarded MT6768 DVFSRC linkage

[Previous](Guide_0034.md)

Four pushes in this interval. One evidence workflow and three implementation commits, including a failed build and an intermediate probe. Count the corrected integration once, bringing the strict total after Guide 6 to 22. No pending CI for this batch.

- [d57af2514e3069b4d1071580b4f5f051f2c93e68](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/d57af2514e3069b4d1071580b4f5f051f2c93e68) · [#1 (50571100049)](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50571100049) source inspection passed. Artifact 17343436869, SHA256 40a947ce617fd0a0922e0d5c9a6c3243e1735b40c010b5e29a819972aa45e7ca.
- [5d2c057e3b78da452ac97d43009bf144feee6b60](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/5d2c057e3b78da452ac97d43009bf144feee6b60) · [#152 (50571352723)](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50571352723) failed. Kbuild did not descend into the probe.
- [177a3b85548d394fd06f3d100ac14b06e7c402dd](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/177a3b85548d394fd06f3d100ac14b06e7c402dd) · [#153 (50571636341)](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50571636341) passed with temporary registration. Bundle 17344635984 showed register_scpsys_notifier absent from System.map. No linked provider credit.
- [06282125821c33b77109caeb779b390860077483](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/06282125821c33b77109caeb779b390860077483) · [#154 (50573827055)](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50573827055) passed cumulative preflight, job 156051587931. [Bundle 17344353789](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50573827055/artifacts/17344353789) SHA256 cb512da8f272016186e37740a33e24089ab909cc3e92d0564ca38a917b8676a5.

The GPL-2.0 MediaTek sources from https://gitlab.com/mt6768-dev/kernel-modules-6.6 at 7628b5e9c3356a3cc780ff097bb2cddd5db91307 match all three inputs.sha256 entries. Kernel revision 6b8fa3c7e38bbd7e08a5b8cfa49879c34f10b4b2. No descriptor initializes SCPSYS domains. Reject domain use and check firmware indexes before narrowing. Only entries 1 and 3 are populated for MT6768.

Verified 83 general and 9 placement tests, host C guard including sparse and oversized indexes, ZIP and internal SHA256SUMS, identical regenerated opp.patch, AArch64 providers.o with all external names present in System.map, five linked symbols and opt-in string present in Image only. Image SHA256 7b19e9d9d42bbd92ab4d0083de4c3ad8d801ac4bea189cb018e674b830da24fe.

The A315F DT references dvfsrc-vcore for eMMC but has no DVFSRC interrupt. Review IRQ error handling before activation. The pinned MMC driver discards deferred optional regulator lookup errors. Retain existing voltages and leave activation off until firmware startup, notifier lifetime and consumer ordering are verified. Guide 34 memory and vendor module requirements still apply. DO NOT FLASH.
