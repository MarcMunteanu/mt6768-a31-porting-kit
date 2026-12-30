# CT-063 - charger mode (2026-12-30)
- 1c8fa35: the kernel does not start the heartbeat with androidboot.mode=charger. Next: image 74 from its CI build, see [CT-063](steps/20261230T173000Z-CT-063-charger-mode-heartbeat.md).

# CT-062 - both branches joined (2026-12-30)
- Merge b70dda4. CT-057 to CT-060 mean different work on each side, see [CT-062](steps/20261230T163000Z-CT-062-join-owner-branch.md). The test phone works and has image 73.

# CT-059 — local build tools operational
- Rootless LLVM18.1.8 runs here; targeted ARM64 MT6358 key object compiled and compiled reset masks verified. See Guide0056/CT-059 for logs, package pins and SHA. No full integrated Image/boot yet; preserve physical-test STOP. Archives retain old source trees, current native source remains available.

# CT-058 actual CI result
- Owner repository builds enabled by current user instruction. Integration52490393737 failed before any step; no runner or logs. Need visible Actions annotation to identify platform startup blocker. Do not repeat blind builds or count CT-057 as accepted. See CT-058/Guide0055.

# CT-057 update — 2026-12-29
- Implementation 616718ffd06c4c9cd2f242dd24289ee1c330d9e4: MT6358-only reset masks repaired; focused local tests9/9 passed. Full cumulative CI NOT run: fork writes return403. No corrected artifact or boot image, no physical-reset verification.
- Pre-change source reference: checkpoints/claude-before-mt6358-reset-20261229-da6bf7f. This does not guarantee device recovery.
- Continue via [CT-057](steps/20261229-CT-057-mt6358-reset-repair.md); keep the phone-testing STOP below. Preserve previous hardware progress.

# Resume checkpoint
- Rule for every step: SYNC-POLICY.md (commit, journal, push to both repositories, `[skip ci]` on the main one).
- The test phone hung with image 70 (CT-054). It works again since 2026-12-29 and has image 73 now (CT-061). Do not flash images 68 to 70. Audit and required changes: CT-055 and CT-056 (button reset is off since image 30).
- Newest on the phone: image 75 (7c6ae89), Android runs, Bluetooth switches on (CT-065). Pairing and charging switched off not tested.
- Before CT-064, last kernel tested on hardware: f78c25a, built in fork run 52144923111 (CT-053, image 70 589e7f32, no timer, for the owner; Wi-Fi to be joined). Before: 6eca83a, built in fork run 52139347174 (CT-052, image 67 9183ff4f; images 68 02ed2e89 and 69 9b20cc34 = the same kernel without the timer, for the owner; the Wi-Fi fix in 69 did not load, see CT-053). Before: 0445f64 (image 66), e7c371a (image 65), 5e4f5ae (image 64), 927e8ad (image 63), 0673525 (image 62), 7d33f0f (image 61 c9387d4c).
- Best hardware result: TWRP is visible and responds to touch under 6.6.144, with eMMC, USB and an adb shell (CT-027). It reads the battery and charges slowly (CT-029). Brightness can be changed (CT-030). All eMMC writes can be blocked until reboot (CT-032).
- Linux 6.6 stays up with the CT-018 image (release claude-turbo-20261226-ct018-clock-dram); 176 s measured.
- Android 16 starts its services and adb on 6.6 (CT-037). The restart loop of that test is solved in CT-038.
- The Trustonic driver works: the daemon starts and keymaster answers (CT-035, CT-036).
- Wi-Fi starts with Android and finds networks (CT-048); joining one is not tested.
- Missing: fast charging, sound judged by ear, telephony, real suspend.
- Do not stop or restart TWRP on 6.6: adb was lost each time. Run "twrp set tw_screen_timeout_secs 0" to keep the screen on.
- Recovery images have f2fs and ext4 disabled, so /data cannot be mounted.
- From CT-033, "adb reboot recovery" on 6.6 starts the 4.14 TWRP with the log preserved. Older images returned to 6.6.
- Battery monitor built from 3111443 and packaged (CT-028, release claude-turbo-20261226-ct028-battery).
- CT-028 tested: readings are correct, charging stops after 80 seconds because of the charger watchdog.
- CT-029 built from 7f4a33a and packaged (release claude-turbo-20261226-ct029-charging).
- CT-029 tested: charging continues past 80 seconds. The boot partition can be written from 6.6 (read back equal).
- IMEI and calibration partitions are backed up on the owner's computer (nine partitions, verified). Never publish them.
- Android 16 draws with the Mali GPU on 6.6 (CT-038, bde8587, run 51997928877). In the 600 s test system_server stopped at NetworkStatsService because of the BPF labels; solved in CT-039: Android opens its setup wizard, then restarts because it cannot remove a checkpoint file. In CT-040 the boot completes and the phone falls asleep without waking up. In CT-041 the desktop and Settings work, slowly, while adb keeps the phone awake.
- CPU frequency works (CT-045, b6f9cb6, fork run 52021077562).
- The test /data is on zram1 (CT-046).
- Without modem modules the test script hides the radio HAL and stops the modem services (CT-047). With them (from image 61) it does not.
- Modem (CT-049): the cause of the hangs is VMODEM. The modem writes 0 (0.5 V) to 0x15a6 3 ms after HS1; a31_ccci_compat puts 0x28 (0.75 V, from LK) back. Its voltage table in the SPM (0x1000f000) has zeros in the first five entries; who fills them in 4.14 is open. Modules load in post-fs from image 61, and the modem starts by itself.
- Telephony (CT-051): rild needs /dev/umts_* (CONFIG_MTK_SRIL_SUPPORT in 4.14). Ported in a31_sril.c and tools/a31_66_modem.sh; image 62: rild and the modem exchange messages, then rild restarts the modem and it stays off (settings file with one digit, no /efs). image 63: the modem comes back, GSM network received, SIM ABSENT in both slots. Next: test with a SIM known to work.
- Sound (CT-050): image 60 plays through the SMA1303 (48 kHz, 16 bit) at volume 0, PCM at real speed, both temperature flags good. Next: listen to it.
- Do not enable DVFSRC without a voltage review.
- Build in the MarcMunteanu fork while the Mouhamad10 artifact quota is exhausted.
- With the write block on, "adb reboot recovery" does nothing. Use "adb reboot".
- Do not test the Android ramdisk without mmc_block.a31_readonly=1 and a31_66_android_ramdisk.py: without the Trustonic driver Android would probably have /data wiped (CT-031).
- Way back to Android: 4.14 boot image 844c53c5, from the backup of 2026-12-06. Not tested again since then.
- Open: 4 GB and 6 GB memory validation, stock pinctrl nodes for S2MU106, Freebuff pstore work not reviewed.
- A complete Android boot is not verified.
- Read every step in steps/ and update CHANGELOG.txt with each change.
