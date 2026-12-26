# CT-028 Read-only battery monitor

Status: readings work on SM-A315F. Evidence: `evidence/CT-028-battery.txt`.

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

## Build and image
- Commit 3111443, fork run 51948657089, success in 10 min 57 s.
- Image SHA-256 `e06039bbe3fb986996e0fa2cfd4b38411945594df9d99e944284a278f9878c01`, release claude-turbo-20261226-ct028-battery.
- Compared with the CT-027 image, only the kernel and the status of the fuel gauge node differ.

## Hardware result
- Level, voltage and temperature agree with the 4.14 recovery (73 %, about 4.1 V, 23.7 C).
- The battery charged at first and stopped between 66 and 83 seconds. The cause is the charger watchdog, see CT-029.
- The status text was wrong while charging. It is corrected in CT-029.

## Next
Compare level, voltage and temperature with the 4.14 recovery. Charging needs a separate change with current, voltage,
temperature and watchdog limits, and a separate approval.
