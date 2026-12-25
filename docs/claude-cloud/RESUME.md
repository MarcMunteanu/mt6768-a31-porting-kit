# Resume checkpoint
- Last verified build: 34c7527 (integration run 51686129415 in the MarcMunteanu fork, success).
- Hardware result: the CT-002 image passed LK, entered Linux 6.6 and brought up all 8 CPUs on SM-A315G (CT-003).
- Next: recover a Linux log. pstore was empty after the reset, probably because DRAM was not preserved.
- Read expdb first after every test; it survives resets and records LK and ATF.
- Do not test the Android ramdisk image yet: it can format /data.
- Also open: duplicate S2MU106 I2C node after the stock merge; move ramoops in the integration bundle itself.
- A complete boot, display, USB and Android are not verified.
- Update CHANGELOG.txt with every change.
