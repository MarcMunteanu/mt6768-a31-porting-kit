# CT-047 - No endless retries for the missing modem

Status: **setup wizard without the "system is not responding" dialog on SM-A315G**. No kernel change: kernel of b6f9cb6.

## Cause
6.6 has no modem (ccci) driver yet.
- `com.android.phone` waited for ever in `getService` for `android.hardware.radio@1.4::IRadio/slot1`. The vendor manifest
  declares it, but rild exits after 0.1 s ("Modem boot failure"). Android killed and restarted the app every 17 to 30 s.
- init restarted `ril-daemon` and `ril-daemon1` every 5 s; `cass` and `SMD-daemon` also came back.
- The audio HAL opens `/dev/ccci_aud` every 10 ms and wrote two log lines each time.

## Change (test script in the ramdisk only)
- Before `hwservicemanager` starts, a copy of `/vendor/etc/vintf/manifest.xml` with the seven radio names changed is bind-mounted
  over the original. The vendor partition does not change.
- The four services stop after their first failure.
- `log.tag.SpeechMessengerNormal=S` silences the audio message; the HAL still retries.
- `persist.sys.disable_rescue=true`, so the rescue party does not react if a persistent app fails.
All of this must go when the ccci driver works.

## Tests
- Image 35 `1bf19cd1dbc6308ca7049eb5f2a50cc86cabc0cd14fd27538697d6fece168059`: services and log correct, manifest **not** mounted.
  The command stopped after `mkdir`; the likely cause is the tmpfs mount with `context=`, but no message was kept.
- Image 36 `f7195c78b35afc8336b1272a7e32ff49885765ec560780fc8c63d3acd34ea9f2`: the copy is a labelled file in `/dev`; it is mounted.

| | 34 | 35 | 36 |
|---|---|---|---|
| Screen enabled | 287 s | 265 s | 271 s |
| Starts of com.android.phone | 17 | 9 (test ended early) | 3 |
| Starts of the two RIL services | 230 | 4 | 2 |
| "system" not responding | yes | yes | no |

With image 36 the phone app marks the radio as disabled. Its first two starts were too slow under load; the third stayed.
About 150 s after the boot the CPU was 667 % of 800 % idle. A tap on "Inicio" opened the next page: 49 frames, 3 late,
median 15 ms. The first two minutes after the boot are as busy as before (load 25, 6.3 s of memory stalls).
One run each. The licence page was not accepted.
