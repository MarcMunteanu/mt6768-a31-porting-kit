# CT-028 Read-only battery monitor

Status: written from source review, not tested on hardware.

## Purpose
See the battery on 6.6 and find out what the charger does before any charging code is added.

## Facts
- Fuel gauge: S2MU106 at I2C 0x3b on `/i2c@1100f000`. Charger registers: 0x3d on the same bus.
- Level, voltage and current can be read without a write. The gauge keeps its battery model while the battery is connected.
- The battery thermistor is on channel 3 of the SoC converter (`/samsung_mobile_device/battery`, `adc-temp`).
- The 4.14 converter driver returns raw 12-bit values. The 6.6 driver returns millivolts (0 to 1500).
  Used directly with the stock table, the temperature would read far too high. The driver converts back to raw values.

## Change
- `kernel/a31-6.6/power/a31_battery.c`: reads level, voltage, current, temperature and charger status.
  It registers the power supply `battery`, which TWRP uses for its battery display.
- It never writes to the gauge or the charger. A unit test checks this. Interrupt registers are not read, because a read clears them.
- It logs the charger control registers once and the battery and charger status every minute.
- `a31-s2mu106-mfd.dts`: the fuel gauge node is now enabled.
- `tools/a31_66_battery.sh`: builds the driver and `MEDIATEK_MT6577_AUXADC`.

## Next
Compare level, voltage and temperature with the 4.14 recovery. Charging needs a separate change with current, voltage,
temperature and watchdog limits, and a separate approval.
