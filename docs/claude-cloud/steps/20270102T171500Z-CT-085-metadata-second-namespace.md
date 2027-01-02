# CT-085 - /metadata copy without a mount of its own, and a status line

The tester says that image 86 was installed for the start of CT-084. This was not checked with a SHA-256.

## Weak point found in image 86 (by reading, not seen on a phone)
a31_meta.sh kept the copy in its own tmpfs at /dev/a31_meta. Init changes the mount namespace in post-fs-data. If that mount is missing in the second namespace, the directory exists but "ready" does not: mkdir fails, the script ends, and Android sees the read-only /metadata without flags. That gives the RANGING crash. It does not explain why the restart came at exactly 600 s, so it is not proven to be the cause.

## Change
- The copy is a plain directory of /dev, which both namespaces share, as for the fstab copy (image 46). If the mount is missing, it is made again from the same copy.
- a31_wait.sh writes "A31 status CT-085: up system_server preparing metadata flags" every 10 s until Android is complete, at most until 20 minutes. pstore kept only the last 20 s, so a single message at the start was lost.
- The limits of the heartbeat are as before. No change in the kernel, USB, PMIC, LK or device tree.

## Image 87 (not run on any phone yet)
`9d57219cf239f07b5db4dae6791503ba44d1beb9d7022773989841c39f1cde6a`, kernel bundle 50edf97, for testers, no storage window. Only the two scripts differ from image 86.
Tests: the second namespace is in the test of the copy; the same 91 failures on Windows as before.
