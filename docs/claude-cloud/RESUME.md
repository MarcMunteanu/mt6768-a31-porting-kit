# Resume checkpoint
- Last kernel tested on hardware: 95d1783, built in fork run 51777218406.
- Best hardware result: CT-012 runs eMMC, second-stage recovery init and the USB controller on SM-A315G (CT-013).
- Blockers: the PC sees no USB device, there is no display, and the recovery program crashes with signal 11.
- Next: flash the CT-013 image (77fc750aa4ac, release claude-turbo-20261225-ct013-usb-path) once the owner approves,
  watch USB on the PC, and look for "A31 usb path" in the log.
- Then port the display (MediaTek DRM and the ea8076g command-mode panel).
- Do not enable DVFSRC without a voltage review.
- Build in the MarcMunteanu fork while the Mouhamad10 artifact quota is exhausted.
- Do not test the Android ramdisk: it can format /data.
- Open: 4 GB and 6 GB memory validation, stock pinctrl nodes for S2MU106, Freebuff pstore work not reviewed.
- A complete boot, display, USB and Android are not verified.
- Read every step in steps/ and update CHANGELOG.txt with each change.
