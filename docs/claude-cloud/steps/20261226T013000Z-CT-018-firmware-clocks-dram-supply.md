# CT-018 Keep the firmware clocks and the DRAM supply on

## Hardware result of the CT-017 clock test image
- Image ebe06a7ac212fa0f844dfa7c5cadbab91510a7de4f5c7a16476b0097a75cf215 on SM-A315G. Evidence:
  [CT-018-clock-test.txt](../evidence/CT-018-clock-test.txt).
- With unused clocks kept on, 6.6 passed the 21 s point and still answered at 28.9 s. The SSPM did not reset the phone.
- adb closed between 29 and 37 s. This time the status names the hardware watchdog, so Linux stopped running.

## Cause of the 21 s reset
- sspm_sel feeds the SSPM. Linux has no user for it and gates it at 0.53 s. The multiplexer driver does this silently.
- spm_sel feeds the SPM power firmware and was gated the same way.

## Likely cause of the 30 s freeze, not proven
- Linux turns off unused regulators 30 s after boot. vdram2 supplies the DRAM controller node and has no user in 6.6.
- 4.14 leaves vdram2 and va09 on with no user.
- No log line shows it: the kernel cannot print once the DRAM loses its supply.

## Change
- tools/a31_66_always_on.py marks only sspm_sel and spm_sel CLK_IS_CRITICAL in the staged clk-mt6768.c.
- kernel/a31-6.6/dts/a31-always-on.dts marks vdram2 and va09 regulator-always-on. No voltage changes.
- tools/a31_66_always_on.sh applies the overlay and checks that the voltage limits did not change.
- clk_ignore_unused is no longer needed.

## Build
- 4b89559, fork run 51871182170, success in 7 min 45 s. No test options on the command line.
- Image SHA-256 4f8b01c0cf201f7ed54f1db6969a5c946ebf5e940f69e8ee24307b26e9bd4e73.
- Against the CT-016 image only the kernel and the two regulator-always-on properties differ.

## Not verified
- The CT-018 build on hardware. It must stay up well past 60 s.
