# CT-046 - Compressed /data in the Android test

Status: **more memory free on SM-A315G, still slow**. No kernel change: same kernel as image 33 (b6f9cb6).

## Cause
With image 33 the test `/data` filled 690 to 750 MB of the ordinary RAM disk, out of 3.3 GB. Android turns on its zram swap
(2.9 GB) only after `sys.boot_completed`; that already works on 6.6.

## Change
`/data` is on `zram1` (2 GiB, lz4), made by the test script in the ramdisk. `zram.num_devices=2` replaces `brd.rd_size`.
The Android file contexts give `zram1` the same label as a RAM disk, so no SELinux rule changes. The real userdata stays
unmounted and the write block stays on. The `discard` option is in the fstab, but `mount` does not list it.

## Test of image 34, `1394d6be97de010b978712b31f983ce7e37168621820718731387c9adb3d9e37`
Same six samples after `boot_completed` for both images; the values are from the last one, about 100 s after the boot.

| | 33 | 34 |
|---|---|---|
| Memory for `/data` | 750 MB | 490 MB (807 MB stored) |
| MemAvailable | 576 MB | 989 MB |
| All tasks stalled on memory since the start | 9.0 s | 5.1 s |
| Major page faults | 328580 | 126782 |
| Screen enabled | 268 s | 287 s |

The start was 20 s slower. The phone was warmer (more temperature limit) and an old log stream of the test before was
still running, so the cost of the compression is not known. One run each.

## Next limit
- `SpeechMessengerNormal` in the audio HAL opens the missing `/dev/ccci_aud` up to 190 times per second. With the copy in the
  kernel log this is 173,000 of 494,000 log lines.
- `com.android.phone` does not complete its start without a modem; Android restarts it every 17 to 30 s.
- "El proceso system no responde" still appears (a broadcast timeout), load 24.
