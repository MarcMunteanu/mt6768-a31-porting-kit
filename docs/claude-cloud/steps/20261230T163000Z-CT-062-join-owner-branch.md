# CT-062 - The owner's branch and the fork's branch joined

Merge b70dda4 of 0f11b54 (fork) and 3dc924f (main repository). No force push, no commit of either side dropped. Nothing written to the phone.

- Git found no text conflict, but both sides correct the reset bits of the MT6358. The second script refused the table that the first one had already changed, so the build would have stopped.
- Now one writer: a31_66_pmic_reset.py (owner) corrects the table and checks the compiled one in vmlinux. a31_66_key_reset.py (fork) only adds the register log, and refuses a table that is not corrected.
- The values are the same as in images 71 to 73. The joined code itself has not run on a phone yet.
- Tests on Windows: 287 run. Three cannot pass there (C compiler, path separators, shell paths); two of them fail the same way in fdafed1. Fork CI on Linux has to confirm all.
- CT-057 to CT-060 name different work on each side. Use the commit: fork b985c44, 14e578b, 827e27f, fdafed1; owner 616718f, 8fb51fe, 7fe509e, 68a8c14.
- Open from the owner's review of fdafed1: GET_PIN_FILE does not prove that the reserved /data file is still pinned. Compare its place with the image before every start of an image with a31_window.
- The main repository is not updated yet; that needs the approval of the fork's owner.
