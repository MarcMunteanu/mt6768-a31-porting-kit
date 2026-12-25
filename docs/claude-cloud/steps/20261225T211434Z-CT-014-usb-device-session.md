# CT-014 USB device session

## Hardware result of the CT-013 image
- Image 77fc750aa4acb31cf66e7e364240a091cbe4ada42127d94981d1536bed0165a5 on SM-A315G. Evidence:
  [CT-014-usb-path-console.txt](../evidence/CT-014-usb-path-console.txt).
- The CT-013 cause was wrong. The MUIC switch was already on the USB path (0x70 = 0x24) and the write changed nothing.
- All nine I2C buses probe, and reads from the S2MU106 on i2c3 work. eMMC still works.
- The PC saw no USB device in the 55 s after the reboot.

## Cause found by comparing the drivers
- Samsung's 4.14 set_usb_phy_mode() forces VBUSVALID, SESSEND, BVALID, AVALID, IDDIG and IDPULLUP. The 4.14 log shows
  register 0x6c = 0x3f2f before the PC enumerates the phone.
- The upstream T-PHY driver sets VBUSVALID and AVALID but forces only IDDIG, and never sets BVALID.
- The vendor 6.6 T-PHY driver forces the same signals for phones, but only when CONFIG_USB_MTK_HDRC is enabled.
- Without a valid session the controller does not connect. The 6.6 register value was not read, so this is not proven yet.

## Change
- a31_66_usb_session.py replaces a31_66_usb_path.py. In device mode the PHY gets the Samsung value.
- The MUIC write is gone. A read-only log at 13 s prints the MUSB, PHY and MUIC state.
- The session is always on. Cable detection must be added with the full MUIC driver. Host mode is not handled.
