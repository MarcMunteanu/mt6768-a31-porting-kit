# Resume checkpoint
- Last kernel tested on hardware: 3e739d7, built in fork run 51852802079.
- Best hardware result: the CT-015 image runs eMMC, second-stage recovery init, USB and an adb shell (CT-016).
- Blockers: 6.6 freezes at about 30 s, probably because Linux turns off vdram2 (CT-018); there is no display; the
  recovery program crashes with signal 11.
- Next: flash the CT-018 image (4f8b01c0cf20, release claude-turbo-20261226-ct018-clock-dram) once the owner approves. When adb
  connects, run "adb shell stop recovery" first: TWRP could mount /data with 6.6. It must stay up past 60 s.
- Then port the display (MediaTek DRM and the ea8076g command-mode panel).
- Do not enable DVFSRC without a voltage review.
- Build in the MarcMunteanu fork while the Mouhamad10 artifact quota is exhausted.
- Do not test the Android ramdisk: it can format /data.
- Open: 4 GB and 6 GB memory validation, stock pinctrl nodes for S2MU106, Freebuff pstore work not reviewed.
- A complete boot, display and Android are not verified.
- Read every step in steps/ and update CHANGELOG.txt with each change.
