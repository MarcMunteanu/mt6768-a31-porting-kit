# CT-003 First Linux 6.6 entry on SM-A315G

## Test
CT-002 image (recovery ramdisk, SHA-256 db9fa6b72d118cc6e8ac4967a8b98f059ea4ce74b0dd2dc8523f0897ef17edbe),
written to boot only and read back. The recovery partition was unchanged.

## Evidence
[Log excerpts](../evidence/CT-003-boot-evidence.txt), from ATF, which runs outside Linux:
- No LK watchdog halt this time.
- 14.485 s: ATF saves the kernel information and leaves EL3 for the kernel.
- 14.608 s: ATF rejects call 0x84000050, the Arm TRNG version query made by recent kernels.
- 14.709 to 14.718 s: CPUs 1 to 7 are powered on through PSCI, and each reports ON.

The boot partition held only the 6.6 kernel, so Linux 6.6 started and reached secondary CPU bring-up.

## Not established
- What happened after CPU bring-up. No Linux console text was recovered; pstore was empty.
- Whether the reset about 47 s after start was a crash or the tester's key press. Its status, 0x400, differs from the
  0x6 of the earlier LK halts. The preloader reported that DRAM was not preserved, which can explain the empty pstore.
- Display, USB, storage, recovery userspace and Android. USB did not appear within 65 s.

## Next
Get a Linux log that survives the reset, then find the last initcall reached.
