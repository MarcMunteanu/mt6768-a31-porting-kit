# CT-015 USB switch and session together

## Hardware result of the CT-014 image
- Image e9e25dbdf9a2acedadbe6d86ac95783597afcc16f71a7081b13136e5161cccbf on SM-A315G. Evidence:
  [CT-015-usb-session-console.txt](../evidence/CT-015-usb-session-console.txt).
- The session fix works: PHY 0x6c = 0x3f2f, DEVCTL 0x99 (B device, VBUS valid) and POWER 0xe0 (soft connect on).
- The MUIC switch was open at 13 s (0x70 = 0x0). Windows recorded no USB arrival after the reboot.

## Correction to CT-014
- CT-014 called the CT-013 cause wrong because the log showed the switch already on USB (0x24). That was a mistake.
- Samsung's s2mu106_muic_shutdown() writes 0 to 0x70, so rebooting from TWRP opens the switch.
- The test image restarts in a loop and pstore keeps only the last boot. The likely explanation is that the CT-013 image
  closed the switch in its first boot and the MUIC kept that value, so later boots found 0x24.
- Each image had one of the two fixes: CT-013 the switch, CT-014 the session. Both are needed.

## Change
- a31_66_usb_session.py selects the USB path at boot again and keeps the forced session and the state log.
- Only MUIC registers 0x70 and 0x6d are written. Charging is not touched. There is still no cable detection.
