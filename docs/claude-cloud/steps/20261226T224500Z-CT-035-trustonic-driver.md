# CT-035 - Trustonic secure world on 6.6

`tools/a31_66_tee.py` ports the stock Trustonic 410 driver (SM-A315F source 7094c6dc). The 500, 510, 600 and 610
drivers of the 6.6 tree do not fit: 500 needs MCI 1.8 and the A31 has MCI 1.7.

## Changes to the stock driver
- Time, class, freezer, dma-buf, memory map and access checks use the 6.6 interfaces.
- User pages shared with the secure world are pinned with FOLL_LONGTERM. This replaces the stock CMA workaround.
- The GIC number of the interrupt is read from the last parent domain.
- Secure world messages go to the kernel log, at most 50 lines every 5 s.
- Small fixes: a file reference leak, an error code, an unset return value, and an overflow with dma-buf over 2 MiB.

## Test ramdisk
- `/dev/block/ram0` gets the label `userdata_block_device`. The ROM policy only lets `mke2fs` write to that type.
- Android errors are copied to the kernel log.

## First test, SM-A315G, image `4ef6e2648851afabe6bed72a34d8b10994902f5b411875734eadfde8c8f5865f` (d0585ae)
- The driver started in 2 ms. The secure world answered: `410a-V107`, MCI 1.7, interrupt 0x149 (329).
- The label command succeeded.
- Panic at 13.84 s, when the daemon opened its first session: UBSAN array index out of bounds in `nq_session_notify`.
  Cause: the 64-element queue was declared with one element. This is the only array of this kind in the driver.
- The phone started TWRP by itself. 17 partitions are unchanged.
- The log service did not start: init may not look up `/system/bin/logcat`. It now starts through `sh`.

## Second image, not flashed
Built from 33de3c8 (run 51984658858, 9 min 19 s). SHA-256 `adf0b6a29a2ac13a5e615603a12ca39d570bef4fb92bc0528f52544b8520de79`.
Compared with the first image, only the kernel and the test script differ.

## Not verified
Daemon start, keymaster and `/data` in RAM. The stock `tee_sanity` driver is not ported.
