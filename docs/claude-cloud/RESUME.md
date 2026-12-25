# Resume checkpoint
- Last verified build: 34c7527 (integration run 51686129415 in the MarcMunteanu fork, success).
- Hardware result: the CT-002 image passed LK, entered Linux 6.6 and brought up all 8 CPUs on SM-A315G (CT-003).
- Next: build and test the CT-004 image, which restarts by software after 15 s so ramoops survives.
- Read expdb first after every test; it survives resets and records LK and ATF.
- Do not test the Android ramdisk image yet: it can format /data.
- Also open: duplicate S2MU106 I2C node after the stock merge; move ramoops in the integration bundle itself.
- A complete boot, display, USB and Android are not verified.
- Update CHANGELOG.txt with every change.

## CT-005 continuation by ChatGPT

CT-005  ChatGPT continuation (not Claude-authored)
  773d6ba / 8895424: bound diagnostic restart to 17 seconds in kernel and guard PID1 lookup with RCU.
  90fe9e3: source-level regression checks for bounds and RCU.
  a463d9e / 40e0f90: require enabled no-map ramoops before LK relocation, with negative tests.
  CI and hardware validation pending; no boot image emitted. Next: inspect integration CI, restore artifact availability, verify CT-004 on hardware, then address duplicate S2MU106 and bundle relocation.

Do not assume new CI success. Preserve root ramoops relocation; do not blindly merge Freebuff's reserved-memory-only assumptions.

## CT-006
Read steps/20261225-CT-006-pinned-boot-reference.md. CT-005 integration failed before compilation (HTTP 503); artifact quota remains. Pinned reference fix b655fea. Verify latest CI before claiming success.
