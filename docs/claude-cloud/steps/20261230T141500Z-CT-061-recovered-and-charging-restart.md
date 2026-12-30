# CT-061 - The phone is recovered; image 73 restarts while it charges switched off

Read-only test of 2026-12-30 on SM-A315G. Nothing written to the phone. `boot` = image 73 (b3499fa5), recovery, dtbo and vbmeta unchanged.

- The phone of CT-054 works again: images 71 to 73 were started on 2026-12-29, and image 73 logged Android until 2026-12-30 02:48.
- expdb has a start with the clock at 2010-01-01 before those starts, so the phone had lost all power. This fits CT-056, it does not prove it.
- One start of 2026-12-29 is logged as "Long press shutdown".
- Today the battery was empty (0 %, 3474 mV at the start of 6.6). Image 73 started in charger mode (`action=charger`, service `lpm`).
- After 600 s: `A31 diag: no heartbeat for 600 s`, `next boot is recovery`. The 4.14 TWRP started and charges (4 %, about 390 mA).
- So this was not a hang. In charger mode nothing seems to write the heartbeat (deduced from the log).

Next: decide what the heartbeat should do in charger mode, for example a longer time or a writer that starts with `lpm`.
The main repository has nine commits of its owner after da6bf7f and this branch has four, so they must be joined with care.
