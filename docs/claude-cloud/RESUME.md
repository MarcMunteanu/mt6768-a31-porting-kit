# Resume checkpoint
- Last verified build: 34c7527 (integration run 51686129415, success). Images are packaged from the ffa31c1 release bundle.
- Tested on SM-A315G: v3 and CT-001. Both stopped inside LK, before Linux.
- Waiting for: physical result of the CT-002 recovery-ramdisk image.
- If it stops again: read expdb first. The ATF line `cpu(0) pc:<...>` gives the LK address; pstore stays empty before kernel entry.
- If it reaches recovery or adb: test the Android ramdisk image after a data backup.
- Also open: duplicate S2MU106 I2C node after the stock merge; move ramoops in the integration bundle itself.
- Physical boot of 6.6 has not been verified.
