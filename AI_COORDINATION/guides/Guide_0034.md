# Guide 0034 — A315F reference FDT comparison

[Previous](Guide_0033.md) · [029e15ad85b3f3fe726ed86d1b85ac5f7c85d31d](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/029e15ad85b3f3fe726ed86d1b85ac5f7c85d31d) · [Preflight #151, 50566151418](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50566151418) · [job 156027423501](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50566151418/job/156027423501) · [bundle 17342306316](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50566151418/artifacts/17342306316)

One implementation authored and pushed this interval. One accepted for offline reference comparison, zero pending or failed this interval. Strict total 21 accepted after Guide 6. The original 20-change milestone is complete.

CI passed 83 discovered tests, nine placement tests, cumulative Image, module and matched input checks. Verified ZIP sha256:82dd84bbb66cc01e427d4c5d01f7d76c52cc4880d9da44769e5bbeb6c0dc7fee, SHA256SUMS, manifest revision and exact reproduction of static_reference_replay in a315f-placement.json.

Compared the private A315FXXU5DXJ1 stock DTB (SHA256 2a8663e228412eed4784156da1afb3edbc8408ec190642b459e54b48efd231a7) against #151. All seven stock fixed reservations matched. Six Samsung log node names use different unit-address formatting. Matching requires agreement with the actual base, size, compatible, no-map and reusable flags. Only ramoops at 0x4d010000 is additional in the candidate. No static fixed conflict was observed. ION still cannot fit. Four separate synthetic FDT memreserve insertions into private test copies correctly detected conflicts with Image, ramoops, compressed ramdisk and DT table.

## Read-only comparison on the existing working A315F

From the checked-out repository with B pointing to the verified extracted #151 bundle, use a local private reference FDT file or pipe the already running phone's readable FDT directly. Keep the raw FDT private. No reboot, installation or flashing is needed. If the OS denies access, record that limitation. Do not change permissions.

```bash
set -eo pipefail
adb exec-out cat /sys/firmware/fdt | python3 tools/a31_66_a315f_placement.py compare-fdt "$B" - > a315f-memory.json
```

Review the JSON only. The report restricts output to bank geometry, counts, candidate identifiers and placement results. Confirm the reference device separately because MT6768 compatibility cannot distinguish phone models. The solver evaluates the candidate dynamic requests in place of the reference dynamic requests and retains additional fixed firmware exclusions. This does not predict actual Linux allocation order or bootloader changes. A legacy map cannot certify the new handoff.

Next compare real firmware banks and mblocks and obtain A315F vendor module paths and init directives. Physical placement, module delivery, hardware operation and boot chain acceptance remain unverified. DO NOT FLASH.
