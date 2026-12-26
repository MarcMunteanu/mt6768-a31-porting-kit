# CT-041 - Android 16 desktop and Settings on 6.6

Status: **seen on SM-A315G** in screenshots taken over adb. The write block was on and `/data` was a RAM disk.

## Correction of CT-040
The phone did **not** turn itself off because of a battery of 0 %. Its kernel log survived and ends with
`PM: suspend entry (deep)` at 400.7 s and `printk: Suspending console(s)`. PowerManager logged `Screen__Off (timeout)` before.
The phone went to sleep after 30 s without a touch and never woke up. The 600 s timer does not run in suspend.
6.6 has no driver for the buttons: Android lists `sec_touchscreen` as its only input device.
Reading 0 % was a real fault of its own, and is fixed.

## Test of image `d0abfd6cc57aaf31bfbcbcfa9bf23dc502e0d08bce4558e60ece127353bb06e8` (kernel df8217d), 2026-12-26
- Before writing: 17 partitions equal, boot and recovery as expected. Hash verified after writing.
- adb set `svc power stayon true` and a long screen timeout at 348 s, so the phone stayed awake.
- `sys.boot_completed=1`; the setup wizard shows its welcome page in Spanish.
- The wizard was skipped with two settings over adb. The launcher then showed the desktop of the ROM.
- Settings opened. Software information shows Android 16, One UI 8.5, kernel 6.6.144 LUXURY KERNEL, SELinux Enforcing.
- Battery: level 99, present, health good, 25 C, USB powered. The status bar shows it. Android turned on zram: 2.8 GB of swap.
- The 600 s timer returned the phone to TWRP. The same 17 partitions are equal after the test.

## Problems seen
- Very slow: load 25 to 30. system_server uses about 1.8 cores and the Play Store 1.2 to 1.6. Half of the frames in Settings
  took more than 48 ms, a tenth more than 850 ms. This was the first start with an empty `/data`; no later start was measured.
- `El proceso system no responde` appeared twice.
- `com.android.phone` fails to start every 20 s, because it waits for `IRadio` and there is no modem driver.
  The IMEI is shown as unknown for the same reason.
- The audio service tries to open `/dev/ccci_aud` about every 10 ms and fills the log.
- No CPU frequency driver, Wi-Fi, sound or buttons. Touch was not tested by hand: the taps were sent over adb.

## Next
Buttons of the PMIC and a block on suspend until waking up works. Then CPU frequency, Wi-Fi, modem and sound.
