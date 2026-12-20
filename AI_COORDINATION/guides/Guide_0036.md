# Guide 0036 — DVFSRC optional IRQ ordering

[Previous](Guide_0035.md)

[8a628cc4c14f01b278c6fa97c3b1dc52b67003c1](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/8a628cc4c14f01b278c6fa97c3b1dc52b67003c1) · [#155 (50581443744)](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50581443744) · [job 156075290876](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50581443744/job/156075290876) · [bundle 17348346979](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50581443744/artifacts/17348346979)

One implementation authored, pushed and accepted for offline IRQ handling this interval. Zero pending or failed this interval. Strict cumulative total 23 after Guide 6.

The pinned driver previously passed platform_get_irq() straight to the unsigned request API and ignored errors. The exact A315F provider node has neither interrupts nor interrupts-extended. Skip lookup in that case. Resolve explicit routes before firmware initialization, propagate errors including probe deferral, and enable a requested line only after child setup.

Host C tests run by tools/a31_66_vcore.py covered absent, standard, extended and combined properties, deferral, zero, busy and success. Full preflight passed 83 general and nine placement tests and the Image/module build. ZIP SHA256 d278af56d9a72bfa6dd8113e6359acce022a3ec6ac2fed1f4eb8bf790b7856da, internal SHA256SUMS verified. Image SHA256 c6cf7d5ef5fab008cf63f1b468dee18150b44d69cd4c33b3e1ec745082cbe65a. Regenerated patch matched, all 68 undefined names from the AArch64 probe resolved against global System.map symbols, and all five linked symbols matched. The final DTB is identical to #154. Both MMC nodes reference phandle 14 and request 700000 microvolts, present at selector 2 in the locked regulator source. No voltage changes.

Next fix unbalanced child and notifier lifetimes on teardown. Verify firmware handoff, vendor init and module paths, and Guide 34 memory evidence separately. No board activation, physical boot or charging result. DO NOT FLASH.
