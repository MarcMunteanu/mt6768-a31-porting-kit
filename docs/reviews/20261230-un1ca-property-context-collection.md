# UN1CA property-context input handoff — 2026-12-30

Actual6.6 panic was established in docs/reviews/20261230-a315f-un1ca-v65-pstore.md. Runtime UN1CA property-context files are not in saved-file search or available workspace (the unrelated Realme donor context file is not a valid substitute).

Added tools/a31_66_collect_property_contexts.py: read-only ADB get-state, directory find and exact file reads. No device writes, root request, mount, reboot, policy changes or automatic repair. Selects one accessible root per logical partition to avoid counting system/system_root aliases twice. Produces a local ZIP with source paths/hashes and all duplicate declared prefix/exact entries. Missing groups remain explicitly unknown; matching exact and prefix entries are not treated as duplicates of each other. This is not a complete AOSP policy validator.

5 focused tests passed; complete available general suite274 tests passed. Tests use simulated ADB, not a physical device. No full kernel/boot acceptance or hardware milestone increment. Prior physical-reset, model/ramdisk and data-safety restrictions remain.

User action: extract the collector kit beside adb.exe, use Python3 to run START-WINDOWS.cmd on the tester's same UN1CA environment or recovery with partitions already mounted read-only, and return its A315F-property-contexts-*.zip. Correct duplicate mapping ownership cannot be selected from logs alone; do not delete a random property context or relax SELinux.
