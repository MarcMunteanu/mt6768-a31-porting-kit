# CT-065 - Image 75: Bluetooth switches on and stays on

Image 75 (9c9639c8c8ce7e2d9cccd6238b9495f826e9459452c48cfd9c30f307b1971d7f) = code 7c6ae89, fork run 52826944846. Written to `boot` only, with the owner's OK; read back equal, 17 other partitions equal.

Seen on SM-A315G, 2026-12-30:

- `A31 bluetooth: hid the erroneous data reporting commands`, then Android reports state ON. 0 crashes (image 74: every start).
- Switched off and on three times: ON each time, 0 crashes.
- The chip also rejects the vendor commands 0xfe7b, 0xfc2d and 0xfd7d. Android goes on without them.
- com.samsung.android.beaconmanager is enabled again and ble_scan_always_enabled is 1, as before the workaround.

Not proven yet: finding, pairing or playing sound with another device. Charging while switched off is still not tested.

Next, with the owner: pair a headset; switch off without the cable, connect it and wait more than 10 minutes; hold volume down + power.
