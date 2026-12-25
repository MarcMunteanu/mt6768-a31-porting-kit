# CT-002 LK reservation halt

## Physical evidence (SM-A315G, 4 GB, bootloader A315GXXU5DXJ1)
- Two 6.6 images were tested: v3, then CT-001 (ffa31c1) with the recovery ramdisk.
- Neither reached Linux. No 6.6 log exists, and the hardware watchdog reset the phone about 34 s after power-on.
- The expdb partition holds 18 consecutive resets for each image, all at one LK address per image:

| Image | LK pc | Meaning from disassembling the installed LK |
|---|---|---|
| v3 | 0x4c40288e | generic platform halt, the panic path |
| CT-001 | 0x4c45c54a | endless loop at the end of reserved_memory_conflict_check() |

- CT-001 therefore got past the v3 halt. The v3 address does not name the caller, so the overlay merge as its cause is an inference supported by this change, not proven.

## Root cause of the second halt
LK compares each direct child of /reserved-memory with its own blocks and loops forever on any overlap.
Our ramoops@4d010000 covers exactly mblock-15-pstore, which LK adds itself. Replaying the check with the
live map finds only this conflict in both 6.6 DTBs and none in the working 4.14 DTB.

## Change
- tools/a31_66_lk_handoff.py moves the same node, byte for byte, to the DTB root. Linux 6.6 probes it there,
  and LK's no-map node keeps the memory reserved.
- tools/a31_66_donor_boot.py applies the move when packaging. The kernel Image is unchanged, so no rebuild was needed.
- The DTBO workflow repeats the LK check on the released DTB (must fail), the moved DTB and both merged DTBs (must pass).

## Limits
- The integration bundle still holds the old layout; only the packager applies the move.
- The LK map was recorded on one 4 GB unit during a recovery boot.
- Later LK checks, kernel entry, ramoops probing at the root and physical boot are not verified.
