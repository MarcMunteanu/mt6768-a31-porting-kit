# CT-058 — restore CI in owner's repository

Parent checkpoint: e1d7fe25acce659b799fef47a017a50a0760679e. User authorized using their own repository instead of depending on a read-only fork.

- Reuse the existing A31 B-Turbo integration push trigger on a31-6.6-claude-turbo. No duplicate build workflow or manual dispatch.
- Supersede the old fork-only/[skip ci] policy with owner-repository builds.
- Persist the actual compiled MT6358/key gate output in reports/a31-mt6358-compiled-reset.txt. An incorrect vmlinux table still fails the step.
- No kernel functionality changed in this CI routing update. CT-057 implementation remains pending cumulative CI and artifact inspection.
- No new image, no flashing, no physical reset or device recovery claimed. Existing pre-change source checkpoint remains available.

CI run/result: inspect the push run for this commit. This note records launch intent, not build success.


## Actual push result
Commit 8fb51fe5fa7f931913947ea70d1c5cb96cf142d9 triggered owner-repository Actions:
- Integration [52490393737](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/52490393737): failed before execution. Job162386793080, no runner name, steps=[]; no compile/test steps ran.
- ELF audit52490393697: failed before execution, job162386792000, steps=[].
- Parallel gates52490393756: startup failures in matrix jobs; no acceptance evidence.
Job log retrieval returned BlobNotFound. The connector cannot retrieve the top-level check annotation endpoint; the precise platform rejection reason has not been read. Do not claim billing, exhausted minutes, policy, compiler or source failure without that reason.

The fork write403 is no longer a build dependency. Next required input: the owner's visible Annotations message on the integration run. Once the Actions startup issue is resolved, rerun the existing failed jobs instead of manufacturing another commit/build. CT-057 remains pending full cumulative acceptance. No new boot image or hardware test.
