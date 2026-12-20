# Guide 0043 — WMT OS abstraction compiled against cumulative A31 kernel

[Previous](Guide_0042.md). [Implementation 5156849b00d79011887f80fa55384390c74de938](https://github.com/Mouhamad10/mt6768-a31-porting-kit/commit/5156849b00d79011887f80fa55384390c74de938), [cumulative preflight #158](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50591467644) passed, job 156106134364.

One probe integration authored and pushed. Its object compilation passed inside cumulative CI. It does not add a loadable WMT module or a running provider to the Image. Strict accepted device implementation total remains 25; WMT module integration remains pending.

The existing pinned WMT common/common_main/linux/osal.c compiles against the actual ARM64 A31 prepared tree with CONFIG_MTK_COMBO=m, CONFIG_MTK_COMBO_CHIP_CONSYS_6768=y and MTK_PLATFORM=mt6768, plus the locked device-module include tree. No compiler diagnostic suppression was added.

Verified [inventory 17352856089](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50591467644/artifacts/17352856089) ZIP SHA256 e9c1cd0e43a102c5d0adb8ee6d8fcc9f972159903eaec53f1ef9a6244e84e05b. osal.o is AArch64 ELF64 REL, SHA256 1b6ecabd8eef801124eb3856cd3ea5e6ee7f4c84267b35033da55edae0e8e7a2. It has 80 unresolved names before internal WMT linking. Nine are absent from global System.map, listed below. This is expected for a partial object, and is not a module-load success.

- _ring_read_commit
- _ring_segment_prepare
- _ring_segment_prepare_item
- _ring_write_commit
- connectivity_export_dump_thread_state
- connectivity_export_show_stack
- ring_init
- ring_overwrite_prepare
- ring_read_prepare

The full [bundle 17352078244](https://github.com/Mouhamad10/mt6768-a31-porting-kit/actions/runs/50591467644/artifacts/17352078244) ZIP SHA256 7147a298ba77d6ca87206ac7921c16fd101b8a037289d9317f0ede04fbd7e234 and internal SHA256SUMS passed local verification. Manifest matches the implementation commit, 11 earlier modules remain, and A315F DTB is identical to #157. CI ran 83 general and nine placement tests successfully. No new physical evidence.

Next compile and link the WMT ring helpers and platform export providers, then require complete modpost against this exact Image. Preserve the current voltage guard and memory restrictions. Legacy ION ABI and voltage firmware adaptation remain unresolved. No flashable boot release.
