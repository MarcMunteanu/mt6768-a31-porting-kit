# Guide 0048 — First reported physical attempt and stale-log attribution

[Previous](Guide_0047.md). Date 2026-12-21. No new implementation or passing build is claimed. Strict accepted implementation count remains 28. Latest cumulative build remains #162.

The owner reports that the experimental 6.6 candidate on a One UI 8 port shows the device logo for about three seconds, then a green screen and restart. Exact file selection is awaiting confirmation. This is a reported failed physical attempt. It does not establish kernel entry, first-stage init or a functioning Linux display driver.

Private console-ramoops contains 29 explicit markers for 4.14.186 Atrocious Kernel V:6-public0 #1, uptime 884–891 seconds and an orderly userrequested reboot. No panic from the 6.6 candidate appears. console-ramoops-2 contains only MediaTek SPM suspend messages at 278–876 seconds and has no kernel release marker. pmsg-ramoops-0 contains Android shutdown messages and no matching 6.6 release. None of the three files identifies 6.6.144 or g6b8fa3c7e38b. Raw logs remain private.

The pinned stock fs/pstore/ram.c allocates two console regions, while native 6.6 allocates one. Stock takes sizes from MediaTek runtime memory information. Thus a recovery kernel using the old layout can expose a different region from the candidate. This is a demonstrated diagnostic mismatch, not a proven cause of reset.

Stock ramoops_probe copies effective mem_address, mem_size, record_size, console_size, ftrace_size and pmsg_size into module parameters after successful registration. Obtain those read-only values from the currently working kernel before selecting a compatible next logging layout. Do not infer all sizes merely from exported file lengths or abuse ftrace storage as padding.

Independent packaging audit regenerated exact v2 SHA256 f515d23e0682bcb9b0578d261f717b03e768c3fb1cc590966ac3f3a8a42a2def. No proven header/DT-table defect was found. Stock and candidate retain text offset 0x80000, ARM64 flags 0xa, load addresses, boot command line and one zero-ID DT entry. The candidate is unsigned and has no copied AVB footer; boot-chain acceptance is unverified. Never copy stale authentication data or disable verification to hide a failure.

The stock first-stage init is a static AArch64 executable with no interpreter. System-only 4.14 compatibility patches do not prove a pre-init kernel reset; partition layout, filesystems and verified-boot requirements become relevant when mounting is reached. Preserve the port unchanged until a trace proves a system-side failure.

Next input is a31-pstore-params.txt from read-only sysfs parameter capture plus identification of the flashed candidate filename. Then align diagnostic logging with the actual reader and validate the resulting candidate. Do not fabricate a causal fix without an attributable trace.
