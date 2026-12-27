# Local scripts of the device tests

Copies of what runs on the test computer. `$A31_IMAGES` is the private folder with the images, `$A31_WORK` the work folder. They depend on
files that stay local (boot backup, partition hashes, donor ramdisk), so they document the procedure; they are not a ready tool.

- `build5.sh`: waits for the fork build, downloads it, checks its sums and calls `mkN5.sh`, which makes and compares the image.
- `push2.sh`: the push of SYNC-POLICY.md, with the check of both remote SHAs and of the runs on the main repository.
- `flash.sh`, `parts.sh`, `w37.sh`: compare 17 partitions, check the old image, write only `boot`, read it back, compare again.
- `chain.sh`, `live30.sh`: boot the image, save logs and screenshots until the phone is back in TWRP.
- `sleep64.sh`, `sleep65.sh`, `radio62.sh`, `modem60.sh`: the tests of sleep, telephony and sound.
- `image_manifest.py`, `image_runs.py`, `evidence_excerpts.py`: made `evidence/image-manifest.json` and the CT-040 to CT-052 excerpts.
- `artifacts.py`: downloads the module artifacts. The token comes from the environment and is never stored.
