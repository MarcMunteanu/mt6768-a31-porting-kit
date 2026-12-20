# Guide 0046 — Original WMT dependency chain passes cumulative build

[Previous](Guide_0045.md). [Preflight#161](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50642615236), corrected commit83c083c51b27377b71cd220059f6b7432f356b48, passed.

The two authored implementation commits25d6c3a05590995bec38771fc689c06ea204d5a8 and83c083c51b27377b71cd220059f6b7432f356b48 are now verified together for their corrected offline integration scope. Strict total is27 accepted implementation commits after Guide6, previously25. #160 remains a failed historical run. No runtime/hardware credit is added. ION vmap/profile helpers are not counted as complete drivers.

Cumulative CI ran83 general tests,15 helper tests and9 placement tests. Native MT6577 UART is built and linked, without inventing console pins or baud. All four original source modules built with errors preserved, proper dependency tables and exact imported CRC validation.

|Module|Imported versions checked|Dependencies|
|---|---:|---|
|connadp|52|none|
|btif_drv|86|none|
|mtk_disp_notify|5|none|
|wmt_drv|239|connadp, mtk_disp_notify, btif_drv|

[Inventory 17374555571](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50642615236/artifacts/17374555571) ZIP SHA256 12faef3c0a4c7ad9e19def5507aff07e3a8e4a1ca7ccb5ec016f2d8d1d946ffe. Verified its a31-wmt-loadable SHA256SUMS and partial-evidence checksum table. Re-ran module CRC/dependency validation locally successfully. The notifier is an original standalone real chain provider; complete DRM/event production is not verified.

[Integration bundle 17374555563](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50642615236/artifacts/17374555563) ZIP SHA256 69a38762524fae31a33946ab07a4c0aa45a09e1cf42fa0394b5dcd8b59605240. Verified all internal SHA256SUMS, manifest commit, exact equality of kernel.symvers with bundle Module.symvers, and final config with inventory config. Main delivery bundle still contains the earlier11 modules. The four new modules are separate in source inventory, not silently installed in vendor or ramdisk.

Compiler cache was saved successfully after#161 using validated compiler content. Runtime speedup is not assumed until measured on subsequent builds.

Next controlled first-stage work is native tmpfs xattr support and ramoops no-map policy matching the live pstore reservation. Keep conservative firmware ownership diagnostics. Minimal first test is kernel entry, static first-stage init, storage discovery and recoverable logs. It does not require full ION/graphics/connectivity operation, which remain unfinished. Voltage provider remains guarded. No flash or physical boot occurred. A test needs a backup of the user's currently working boot and existing recovery access.
