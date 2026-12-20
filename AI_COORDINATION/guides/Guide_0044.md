# Guide 0044 — WMT internal provider linkage verified

[Previous](Guide_0043.md). [Commit 55bede8124a5b94dfbb44d0efdc13161b2a25a5c](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/55bede8124a5b94dfbb44d0efdc13161b2a25a5c), [cumulative preflight #159](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50600675734) passed.

The pinned ring.c and connectivity_build_in_adapter.c now compile with osal.c in the cumulative workflow. A relocatable link providers.o defines the nine helper references missing from #158. SHA256 31f551da3fba370ba661d760cbde64a5ed12ea5b78ac815c71f877b306e8cde1, AArch64 ELF REL. The remaining 81 undefined names are all present in the exact #159 Module.symvers. These checks do not verify export CRCs for a finished external support module, complete WMT initialization, dependency metadata or device loading.

Inventory artifact 17355823494, ZIP sha256:960ceb464cb3f1050cac8b9033e15b0070772fced68841bdf68d514106c47d8d; bundle 17356490961, ZIP sha256:0c01a009db2dc9103948b6555d4df64e7f3af5a09e0e0c4813d962e65ce3f48a. Both ZIPs matched their GitHub digests, and all internal bundle SHA256SUMS passed locally. No raw vendor binary or live FDT published.

This is one authored probe change with passing cumulative compilation. It does not add WMT to the delivered module set or alter Image ownership. Accepted device implementation total remains 25. The source inventory includes providers.o, defined.txt and providers-undefined.txt under a31-wmt. The delivered earlier module set remains distinct.

Next produce complete WMT module linkage using its original Kbuild, resolve connadp and platform dependencies, and validate modpost and versioned exports against this exact Image. Do not treat symbol names alone as CRC/ABI compatibility. Legacy vendor ION and the A31 VCOREFS firmware service still require implementation. Live FDT geometry is recorded in Guide 40. No physical boot or flashable release.
