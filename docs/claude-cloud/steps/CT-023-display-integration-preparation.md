# CT-023 — display integration preparation (source review)
Baseline CT-021; do not change the running hardware experiment. No new driver compiled or flashed in this step.

## Six tracks
1. DSI status: a31_lk_display.c currently polls BUSY only; this does not prove a panel received pixels. Implement bounded read-only DCS power mode 0x0a and display status 0x09 using verified MT6768 host BTA/RX/ACK sequence. Do not invent MMIO values. Compare before/after first frame; restore host state and serialize with frame transfers.
2. Cold initialization: existing a31_ea8076_transport.c and lifecycle.c already implement stock command groups, calibration and TE enable. Reuse these, not a second command table. Existing dsi-host-handoff and dsi-ulps-result workflows identify LP11 and synchronous error propagation. Need actual native host binding, verified LP11 and exclusive ownership versus LK tiny driver.
3. TE: panel transport sends TE-on but LK driver has no TE IRQ or vblank source. Verify stock pinmux/IRQ and timing before wiring; no synthetic hardware TE claims.
4. Brightness: existing backlight.c reads ID and B7 OTP, builds calibrated ELVSS/brightness/ACL payload. Integrate backlight class only after successful host readback; keep HBM disabled during first validation. Check partial positive DSI writes (currently accepted as success) against actual host return contract.
5. DRM page flip: tiny driver has no vblank callbacks or drm_vblank_init. Inspect atomic helper fake-vblank path and TWRP error logs before attributing -EBUSY to vblank. Current frame completion polls BUSY, not panel acknowledgment. Validate event delivery and framebuffer damage bounds; devm_memremap must reject NULL as well as error pointers. Do not enable concurrent native and LK MMIO owners.
6. Sleep/wake: existing lifecycle serializes operations and invalidates OTP on unprepare; power.c sequences 1.8V then 3.0V then LP11/reset. Review partial regulator rollback and reset descriptor polarity. Do not power-cycle the panel until CT-021 hardware outcome is known.

## Integration dependencies
- CT-021 panel power hardware result -> readback diagnosis.
- Pinned stock/native host source and verified BTA/LP11 -> native panel binding.
- Exclusive host ownership -> TE/vblank, calibrated brightness and lifecycle integration.
- Existing ea8076-combined workflow links four component objects using generated headers from earlier artifacts; confirm availability or regenerate from pinned stock source. It does not register a panel.
- Independently develop DRM event/bounds fixes and shared panel header consistency; merge only after isolated tests.
- Keep CT-021 recovery filesystem blacklist and preserve EROFS support; no Android ramdisk test or flash here.

## Evidence limits
Reviewed current tiny driver, overlay, configure script, display tests, transport, power, backlight, lifecycle, common header and three historical workflow definitions. Historical workflow definitions are not proof of successful runs. Raw pinned donor host code and current hardware readback still need inspection. No claim of physical display success.
