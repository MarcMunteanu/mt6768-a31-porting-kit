# Claude cloud engineering journal
Branch a31-6.6-claude-turbo, based on B-Turbo cbb42aa. Newest last.

- **[Permanent sync rule](SYNC-POLICY.md)**, [audit of 2026-12-27](AUDIT-20261227.md), [image manifest](evidence/image-manifest.json).
- [CT-001 Stock DTBO merge and test images](steps/20261224T232427Z-CT-001-stock-dtbo-merge.md): five missing labels fixed; physical boot untested.
- [CT-002 LK reservation halt](steps/20261225T110047Z-CT-002-lk-reservation-halt.md): first physical result; ramoops moved out of LK's way, retest reached Linux, see CT-003.
- [CT-003 First Linux 6.6 entry](steps/20261225T111121Z-CT-003-first-linux-entry.md): all 8 CPUs came up on hardware; later boot stages unknown.
- [CT-004 Log-preserving restart](steps/20261225T112047Z-CT-004-log-preserving-restart.md): software restart keeps ramoops; proven on 4.14, 6.6 test pending.
- [CT-010 S2MU106 duplicate](steps/20261225T195820Z-CT-010-s2mu106-duplicate.md): stock overlay now updates our nodes; CT-004 image written, log pending.
- [CT-011 First Linux 6.6 log](steps/20261225T200319Z-CT-011-first-linux-log.md): /init runs on hardware; eMMC waited for the disabled DVFSRC.
- [CT-012 eMMC works](steps/20261225T201005Z-CT-012-emmc-works-usb.md): storage and second-stage init run on hardware; USB device mode added, not tested.
- [CT-013 USB data path](steps/20261225T205133Z-CT-013-usb-data-path.md): USB controller runs on hardware; I2C and the D+/D- switch added, not tested.
- [CT-014 USB device session](steps/20261225T211434Z-CT-014-usb-device-session.md): CT-013 cause disproved; the PHY now forces the session signals like 4.14, not tested.
- [CT-015 USB switch and session](steps/20261225T214521Z-CT-015-usb-switch-and-session.md): both fixes are needed together; combined, works on hardware (CT-016).
- [CT-016 USB and adb work](steps/20261226T000000Z-CT-016-usb-adb-works.md): adb shell on 6.6.144; image without the timed restart runs until the SSPM resets the phone (CT-017).
- [CT-017 SSPM reset](steps/20261226T003000Z-CT-017-sspm-reset.md): the power coprocessor resets the phone after about 21 s; a clock turned off by Linux causes it (CT-018).
- [CT-018 firmware clocks and DRAM supply](steps/20261226T013000Z-CT-018-firmware-clocks-dram-supply.md): SSPM and SPM clocks, vdram2 and va09 stay on; works on hardware.
- [CT-019 stable 6.6](steps/20261226T015500Z-CT-019-stable-6.6.md): still up at 176 s; the display is the main blocker.
- [CT-020 first display driver](steps/20261226T023000Z-CT-020-lk-display.md): DRM driver on top of the bootloader display; sends frames, screen black.
- [CT-021 panel power](steps/20261226T032000Z-CT-021-panel-power.md): Linux cut the panel supplies at boot; with the fix TWRP is visible on 6.6.
- [CT-023 to CT-026 display hardening](steps/CT-023-display-integration-preparation.md) (ChatGPT): merged in 108335e; that build failed on a type error, fixed in CT-027.
- [CT-027 touchscreen](steps/20261226T122000Z-CT-027-touch.md): new IST40XX driver; TWRP responds to touch on 6.6.
- [CT-028 battery monitor](steps/20261226T124500Z-CT-028-battery-monitor.md): read-only level, voltage, current, temperature and charger state, readings work on SM-A315F.
- [CT-029 charging](steps/20261226T131500Z-CT-029-charging.md): keeps the bootloader's 500 mA charging alive within limits, works on SM-A315F.
- [CT-030 brightness](steps/20261226T170000Z-CT-030-brightness.md): screen brightness control with Samsung's table, works on SM-A315F.
- [CT-031 Android data audit](steps/20261226T180000Z-CT-031-android-data-audit.md): what a first Android boot could wipe, and the way back to 4.14.
- [CT-032 eMMC write block](steps/20261226T190000Z-CT-032-emmc-write-block.md): refuses every write to the internal storage until reboot, works on SM-A315G.
- [CT-033 first Android image](steps/20261226T210000Z-CT-033-android-first-image.md): 6.6 returns to TWRP without buttons (tested); data-safe Android image ready, not flashed.
- [CT-034 Android second stage](steps/20261226T221000Z-CT-034-android-second-stage.md): Android 16 runs init up to late-fs on 6.6, data untouched; Trustonic is the blocker.
- [CT-035 Trustonic driver](steps/20261226T224500Z-CT-035-trustonic-driver.md): the secure world answers on 6.6; the first test panicked and was fixed.
- [CT-036 /data in RAM](steps/20261226T184400Z-CT-036-data-ram-disk.md): Trustonic daemon and keymaster work, Android reaches post-fs-data; the /data format was fixed.
- [CT-037 Android services](steps/20261226T185500Z-CT-037-android-services.md): zygote, surfaceflinger and adb start on 6.6; the display, ION and Mali interfaces are missing.
- [CT-038 graphics interfaces](steps/20261226T200000Z-CT-038-graphics-interfaces.md): Mali, ION, GED and the display manager work on 6.6; Android 16 draws its boot picture.
- [CT-039 one label for BPF files](steps/20261226T211500Z-CT-039-bpf-label.md): system_server restarts solved; Android 16 opens its setup wizard and then restarts because of the write block.
- [CT-040 boot completed](steps/20261226T210500Z-CT-040-boot-completed.md): Android 16 reaches boot_completed on 6.6; battery path and zram fixed, not flashed.
- [CT-041 desktop](steps/20261226T211600Z-CT-041-android-desktop.md): Android 16 desktop and Settings seen on 6.6; slow, no buttons, no wake up from sleep.
- [CT-042 buttons](steps/20261226T220000Z-CT-042-buttons.md): power, volume and touch work in Android 16 on 6.6; the test image no longer suspends.
- [CT-043 to CT-045 CPU frequency](steps/20261227T000000Z-CT-045-cpu-frequency.md): Android 16 changes the CPU speed up to 1.70 and 2.00 GHz, with a limit by temperature.
- [CT-046 compressed /data](steps/20261227T020000Z-CT-046-compressed-data.md): the Android test has about 400 MB more memory; the missing modem is the next limit.
- [CT-047 no modem retries](steps/20261227T040000Z-CT-047-no-modem-retries.md): the setup wizard opens without error dialogs and answers taps.
- [CT-048 Wi-Fi](steps/20261227T020500Z-CT-048-wifi.md): starts with Android and finds networks. Joining one is not tested.
- [CT-049 modem](steps/20261227T080000Z-CT-049-modem.md): stays alive since its core voltage is held at 0.75 V (5 of 5 starts; 0 of 38 without) and starts by itself with Android.
- [CT-050 sound](steps/20261227T081000Z-CT-050-sound.md): Android plays through the speaker path at full speed without errors, at volume 0; nobody has listened yet.
- [CT-051 telephony](steps/20261227T131500Z-CT-051-telephony.md): Samsung's telephony service now talks to the modem; the phone receives a real GSM network (emergency calls only). SIM reading not proved: both slots report no card.
- [CT-052 sleep](steps/20261227T160000Z-CT-052-sleep.md): programs, devices and interrupts sleep and wake up (5 s tests). Real sleep works and the RTC alarm ends it; the modem wakes the phone every 1 to 3 s. Android has not started a sleep by itself yet (image 67).

Plain-text log of every change: [CHANGELOG.txt](CHANGELOG.txt).

- [CT-006 pinned boot reference availability](steps/20261225-CT-006-pinned-boot-reference.md): CT-005 CI failure analysis and download fix; new CI pending.
