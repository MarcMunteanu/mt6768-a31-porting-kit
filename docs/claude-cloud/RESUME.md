# Resume checkpoint
- Last kernel tested on hardware: 95d1783, built in fork run 51777218406.
- Best hardware result: CT-011 brought up HS400 eMMC and second-stage recovery init on SM-A315G (CT-012).
- Blockers: no USB device controller and no display; the recovery program crashes with signal 11.
- Next: flash the CT-012 image (27ebbcc7c9cc, release claude-turbo-20261225-ct012-usb) once the owner approves,
  then check for USB on the PC. This image also has the S2MU106 fix.
- Then port the display (MediaTek DRM and the ea8076g command-mode panel).
- Do not enable DVFSRC without a voltage review.
- Build in the MarcMunteanu fork while the Mouhamad10 artifact quota is exhausted.
- Do not test the Android ramdisk: it can format /data.
- Open: 4 GB and 6 GB memory validation, stock pinctrl nodes for S2MU106, Freebuff pstore work not reviewed.
- A complete boot, display, USB and Android are not verified.
- Read every step in steps/ and update CHANGELOG.txt with each change.
