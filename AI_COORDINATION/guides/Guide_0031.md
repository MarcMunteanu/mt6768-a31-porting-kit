# Guide 0031 — A315F joint reservation check

[Previous](Guide_0030.md) · [f34ea8b84248e521e4b984ead3b63a315eb98e1b](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/f34ea8b84248e521e4b984ead3b63a315eb98e1b) · [Preflight #148, 50554262085](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50554262085) · [job 155990003362](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50554262085/job/155990003362) · [bundle 17337253257](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50554262085/artifacts/17337253257)

This interval has one authored implementation, one pushed, one accepted for static validation, zero pending and zero failed. Strict total 18/20. The physical test gate remains blocked.

Cumulative CI succeeded with 81 discovered tests and six placement tests including contention, alignment padding, fixed exclusions and a case requiring a different ordering. Locally 19 tests passed. Compared the solver with exhaustive position enumeration on 10,000 seeded small maps with up to four requests. No discrepancy.

Verified ZIP sha256:f946b83cf887323c8f8193df1b372cfd109cadec5a40ff0a49ec7d4670518914 and SHA256SUMS. Replayed the Guide 0030 check against #148 and independently checked each interval against the actual DT sizes, alignments, permitted windows, banks, other placements, fixed reservations including ramoops, and Image, ramdisk and DT loads. Image SHA256 944e3a844c00742c8be9668c28891f9faf8ee575bcb53ba97cdc6ac0afc5e067. DT unchanged from #147.

The joint_model in a315f-placement.json gives this possible layout. Ends are exclusive. The model does not write addresses into the DT or predict Linux allocation order.

| Request | Start | End |
|---|---|---|
| CONSYS | 0x43000000 | 0x43400000 |
| SCP | 0x44000000 | 0x44300000 |
| SSPM | 0x44300000 | 0x44810000 |
| SSMR | 0x4e000000 | 0x5e000000 |
| Wi-Fi | 0x5e000000 | 0x5e410000 |
| Configured 16 MiB CMA model with conservative 16 MiB alignment | 0x5f000000 | 0x60000000 |

ION remains outside declared RAM. The gate now checks the exact stock constraint before emitting the existing warning. The compatible literal mediatek,ion-carveout-heap was absent from the built Image, vmlinux and bundled modules. This cannot exclude generic reserved-memory processing or external consumers. Keep the node intact.

Next compare firmware-adjusted banks and mblock exclusions against this static model using sanitized A315F runtime evidence. Verify first-stage provider availability and separate module delivery independently. No physical boot or ROM compatibility established. DO NOT FLASH.
