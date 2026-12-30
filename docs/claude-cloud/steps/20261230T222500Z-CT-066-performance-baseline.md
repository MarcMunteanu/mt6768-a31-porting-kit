# CT-066 - Performance: first measurements with image 75, GPU to 716 MHz

Measured on SM-A315G, image 75, 2026-12-30, 25 C battery, 35 to 38 C chip:

| What | Result |
|---|---|
| CPU | reaches 1.7 GHz and 2.0 GHz, the stock maximum |
| GPU | fixed at 586 MHz; the stock limit of the MT6768 is 823 MHz |
| Settings, fast scrolling | about 52 images per second, all of them composed by the GPU |
| Storage | 215 MB/s read, 159 MB/s write, 34 ms for each small synchronous write (slow) |
| Memory | 12 app starts read about 1.6 GB of file pages again (refaults) |
| Cold start of common apps | 1.4 to 2.8 s |

- MGLRU: /system/bin/init.mglru.sh of the ROM writes 0 when the memory, rounded down, is below 4 GB. Here it is 3. `device_config put mglru_native lru_gen_config all` turned it on (enabled = 3). The same rounds of starts: 12.7 s for 11 starts and 15.9 s for 12 before, 15.9 s and 15.2 s for 12 after. That is within the noise, so no real gain is proven. Not checked after a restart. Undo: `device_config delete mglru_native lru_gen_config`.
- GPU: 24266a0 uses 716 MHz at 0.75 V, FREQ11/VOLT11 of the stock table. The memory supply stays at 0.85 V. LK leaves 0.8 V. The speed grade of the chip is not read; the MT6767 grade would allow only 611 MHz. NOT RUN ON A PHONE YET.
- The same commit logs what the CPU copy of each image costs (every 600 images).

Next, by expected effect: GPU buffer straight to the panel without the CPU copy; the 34 ms synchronous writes; GPU frequency scaling with a temperature limit.
