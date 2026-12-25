# CT-006 — pinned boot reference availability
Author: ChatGPT continuation.

CT-005 integration 51799930161 failed at Validate pinned A31 boot packaging contract: HTTP 503 on four curl attempts, exit 22. Kernel compilation was not reached. DTBO run 51799930147 failed only at artifact upload; its expected negative LK replay printed the overlap error. Both runs report artifact quota exhausted (recalculated every 6–12 hours).

Changes:
- a5724d5 and c254cd5: copy BoardConfig.mk and bootimg.mk from Galaxy-MT6768/teamwin_device_samsung_a31 revision 9e258903963e491e5668fb6a11ff47983fe023b6, verified source blob IDs 2f031919d021e1db7c632cc46a97077f5a7f47bd and 3f46f8e91c6621d2bfacce9e034bd02cfdfa7333.
- b655fea: integration uses repository copies and retains both git hash-object checks. No kernel or DTB change in CT-006.

Next: verify CI, resolve quota with owner approval before deleting anything, validate CT-004/005 hardware, duplicate S2MU106 and LK bundle relocation. No new physical evidence. Record exact commands, source revisions, diffs, run IDs, durations, sanitized logs, artifact hashes, failures, and next action for every stage. Never record secrets or raw identifiers. Keep journal files synchronized.
