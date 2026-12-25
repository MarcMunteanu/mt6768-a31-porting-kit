# Resume checkpoint
- Last kernel tested on hardware: 95d1783, built in fork run 51777218406.
- Best hardware result: CT-012 runs eMMC, second-stage recovery init and the USB controller on SM-A315G (CT-013).
- Blockers: the PC sees no USB device, there is no display, and the recovery program crashes with signal 11.
- CT-013 on hardware: I2C works and the MUIC switch was already on USB, so that was not the cause (CT-014).
- Next: flash the CT-014 image (e9e25dbdf9a2, release claude-turbo-20261225-ct014-usb-session) once the owner approves,
  watch USB on the PC, and look for
  "A31 forced device session" and "A31 usb state" in the log.
- Then port the display (MediaTek DRM and the ea8076g command-mode panel).
- Do not enable DVFSRC without a voltage review.
- Build in the MarcMunteanu fork while the Mouhamad10 artifact quota is exhausted.
- Do not test the Android ramdisk: it can format /data.
- Open: 4 GB and 6 GB memory validation, stock pinctrl nodes for S2MU106, Freebuff pstore work not reviewed.
- A complete boot, display, USB and Android are not verified.
- Read every step in steps/ and update CHANGELOG.txt with each change.
