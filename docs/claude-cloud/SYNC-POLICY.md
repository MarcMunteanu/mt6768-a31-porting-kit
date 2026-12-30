# Permanent rule: every step goes to GitHub

Set by the project owner on 2026-12-27. After every fix, change, driver, patch, test (good or bad) or packaging change:

1. Keep all relevant source and reproducible changes.
2. Update the changelog, the progress tracker and the sanitized evidence.
3. Make a Git commit.
4. Push it to `Mouhamad10/mt6768-a31-porting-kit`, branch `a31-6.6-claude-turbo`.
5. Build and inspect CI in the owner's repository. Fork synchronization is optional when write access exists.
6. Check the remote commit SHA before going on.

Never leave finished work only on the local computer. Never publish credentials, private device data or private binary inputs.
No force push, no blind merge.

## Hosted Actions: owner repository (updated 2026-12-29)
The owner's current instruction supersedes the old fork-only restriction after the fork returned HTTP403.
- The existing A31 B-Turbo integration workflow may run on `Mouhamad10/mt6768-a31-porting-kit`, branch `a31-6.6-claude-turbo`.
- Push meaningful code/workflow changes normally; do not mark them [skip ci] when validation is required.
- Documentation-only journal updates may use [skip ci]. Avoid duplicate dispatches.
- Keep all compiler, source-pin, artifact and runtime acceptance gates. No other A41/GSI/ROM workflow changes.
- A fork belonging to another owner does not grant this connection write access. Do not use credentials from transcripts or make fork access a build dependency.
- CI success remains offline evidence; no new flash candidate until recovery and physical-reset validation gates are satisfied.
