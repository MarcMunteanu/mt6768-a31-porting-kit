# Guide 0040 — Live FDT geometry review

[Previous](Guide_0039.md). Cumulative [#156](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50583318861) remains the latest accepted implementation. Strict count remains 24. This checkpoint adds evidence only.

The user provided the running A31 FDT privately. The sanitized [report](../../reports/a31-live-memory-reviewed.json) contains memory geometry and candidate labels only. No raw FDT, chosen properties, boot arguments or donor binaries are published.

The reference bank spans 0x40000000 to 0x140000000, a 4 GiB region. All candidate dynamic requests have independent free intervals under that reference; the ION request no longer has an independent no-fit result. The unchanged template bank cannot allocate the ION range. Do not replace template RAM with a fixed runtime bank without reviewing bootloader fixups and physical population.

The candidate ramoops and live MediaTek pstore have identical reg values, base 0x4d010000 and length 0xe0000. This is an ownership transition requiring review, not evidence that the addresses should be relocated. The candidate DT table at 0x4bc80000 occupies 152906 bytes inside a 0x80000-byte bootloader DTB reservation, with 371382 bytes spare. Retain conservative conflict diagnostics until ownership and handoff are established.

Ran 16 local placement and reservation tests successfully from the tools directory. An initial root-directory invocation imported a stale scratch copy and failed; no repository code was altered to hide that error. Corrected invocation uses python3 -m unittest test_a31_66_a315f_placement test_a31_66_dynamic_reservation_tool in tools/.

The current Image exports dma_heap_add but no legacy ION driver was found. Native DMA-BUF heap objects require configuration review. The locked stock ion_drv.c consumes mediatek,ion-carveout-heap through RESERVEDMEM_OF_DECLARE and skips the heap if reservation fails. A fitting reservation alone does not implement the userspace ABI.

A14 source audit found its mtk-dvfsrc.c and mtk-dvfsrc-start.c byte-identical by SHA256 to our locked donor. Replacing these cannot adapt A31 firmware. The A14 connectivity and MediaTek DMA heap sources require separate compatibility work. Do not assume A14's modern vendor ABI works with Lumi's 4.14 objects.

Continue with firmware VCOREFS adaptation and memory ABI integration. No new cumulative build was necessary for this evidence checkpoint. No boot or release-readiness claim. DO NOT FLASH.
