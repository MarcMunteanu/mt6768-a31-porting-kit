#!/usr/bin/env python3
"""Put a matched 6.6 Image and DTB into an owner-supplied A31 boot or recovery image.

A recovery donor avoids the normal Android ramdisk path; recovery behavior
and data safety still require hardware validation. Unsigned output.
"""
import argparse
import gzip
import hashlib
import json
import re
import struct
from pathlib import Path
if __package__:
    from . import a31_66_repack_boot as repack
    from .a31_66_stock_dtbo import check_base
    from .a31_66_android_ramdisk import unsafe_lines
    from .a31_66_lk_handoff import transform
    from .a31_66_fixed_vcore import transform as fix_vcore
else:
    import a31_66_repack_boot as repack
    from a31_66_android_ramdisk import unsafe_lines
    from a31_66_stock_dtbo import check_base
    from a31_66_lk_handoff import transform
    from a31_66_fixed_vcore import transform as fix_vcore

SIZE = 33554432
KERNEL, RAMDISK, TAGS = 0x40080000, 0x47c80000, 0x4bc80000
# First region LK keeps for Samsung logs; the kernel must end below it.
KERNEL_LIMIT = 0x46c00000
DTB_SLOT = 0x80000
CMDLINE = (64, 576)
# newc entry header plus name; Android init also embeds this path as a string.
RECOVERY_ENTRY = re.compile(rb"070701[0-9A-Fa-f]{104}system/bin/recovery\0")
DIAGNOSTICS = b"ignore_loglevel printk.time=1 log_buf_len=1M"
RESTART = b"a31_diag_restart.restart_after"
# Test only: tells whether gating unused clocks stops the SSPM, whose watchdog resets the phone.
KEEP_CLOCKS = b"clk_ignore_unused"
# TWRP mounts /data (f2fs) and /metadata (ext4) by itself. A recovery test must not be able to write them.
FILESYSTEMS = (b"init_f2fs_fs", b"ext4_init_fs")
NO_USER_DATA = b"initcall_blacklist=" + b",".join(FILESYSTEMS)
# Kernel option of a31_66_storage_guard.py: refuse every write to the internal storage.
BLOCK_WRITES = b"mmc_block.a31_readonly"
# The only exception: a reserved part of the storage for /data, from a31_66_reserve.c. Always used together with the block.
WINDOW = b"mmc_block.a31_window"
WINDOW_FORMAT = re.compile(r"[1-9][0-9]*\+[1-9][0-9]*(,[1-9][0-9]*\+[1-9][0-9]*){0,3}")
MAX_RESTART = 600
# Every restart, also a panic, goes to the recovery partition with the log still in RAM.
TO_RECOVERY = b"a31_diag_restart.to_recovery"
# Android gets an empty /data in compressed RAM (zram1); the real one stays untouched. zram0 is its swap.
# init logs without rate limit.
ANDROID = b"printk.devkmsg=on zram.num_devices=2"
# Creates the display devices of the stock kernel. TWRP must not see them, it draws through DRM.
DISPLAY = b"a31_disp_mgr.enable"
# The installed Android was made for 4.14, where SELinux gives all BPF files one label.
BPF_LABEL = b"selinux.a31_one_bpf_label"
# Suspend is not ported: the phone goes to sleep and does not wake up.
STAY_AWAKE = b"a31_diag_restart.stay_awake"
# Ways out of a hang (CT-054): the phone restarts into recovery unless a31_beat.sh writes again in time, and when a CPU is stuck.
HEARTBEAT = b"a31_diag_restart.heartbeat"
BOOT_TIME = 600
STUCK_CPU = b"softlockup_panic=1"
# A test phone that hangs anyway must run empty soon.
MAX_LEVEL = b"a31_battery.max_level"
LEVEL = 30


def restart_options(image, seconds):
    if not 1 <= seconds <= MAX_RESTART:
        raise ValueError("restart must be between 1 and %d s" % MAX_RESTART)
    if RESTART not in image:
        raise ValueError("Image lacks the diagnostic restart")
    return b" panic=3 %s=%d" % (RESTART, seconds)


def check_filesystem_initcalls(symbols):
    """The kernel ignores unknown names, so the block would silently do nothing."""
    names = {line.split()[-1] for line in symbols.splitlines() if line.strip()}
    missing = [name.decode() for name in (*FILESYSTEMS, b"initcall_blacklist") if name not in names]
    if missing:
        raise ValueError("cannot block the user data filesystems: " + ", ".join(missing))


def build(donor, image, dtb, kind, diagnostics=True, restart_after=None, keep_clocks=False,
          block_writes=False, window=None):
    if window is not None:
        if kind != "boot" or not block_writes:
            raise ValueError("a storage window needs an Android image that blocks all other writes")
        if not WINDOW_FORMAT.fullmatch(window):
            raise ValueError("storage window must be START+COUNT[,START+COUNT...]")
        if WINDOW not in image:
            raise ValueError("Image has no storage window")
    if block_writes and not diagnostics:
        raise ValueError("blocking writes requires diagnostics")
    if block_writes and BLOCK_WRITES not in image:
        raise ValueError("Image cannot block storage writes")
    if keep_clocks and not diagnostics:
        raise ValueError("keeping unused clocks requires diagnostics")
    if restart_after is not None and not diagnostics:
        raise ValueError("timed restart requires diagnostics")
    if kind == "recovery" and not diagnostics:
        raise ValueError("recovery requires diagnostics to block user data filesystems")
    info = repack.parse_boot_v2(donor)
    page = info["page_size"]
    if len(donor) != SIZE or struct.unpack_from("<I", donor, 12)[0] != KERNEL \
            or struct.unpack_from("<I", donor, 20)[0] != RAMDISK or info["dtb_addr"] != TAGS:
        raise ValueError("donor is not a full A31 boot-v2 partition image")
    ramdisk = donor[info["ramdisk_offset"]:info["ramdisk_offset"] + info["ramdisk_size"]]
    unpacked = gzip.decompress(ramdisk)
    is_recovery = bool(RECOVERY_ENTRY.search(unpacked))
    if is_recovery != (kind == "recovery"):
        raise ValueError("donor ramdisk is not a " + kind + " ramdisk")
    if kind == "boot" and unsafe_lines(unpacked):
        raise ValueError("Android ramdisk can format or mount user data; run a31_66_android_ramdisk.py first")
    if kind == "boot" and diagnostics and TO_RECOVERY not in image:
        raise ValueError("Image cannot restart into recovery")
    if kind == "boot" and HEARTBEAT not in image:
        raise ValueError("Image has no way out of a hang")
    source_dtb, dtb = dtb, fix_vcore(transform(dtb))
    check_base(dtb)
    kernel, table = repack.gzip_image(image), repack.build_dt_table(dtb, page)
    end = KERNEL + max(len(image), struct.unpack_from("<Q", image, 16)[0])
    if end > KERNEL_LIMIT or RAMDISK + len(ramdisk) > TAGS or len(table) > DTB_SLOT:
        raise ValueError("payload overlaps an A31 bootloader region")
    header = bytearray(donor[:page])
    for offset, value in ((8, len(kernel)), (16, len(ramdisk)), (24, 0), (1632, 0), (1648, len(table))):
        struct.pack_into("<I", header, offset, value)
    struct.pack_into("<Q", header, 1636, 0)
    if diagnostics:
        start, stop = CMDLINE
        original = donor[start:stop].split(b"\0", 1)[0]
        options = DIAGNOSTICS.split()
        if kind == "recovery":
            options.append(NO_USER_DATA)
        else:
            options += ANDROID.split() + [TO_RECOVERY + b"=1"]
            options += [option + b"=1" for option in (DISPLAY, BPF_LABEL, STAY_AWAKE) if option in image]
            options += [HEARTBEAT + b"=%d" % BOOT_TIME, STUCK_CPU]
            if MAX_LEVEL in image:
                options.append(MAX_LEVEL + b"=%d" % LEVEL)
            if restart_after is None:
                options.append(b"panic=3")  # an image for daily use must also leave a panic by itself
        if restart_after is not None:
            options += restart_options(image, restart_after).split()
            if kind == "recovery":
                options.append(b"initcall_debug")
        if keep_clocks:
            options.append(KEEP_CLOCKS)
        if block_writes:
            options.append(BLOCK_WRITES + b"=1")
        if window is not None:
            options.append(WINDOW + b"=" + window.encode())
        keys = {opt.split(b"=", 1)[0] for opt in options}
        command = b" ".join([opt for opt in original.split() if opt.split(b"=", 1)[0] not in keys] + options)
        if len(command) >= stop - start:
            raise ValueError("command line too long")
        header[start:stop] = command.ljust(stop - start, b"\0")
    header[576:608] = repack.boot_id(kernel, ramdisk, b"", b"", table)
    output = bytearray()
    for part in (bytes(header), kernel, ramdisk, table):
        output += part + bytes(-len(part) % page)
    output += repack.SAMSUNG_MARKER
    if len(output) > SIZE - 64:
        raise ValueError("payload does not fit the 32 MiB partition")
    output = bytes(output) + bytes(SIZE - len(output))
    new = repack.parse_boot_v2(output)
    parts = [output[new[k + "_offset"]:new[k + "_offset"] + new[k + "_size"]]
             for k in ("kernel", "ramdisk", "dtb")]
    if gzip.decompress(parts[0]) != image or parts[1] != ramdisk or parts[2] != table:
        raise ValueError("payload round trip failed")
    digest = {k: hashlib.sha256(v).hexdigest() for k, v in
              dict(donor=donor, image=image, source_dtb=source_dtb, dtb=dtb, ramdisk=ramdisk, output=output).items()}
    return output, {"schema": 1, "kind": kind, "sha256": digest, "kernel_end": hex(end),
                    "cmdline": bytes(header[64:576]).rstrip(b"\0").decode(),
                    "payload_round_trip": True, "signed": False, "physical_boot_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("boot", "recovery"), required=True)
    for name in ("donor", "bundle", "out", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--restart-after", type=int, help="restart from Linux after N seconds to keep ramoops")
    parser.add_argument("--keep-unused-clocks", action="store_true", help="add clk_ignore_unused (test only)")
    parser.add_argument("--block-writes", action="store_true",
                        help="refuse every write to the internal storage (always on for --kind boot)")
    parser.add_argument("--data-window", metavar="START+COUNT", help="sectors of mmcblk0 that Android may use for /data")
    args = parser.parse_args()
    image, dtb, provenance = repack.matched_inputs(args.bundle, args.commit, ("EROFS_FS",))
    if args.kind == "recovery":
        check_filesystem_initcalls((args.bundle / "System.map").read_bytes())
    output, report = build(args.donor.read_bytes(), image, dtb, args.kind,
                           restart_after=args.restart_after, keep_clocks=args.keep_unused_clocks,
                           # Android could have /data wiped on a kernel without the TEE driver (CT-031).
                           block_writes=args.block_writes or args.kind == "boot", window=args.data_window)
    args.out.write_bytes(output)
    args.report.write_text(json.dumps({**provenance, **report}, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
