# Guide 0041 — Native DMA-BUF system heaps linked

[Previous](Guide_0040.md). Implementation [10dd46f739a211636ca0336a307ec775c3611869](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/10dd46f739a211636ca0336a307ec775c3611869). [Preflight #157, 50588965361](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50588965361) passed. Job 156098408698. [Bundle 17351527926](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50588965361/artifacts/17351527926).

One implementation authored, pushed and accepted for cumulative linkage. Zero pending or failed this interval. Strict total 25 after Guide 6. No hardware credit.

The #156 config enabled the DMA-BUF heap framework but disabled its native system and CMA heaps. The Image had no system_heap_create, system_heap_allocate or system_uncached_heap_allocate symbols. Enable CONFIG_DMABUF_HEAPS_SYSTEM before existing native storage olddefconfig. Retain the existing source lock. Check the final config, linked functions and registration names in the complete build.

CI passed 83 discovered tests, nine placement tests, cumulative Image and module checks. Downloaded bundle ZIP SHA256 738ccccc45396aacab85c0917d88f086d583b883be3e9234e3cc6a082cef1d03, verified internal SHA256SUMS, matched manifest commit, confirmed all three functions in System.map and both heap names in vmlinux. The final A315F DTB is unchanged from #156; 11 staged modules remain. Image SHA256 b3ce756078a556abdc68a039b1085010a9a20a205b899bf7417f19bb94de9e3e.

Expected native heap registrations are system and system-uncached. /dev/dma_heap device creation and actual allocation are runtime checks. This change does not implement legacy /dev/ion ioctls, MediaTek multimedia heap semantics or secure heaps. Do not treat it as proof that the existing vendor graphics stack works.

Remaining boot readiness work includes the A31 VCOREFS firmware adaptation, vendor memory ABI and module compatibility, and live reservation ownership from Guide 40. Physical boot remains unverified. No flashable release is published.
