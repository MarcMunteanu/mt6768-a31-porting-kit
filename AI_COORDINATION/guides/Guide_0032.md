# Guide 0032 — A31 flat module staging

[Previous](Guide_0031.md) · [ac02f3a4fa233dc533f004ab3ea899a90cc2c591](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/ac02f3a4fa233dc533f004ab3ea899a90cc2c591) · [Preflight #149, 50559901111](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50559901111) · [job 156007832714](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50559901111/job/156007832714) · [bundle 17340025889](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50559901111/artifacts/17340025889)

One implementation authored and pushed this interval, one accepted for offline staging. Zero pending and zero failed this interval. Strict total 19/20. Device loading remains unverified.

The host depmod graph used extra/ paths that do not exist beside the archived objects. Preserve this graph for diagnostics and ship a flat modules/ directory including modules.dep, modules.load, modules.alias and modules.softdep. All 11 objects must match the exact bytes indexed by depmod. Unknown alias targets, unreviewed soft dependencies and order mismatches fail staging. No change to kernel signing policy, stock ramdisk or vendor partitions.

The cumulative Image and module build passed including the archive round trip. Ran python3 tools/test_a31_66_module_order.py locally and in CI. A local negative test changed irq-dbg.ko after indexing and staging rejected it. Verified ZIP sha256:ffa271a5b094b50e69d278405947ccd79e73d4e0f9d151e647ce6fbf9a3a46d0, SHA256SUMS and head_commit. Independently read .modinfo in all 11 modules, matched five aliases, release strings and all declared dependencies. All ten depmod edges have providers earlier in modules.load.

Replay from the extracted bundle root with Bash and binutils.

```bash
set -eu
sha256sum --quiet -c SHA256SUMS
cmp modules.load modules/modules.load
sed 's|extra/||g' staging-modules.dep | cmp - modules/modules.dep
while read -r module; do
  readelf -p .modinfo "modules/$module"
done < modules/modules.load
```

Next verify how the A315F vendor init selects a release-specific path and which modules are safe to load. Do not replace existing vendor indexes or autoload the entire diagnostic set. The stock first-stage ramdisk contains no modules. Firmware RAM fixups, ION, physical provider probing and boot chain acceptance remain open. DO NOT FLASH.
