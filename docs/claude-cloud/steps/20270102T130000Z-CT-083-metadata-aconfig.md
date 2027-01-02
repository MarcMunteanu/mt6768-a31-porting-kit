# CT-083 - Android could not read its feature flags: /metadata was read-only

Report of a tester with another SM-A315G (6 GB), kernel build of 2026-12-31, command line of image 77 without a storage window. Private logs, not published.

## Cause
- Our ramdisk mounts /metadata read-only with noload (a31_66_android_ramdisk.py, READ_ONLY). On that phone /metadata/aconfig did not exist, so mkdir failed and aconfigd could not install the flag files.
- The framework of the ROM defines android.permission.RANGING behind android.permission.flags.ranging_permission_enabled. Decoded from the ROM's own flag files: fixed read-only, value 1. Without the files the permission is missing, and the system server stopped 7 times with "Missing permission definition ... RANGING".
- Why the 4 GB test phone is not affected is not checked; probably /metadata/aconfig existed there already from 4.14.
- Return to recovery: a31_diag_restart.heartbeat=600 restarts the phone when Android is not complete after 600 s, and to_recovery=1 sends each restart to recovery. That fits, but the restart itself is not in the logs. In the last log Android was not crashing: it was still preparing apps (279 done) after 4.5 minutes.

## Change
- a31_meta.sh, in "early-init" before aconfigd.rc: copy of /metadata in RAM, without the vold checkpoint, mounted over /metadata. The storage stays blocked, no permission or security check changes.
- a31_wait.sh: the heartbeat time is extended only while apps are being prepared and the system server never restarted, at most until 20 minutes. A hang or a crash loop still ends in recovery.
- No change in the kernel, USB, PMIC, LK or device tree.

## Image 86 (not run on any phone yet)
`99ec2eedf2b8ec3e34129c06603cd3a362be56c92234545ce1954b0b24e90ec3`, kernel bundle 50edf97, same command line and device tree as image 77 for testers, no storage window. Image 85, installed on the 4 GB phone, does not have this change.
Tests: two new ones; the same 91 failures on Windows as before.
The adbd abort (root_seclabel u:r:su:s0) comes from "adb root" and is not a kernel fault.

## CT-082, result on the 4 GB phone
Image 85 written to boot with the owner's consent, read back equal, 17 other partitions equal. The scan of the eight positions works. Position 4 changes the sign of x and z and was chosen; it stayed after one restart, and the sensors load in every start. Not confirmed by turning the phone. A second restart test did not run because the PC shell failed.
