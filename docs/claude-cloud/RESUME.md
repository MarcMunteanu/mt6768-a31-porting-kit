# Resume checkpoint
- Last verified build: ffa31c1 (integration run 51682329676, success). Check the newest runs for later commits.
- Waiting for: physical result of the recovery-ramdisk image on SM-A315G.
- If it reaches recovery or adb: test the Android ramdisk image after a data backup.
- If it still resets: read pstore and LK logs, then test legacy-entry and pstore-isolation separately.
- Also open: single pstore owner, duplicate S2MU106 I2C node after the stock merge.
- Physical boot of 6.6 has not been verified.
