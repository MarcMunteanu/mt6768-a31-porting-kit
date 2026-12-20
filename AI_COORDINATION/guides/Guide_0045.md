# Guide 0045 — Five-agent batch and WMT provider repair

[Previous](Guide_0044.md). Batch commit25d6c3a05590995bec38771fc689c06ea204d5a8 ran [preflight#160](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50611554588). It failed. Strict accepted device implementation count remains25. New native UART and WMT work remains pending cumulative acceptance.

Five coordinated tasks produced a native MT6577 UART configure/link gate, original WMT/connadp module builds with imported CRC validation, a hash-gated stock ION iosys_map callback adaptation with host tests, a sanitized stock DRAM selector, and conservative live-memory checks. The ION/voltage helpers do not implement complete drivers or authorize voltage activation. Fifteen helper tests passed locally and were added to CI.

#160 built the full Image and connadp.ko. WMT failed real modpost on absent BTIF and display notifier providers. The log lists ten missing symbols and suppresses four under normal modpost reporting. Do not label inferred suppressed names as captured object evidence. No diagnostic or security gate was disabled.

The repair builds original btif_drv.ko from the locked four-source Kbuild, and original standalone mtk_disp_notify.ko from the MediaTek DRM directory using its explicit single-module target. The notifier owns real blocking chains; it does not produce display events or activate the full DRM driver. Its original blanket warning downgrade is overridden with -Werror.

Then build original WMT against kernel, connadp, BTIF and display notifier Module.symvers. The checker rejects duplicate symbol ownership, validates every imported CRC and derives required dependencies from imported providers. Preserve failed objects and complete symbol reports through an EXIT trap while retaining the original error status.

Compiler-cache restore/save is split so successful compilation results remain reusable when a later module acceptance gate fails. Cache entries still validate compiler content and all ccache inputs. No failed module is accepted through the cache.

Repair CI result is pending at this commit. The prior baseline#159 remains accepted only for its documented scope. A kernel-to-first-stage-init/logging experiment differs from complete graphical Android boot. Legacy ION multimedia IOVA/compat/custom ioctl integration, A31 firmware VCOREFS adaptation, display delivery and actual logging/storage remain unfinished. Do not publish private FDT, vendor or ramdisk payloads.
