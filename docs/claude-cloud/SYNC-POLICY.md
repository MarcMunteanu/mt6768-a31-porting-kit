# Permanent rule: every step goes to GitHub

Set by the project owner on 2026-12-27. After every fix, change, driver, patch, test (good or bad) or packaging change:

1. Keep all relevant source and reproducible changes.
2. Update the changelog, the progress tracker and the sanitized evidence.
3. Make a Git commit.
4. Push it to `Mouhamad10/mt6768-a31-porting-kit`, branch `a31-6.6-claude-turbo`.
5. Synchronize the fork `MarcMunteanu/mt6768-a31-porting-kit`.
6. Check the remote commit SHA of both before going on.

Never leave finished work only on the local computer. Never publish credentials, private device data or private binary inputs.
No force push, no blind merge.

## Hosted Actions: zero on the main repository
- Builds run only on the fork.
- The last commit of every push to the main repository has `[skip ci]` in its message. GitHub then starts no push workflow.
- Code: push the code commit to the fork alone, so that it builds. Then add the journal commit with `[skip ci]` and push both to the main
  repository and to the fork.
- After each push, check that the main repository has no new run.
