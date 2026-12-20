# Guide 0037 — DVFSRC lifetime and rollback

[Previous](Guide_0036.md)

[577731504a73370e14f206a780553f75c1cee335](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/577731504a73370e14f206a780553f75c1cee335) · [#156 (50583318861)](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50583318861) · [job 156081060303](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50583318861/job/156081060303) · [bundle 17349071850](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50583318861/artifacts/17349071850)

One implementation authored and pushed, one accepted for offline teardown this interval, zero failed or pending. Strict total 24 since Guide 6. Guides 35–37 cover five implementation pushes plus a source inspection workflow, with three accepted integrations. #152 remains a failed run.

The pinned driver removed only two of four children and left global panic and die callbacks referring to managed memory. The patch keeps the callbacks per device, rolls back a partial registration, unregisters both before freeing the child, quiesces a configured IRQ and removes all four children in reverse order. Regulator allocations follow the child lifetime while config.dev retains the parent OF node.

Run tools/a31_66_vcore.sh via the cumulative workflow with the pinned sources from Guide 35. Apply opp.patch before lifetime.patch in the staged tree. Host C regression tests exercised both notifier failures, attach/remove twice and child teardown with and without an IRQ. The cumulative run passed 83 general and nine placement tests and built the Image and modules.

Verified ZIP SHA256 978678e258c712c0a3c4cf3547eff97557ac9c301c4f7c5ab565bcfbf15bc098, internal checksums, manifest commit, both regenerated patches, seven linked symbols, all 71 undefined names in the AArch64 probe against global System.map symbols, removal of the old singleton symbols, and 11 module files. Image SHA256 3bd0c7a352680738e87062421946c889045b3d4c363e06fed2f64602957637d9. Final A315F DTB identical to #154, opt-in absent.

Next check the A315F firmware VCOREFS contract against pinned stock code, live memory map per Guide 34 and vendor init module paths per Guide 33. Preserve existing voltage limits. No physical unbind, boot or charging test. DO NOT FLASH.
