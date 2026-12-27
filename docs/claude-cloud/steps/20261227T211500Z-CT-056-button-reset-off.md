# CT-056 - Linux 6.6 turns off the volume down + power reset

Status: **bug confirmed in the source, not fixed yet, not measured on the phone.** Read-only work.

## The bug
Register `TOP_RST_MISC` (0x14C) of the MT6358:

| Field | 4.14 `upmu_hw.h` | 6.6.144 `mtk-pmic-keys.c` (also mainline) |
|---|---|---|
| volume down reset enable | bit 8 | bit 5 |
| power reset enable | bit 9 | bit 6 |
| hold time | bits 12-13 | bits 8-9 |

- With `long-press-mode = 2` and time 0 the driver writes 0x60 with mask 0x360. That clears bits 8 and 9.
- The preloader logs of images 1 to 13 show 0x304, then 0x325: both bits are on before Linux.
- In every image since 30. CT-042 said that the reset is kept. That was wrong: the logic was checked, the bit numbers were not.
- The preloader reads 0x304 at each logged start, so a PMIC reset should restore the register (deduced).

## What it means for CT-054
- No button reset, no hardware watchdog (CT-055) and no timer: a complete hang may only end without power (deduced).
- When the charger watchdog ends, the cable still feeds the phone and the battery rests (CT-028: 0 and -1 mA).
- Hypothesis: the phone never restarted and still hangs. Not proven. The USB device left at 19:35:28 after key presses, which is not explained.
- Image 28 also lost USB and the timer, because of suspend. It came back after the owner was asked to use the buttons. It had no key driver.
- Next: have the battery disconnected, or leave the phone without a cable until it is empty. Then volume up + power at once, for TWRP.

## Other checks
- `f78c25a..971f804` changes only docs. The kernel in image 70 equals the Image of the f78c25a build, and its built-in config equals the audited one.
- The idle state latency does not overflow: u32 sum 3,000,000,600 us, then s64 ns. It stays above every PM QoS limit.
- Correction of CT-055: memory shortage is weaker as a suspect. The examined page allocation failures in images 28, 30 and 68 are optional
  `GFP_NOWAIT` requests of EROFS, and no OOM kill was found.
- MT6358 supplies: 20 are always-on in 6.6. No needed supply was found that 6.6 can turn off. The low power setup of 4.14 is not ported.

## Fix, after the phone is recovered
Use bits 8, 9 and 12-13 for the MT6358, read the register back, and test the button reset before an image is given to anyone.
