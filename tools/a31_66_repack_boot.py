#!/usr/bin/env python3
"""Build an unsigned A31 Android boot-v2 test image from a stock boot image.

The default preserves the stock ramdisk and header contract. An explicit,
audited profile adds a system EROFS alternative while preserving AVB policy.
The kernel and one-entry Android DT table are replaced. No AVB success is claimed: the output is
partition-sized, carries the Samsung SEANDROIDENFORCE marker, and intentionally
has no copied/stale AVB footer.
"""

import argparse
import gzip
import hashlib
import io
import json
import struct
from pathlib import Path

BOOT_MAGIC = b"ANDROID!"
DT_TABLE_MAGIC = 0xD7B7AB1E
AVB_FOOTER_MAGIC = b"AVBf"
SAMSUNG_MARKER = b"SEANDROIDENFORCE"
A31_RAMDISK_IDENTITIES = (
    b"ro.product.bootimage.device=a31\n",
    b"ro.product.bootimage.model=SM-A315F\n",
)


def align(value, page):
    return (value + page - 1) // page * page


def parse_boot_v2(data):
    if data[:8] != BOOT_MAGIC:
        raise ValueError("not an Android boot image")
    u32 = lambda offset: struct.unpack_from("<I", data, offset)[0]
    u64 = lambda offset: struct.unpack_from("<Q", data, offset)[0]
    result = {
        "kernel_size": u32(8),
        "ramdisk_size": u32(16),
        "second_size": u32(24),
        "page_size": u32(36),
        "header_version": u32(40),
        "board": data[48:64].split(b"\0", 1)[0].decode("ascii", "replace"),
        "recovery_dtbo_size": u32(1632),
        "recovery_dtbo_offset": u64(1636),
        "header_size": u32(1644),
        "dtb_size": u32(1648),
        "dtb_addr": u64(1652),
    }
    if result["header_version"] != 2 or result["header_size"] != 1660:
        raise ValueError("A31 packer requires Android boot header v2 / size 1660")
    if result["page_size"] != 2048:
        raise ValueError("A31 packer requires a 2048-byte page")
    page = result["page_size"]
    result["kernel_offset"] = page
    result["ramdisk_offset"] = page + align(result["kernel_size"], page)
    result["second_offset"] = result["ramdisk_offset"] + align(result["ramdisk_size"], page)
    result["dtb_offset"] = result["second_offset"] + align(result["second_size"], page)
    return result


def gzip_image(image):
    if len(image) < 64 or image[56:60] != b"ARMd":
        raise ValueError("replacement kernel is not an uncompressed ARM64 Image")
    stream = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=stream, compresslevel=9, mtime=0) as out:
        out.write(image)
    return stream.getvalue()


def build_dt_table(dtb, page_size=2048):
    if dtb[:4] != b"\xd0\x0d\xfe\xed":
        raise ValueError("replacement DTB has no FDT magic")
    header_size = 32
    entry_size = 32
    entry_offset = header_size
    dtb_offset = header_size + entry_size
    total_size = dtb_offset + len(dtb)
    header = struct.pack(
        ">8I", DT_TABLE_MAGIC, total_size, header_size, entry_size,
        1, entry_offset, page_size, 0,
    )
    entry = struct.pack(">8I", len(dtb), dtb_offset, 0, 0, 0, 0, 0, 0)
    return header + entry + dtb


def boot_id(kernel, ramdisk, second, recovery_dtbo, dt_table):
    digest = hashlib.sha1()
    for part in (kernel, ramdisk, second, recovery_dtbo, dt_table):
        digest.update(part)
        digest.update(struct.pack("<I", len(part)))
    return digest.digest().ljust(32, b"\0")


def profile_ramdisk(ramdisk, profile):
    if profile == "stock":
        return ramdisk, {"profile": "stock", "changed_entries": []}
    if profile != "system-erofs":
        raise ValueError("unknown ramdisk profile")
    if __package__:
        from .a31_66_system_erofs import transform
    else:
        from a31_66_system_erofs import transform
    return transform(ramdisk)


def build(stock, image, dtb, partition_size=None, layout_profile="stock-partition",
          ramdisk_profile="stock", module_payload=None):
    info = parse_boot_v2(stock)
    if info["board"] != "SRPSL24A005":
        raise ValueError(f"unexpected A31 board field: {info['board']!r}")
    page = info["page_size"]
    if layout_profile not in ("stock-partition", "working-unpadded"):
        raise ValueError(f"unsupported layout profile: {layout_profile}")
    if partition_size is None:
        partition_size = 33554432 if layout_profile == "working-unpadded" else len(stock)
    if partition_size != 33554432:
        raise ValueError("expected the A31 32 MiB boot partition image")

    kernel = gzip_image(image)
    # ARM64 Image reserves image_size bytes, including its zero-filled tail.
    # Check the physical footprint rather than only the compressed payload.
    kernel_addr = struct.unpack_from("<I", stock, 12)[0]
    image_size = struct.unpack_from("<Q", image, 16)[0]
    kernel_end = kernel_addr + max(len(image), image_size)
    ramdisk_load = struct.unpack_from("<I", stock, 20)[0]
    if kernel_addr and ramdisk_load and (
            kernel_addr >= ramdisk_load or kernel_end > ramdisk_load):
        raise ValueError("ARM64 Image footprint overlaps ramdisk load address")
    ro = info["ramdisk_offset"]
    ramdisk = stock[ro:ro + info["ramdisk_size"]]
    if not ramdisk.startswith(b"\x1f\x8b"):
        raise ValueError("stock A31 ramdisk is not gzip-compressed")
    try:
        ramdisk_uncompressed = gzip.decompress(ramdisk)
    except (OSError, EOFError) as error:
        raise ValueError("stock A31 ramdisk gzip stream is invalid") from error
    missing_identities = [
        identity.rstrip(b"\n").decode("ascii")
        for identity in A31_RAMDISK_IDENTITIES
        if identity not in ramdisk_uncompressed
    ]
    if missing_identities:
        raise ValueError(
            "stock ramdisk is not the audited SM-A315F/a31 image: missing "
            + ", ".join(missing_identities)
        )
    source_ramdisk = ramdisk
    ramdisk, ramdisk_change = profile_ramdisk(ramdisk, ramdisk_profile)
    if module_payload is not None:
        if __package__:
            from .a31_66_ramdisk_modules import insert
        else:
            from a31_66_ramdisk_modules import insert
        ramdisk = insert(ramdisk, module_payload)
        ramdisk_change["module_archive_inserted"] = True
    # The bootloader uses physical addresses, not packed file offsets.
    ramdisk_addr = struct.unpack_from("<I", stock, 20)[0]
    if ramdisk_addr >= info["dtb_addr"] or ramdisk_addr + len(ramdisk) > info["dtb_addr"]:
        raise ValueError("compressed ramdisk overlaps DTB load address")
    second = b""
    recovery_dtbo = b""
    dt_table = build_dt_table(dtb, page)
    if info["dtb_addr"] == 0x4bc80000 and len(dt_table) > 0x80000:
        raise ValueError("DT table exceeds audited A31 bootloader slot")

    header = bytearray(stock[:page])
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 16, len(ramdisk))
    struct.pack_into("<I", header, 24, 0)
    struct.pack_into("<I", header, 1632, 0)
    struct.pack_into("<Q", header, 1636, 0)
    struct.pack_into("<I", header, 1648, len(dt_table))
    header[576:608] = boot_id(kernel, ramdisk, second, recovery_dtbo, dt_table)

    output = bytearray(header)
    for part in (kernel, ramdisk, second, dt_table):
        output.extend(part)
        output.extend(b"\0" * (align(len(output), page) - len(output)))
    marker_present = layout_profile == "stock-partition"
    if marker_present:
        output.extend(SAMSUNG_MARKER)
    payload_size = len(output)
    if len(output) > partition_size - 64:
        raise ValueError("rebuilt boot payload does not fit the A31 partition")
    if layout_profile == "stock-partition":
        output.extend(b"\0" * (partition_size - len(output)))

    verified = parse_boot_v2(output)
    if verified["kernel_size"] != len(kernel) or verified["dtb_size"] != len(dt_table):
        raise ValueError("rebuilt header verification failed")
    report = {
        "schema": 1,
        "board": info["board"],
        "header_version": info["header_version"],
        "page_size": page,
        "layout_profile": layout_profile,
        "partition_size": partition_size,
        "stock_boot_sha256": hashlib.sha256(stock).hexdigest(),
        "stock_ramdisk_sha256": hashlib.sha256(source_ramdisk).hexdigest(),
        "ramdisk_sha256": hashlib.sha256(ramdisk).hexdigest(),
        "ramdisk_profile": ramdisk_profile,
        "kernel_load_interval": [kernel_addr, kernel_end],
        "arm64_header_image_size": image_size,
        "kernel_uncompressed_size": len(image),
        "ramdisk_load_interval": [ramdisk_addr, ramdisk_addr + len(ramdisk)],
        "dt_table_load_interval": [info["dtb_addr"], info["dtb_addr"] + len(dt_table)],
        "ramdisk_change": ramdisk_change,
        "stock_ramdisk_identity": "SM-A315F/a31",
        "replacement_image_sha256": hashlib.sha256(image).hexdigest(),
        "compressed_kernel_sha256": hashlib.sha256(kernel).hexdigest(),
        "compressed_kernel_size": len(kernel),
        "replacement_dtb_sha256": hashlib.sha256(dtb).hexdigest(),
        "dt_table_sha256": hashlib.sha256(dt_table).hexdigest(),
        "dt_table_size": len(dt_table),
        "payload_size": payload_size,
        "samsung_marker_present": marker_present,
        "output_size": len(output),
        "output_sha256": hashlib.sha256(output).hexdigest(),
        "avb_footer_present": output[-64:-60] == AVB_FOOTER_MAGIC,
        "signed": False,
        "physical_boot_verified": False,
        "flashable_release": False,
    }
    return bytes(output), report


def matched_inputs(root, commit, required_config=()):
    """Consume the archived preflight files, with an externally selected revision."""
    manifest = json.loads((root / "manifest.json").read_text())
    if (len(commit) != 40 or any(ch not in "0123456789abcdef" for ch in commit)
            or manifest["head_commit"] != commit or manifest["kernel_target"] != "android15-6.6"
            or "SM-A315F" not in manifest["device"] or manifest["flashable"] is not False):
        raise ValueError("unexpected A315F bundle revision or target")
    # Reject unsafe archive paths before consuming any module or DT payload.
    for entry in manifest["files"]:
        name = entry["path"]
        path = Path(name)
        if (not name or path.is_absolute() or ".." in path.parts
                or path.as_posix() != name or "\\" in name):
            raise ValueError("unsafe bundle manifest path " + name)
    files = {e["path"]: e for e in manifest["files"]}
    if len(files) != len(manifest["files"]):
        raise ValueError("duplicate manifest entry")

    def checked(path):
        entry = files.get(path)
        file = root / path
        if not entry or file.is_symlink() or not file.is_file():
            raise ValueError("missing or unsafe input " + path)
        data = file.read_bytes()
        if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("bundle mismatch " + path)
        return data

    if (root / "modules").is_symlink() or (root / "dt").is_symlink():
        raise ValueError("unsafe bundle directory")
    if required_config:
        config = set(checked(".config").decode("ascii").splitlines())
        if any("CONFIG_" + option + "=y" not in config for option in required_config):
            raise ValueError("bundle lacks required filesystem configuration")
    order = checked("modules.load")
    if order != checked("modules/modules.load"):
        raise ValueError("inconsistent module lists")
    names = order.decode("ascii").splitlines()
    if (not names or len(set(names)) != len(names)
            or any(Path(n).name != n or not n.endswith(".ko") for n in names)
            or set(names) != {p.name for p in (root / "modules").glob("*.ko")}):
        raise ValueError("unexpected module set")
    for n in names + ["modules.dep", "modules.alias", "modules.softdep"]:
        checked("modules/" + n)
    # Flat depmod index must agree with the exact module load order.
    positions = {name: i for i, name in enumerate(names)}
    indexed = set()
    for line in checked("modules/modules.dep").decode("ascii").splitlines():
        owner, sep, deps = line.partition(":")
        if not sep or owner not in positions or owner in indexed:
            raise ValueError("invalid module dependency owner: " + owner)
        indexed.add(owner)
        for dep in deps.split():
            if dep not in positions or positions[dep] >= positions[owner]:
                raise ValueError("missing or late module dependency: " + dep)
    if indexed != set(names):
        raise ValueError("incomplete module dependency index")
    release = checked("kernel.release").decode("ascii").strip()
    if not release.startswith("6.6.") or release != manifest["kernel_release"]:
        raise ValueError("kernel release mismatch")
    # Modules must carry the exact same release, not merely a 6.6 prefix.
    for name in names:
        module = checked("modules/" + name)
        tags = [part for part in module.split(b"\0") if part.startswith(b"vermagic=")]
        if len(tags) != 1 or tags[0][len(b"vermagic="):].split(b" ", 1)[0] != release.encode("ascii"):
            raise ValueError("module vermagic release mismatch: " + name)
        if (len(module) < 64 or module[:6] != b"\x7fELF\x02\x01"
                or struct.unpack_from("<HH", module, 16) != (1, 183)):
            raise ValueError("module is not an ARM64 relocatable ELF: " + name)
    # The exact kernel export table must be present in the matched bundle.
    exports = {}
    for line in checked("Module.symvers").decode("ascii").splitlines():
        fields = line.split()
        if len(fields) < 4 or not fields[0].startswith("0x"):
            raise ValueError("invalid kernel symbol version record")
        crc = int(fields[0], 16)
        if not 0 <= crc <= 0xffffffff:
            raise ValueError("invalid kernel symbol CRC")
        if fields[1] in exports and exports[fields[1]] != crc:
            raise ValueError("conflicting kernel symbol CRC: " + fields[1])
        exports[fields[1]] = crc
    if not exports:
        raise ValueError("empty kernel symbol export table")
    # Compare imported kernel symbols in the classic ARM64 __versions table.
    # External-provider symbols are left to the existing dependency audit.
    for name in names:
        module = checked("modules/" + name)
        shoff = struct.unpack_from("<Q", module, 40)[0]
        entsize, count, strings = struct.unpack_from("<HHH", module, 58)
        if entsize != 64 or not 0 < count or strings >= count or shoff + count * entsize > len(module):
            raise ValueError("invalid module section table: " + name)
        sections = [struct.unpack_from("<IIQQQQIIQQ", module, shoff + i * entsize) for i in range(count)]
        def section_bytes(section):
            offset, size = section[4:6]
            if offset + size > len(module):
                raise ValueError("truncated module section: " + name)
            return module[offset:offset + size]
        table = section_bytes(sections[strings])
        for section in sections:
            if section[0] >= len(table) or b"\0" not in table[section[0]:]:
                raise ValueError("invalid module section name: " + name)
            label = table[section[0]:].split(b"\0", 1)[0]
            if label != b"__versions":
                continue
            records = section_bytes(section)
            if len(records) % 64:
                raise ValueError("invalid classic modversion table: " + name)
            for offset in range(0, len(records), 64):
                crc = struct.unpack_from("<Q", records, offset)[0]
                symbol = records[offset + 8:offset + 64].split(b"\0", 1)[0].decode("ascii")
                if symbol in exports and crc != exports[symbol]:
                    raise ValueError("kernel symbol CRC mismatch: " + name + ":" + symbol)
    image = checked("Image")
    dt = checked("dt/mt6768-a315f-reserved.dtb")
    # Verify that the release advertised by the module bundle is also in Image.
    banner = b"Linux version " + release.encode("ascii") + b" "
    if banner not in image:
        raise ValueError("Image and external module release disagree")
    placement = json.loads(checked("a315f-placement.json"))
    if (placement["image_sha256"] != hashlib.sha256(image).hexdigest()
            or placement["dt_sha256"] != hashlib.sha256(dt).hexdigest()
            or placement["header_alignment"] is not True):
        raise ValueError("unmatched placement report")
    return image, dt, dict(head_commit=commit, kernel_release=release,
                           separate_module_count=len(names), modules_installed=False,
                           unresolved_ranges=placement["dynamic_layout"]["no_fit"])


def matched_boot(stock, root, commit, ramdisk_profile="stock", install_modules=False,
                 experiment="baseline"):
    evidence = Path(__file__).resolve().parents[1] / "sources/a31-6.6-first-stage-ramdisk-evidence.json"
    expected = json.loads(evidence.read_text())["stock"]
    if hashlib.sha256(stock).hexdigest() != expected["boot_sha256"]:
        raise ValueError("matched packaging requires the pinned A315F stock boot")
    image, dt, provenance = matched_inputs(
        root, commit, required_config=("EROFS_FS",) if ramdisk_profile == "system-erofs" else ())
    if experiment == "legacy-entry":
        if __package__:
            from .a31_66_legacy_entry import transform
        else:
            from a31_66_legacy_entry import transform
        image, provenance["experiment"] = transform(image)
    elif experiment == "pstore-isolation":
        if __package__:
            from .a31_66_pstore_isolation import transform
        else:
            from a31_66_pstore_isolation import transform
        dt, provenance["experiment"] = transform(dt)
    elif experiment != "baseline":
        raise ValueError("unknown experiment")
    payload = None
    if install_modules:
        manifest = json.loads((root / "manifest.json").read_text())
        files = {e["path"]: e for e in manifest["files"]}
        order = (root / "modules/modules.load").read_bytes()
        if hashlib.sha256(order).hexdigest() != files["modules/modules.load"]["sha256"]:
            raise ValueError("module order changed after validation")
        names = order.decode("ascii").splitlines()
        payload = {}
        for name in names + ["modules.load", "modules.dep", "modules.alias", "modules.softdep"]:
            key = "modules/" + name
            data = (root / key).read_bytes()
            if hashlib.sha256(data).hexdigest() != files[key]["sha256"]:
                raise ValueError("module changed after validation")
            payload[name] = data
    output, report = build(stock, image, dt, ramdisk_profile=ramdisk_profile, module_payload=payload)
    original = parse_boot_v2(stock)
    source_ramdisk = stock[original["ramdisk_offset"]:
                           original["ramdisk_offset"] + original["ramdisk_size"]]
    expected_ramdisk, _ = profile_ramdisk(source_ramdisk, ramdisk_profile)
    if payload is not None:
        if __package__:
            from .a31_66_ramdisk_modules import insert
        else:
            from a31_66_ramdisk_modules import insert
        expected_ramdisk = insert(expected_ramdisk, payload)
        provenance["modules_installed"] = True
        provenance["module_runtime_verified"] = False
        provenance["first_stage_autoload_possible"] = True
    header = parse_boot_v2(output)
    k, r, d = (header[x + "_offset"] for x in ("kernel", "ramdisk", "dtb"))
    table = output[d:d+header["dtb_size"]]
    if (gzip.decompress(output[k:k+header["kernel_size"]]) != image
            or hashlib.sha256(source_ramdisk).hexdigest() != expected["ramdisk_sha256"]
            or output[r:r+header["ramdisk_size"]] != expected_ramdisk
            or struct.unpack_from(">8I", table) != (DT_TABLE_MAGIC, len(table), 32, 32, 1, 32, 2048, 0)
            or struct.unpack_from(">8I", table, 32) != (len(dt), 64, 0, 0, 0, 0, 0, 0)
            or table[64:] != dt):
        raise ValueError("matched payload round trip failed")
    report.update(provenance, payload_round_trip=True)
    return output, report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stock-boot", "--donor-boot", dest="stock_boot", required=True, type=Path)
    parser.add_argument(
        "--layout-profile",
        choices=("stock-partition", "working-unpadded"),
        default="stock-partition",
    )
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--ramdisk-profile", choices=("stock", "system-erofs"), default="stock")
    parser.add_argument("--diagnostic-profile", choices=("stock", "v4.1-diagnostics", "v4.2-luxury-logs", "v4.3.1-luxury-logs"), default="stock")
    parser.add_argument("--experiment", choices=("baseline", "legacy-entry", "pstore-isolation"), default="baseline")
    parser.add_argument("--install-modules", action="store_true")
    parser.add_argument("--commit")
    parser.add_argument("--image", type=Path)
    parser.add_argument("--dtb", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    if args.bundle or args.commit is not None:
        if not args.bundle or not args.commit or args.image or args.dtb or args.layout_profile != "stock-partition":
            parser.error("use --bundle with --commit and stock-partition only")
        output, report = matched_boot(args.stock_boot.read_bytes(), args.bundle, args.commit,
                                      ramdisk_profile=args.ramdisk_profile, install_modules=args.install_modules,
                                      experiment=args.experiment)
    else:
        if args.experiment != "baseline":
            parser.error("experiments require a matched bundle")
        if args.install_modules:
            parser.error("--install-modules requires a matched bundle")
        if args.ramdisk_profile != "stock":
            parser.error("the audited EROFS profile requires --bundle and --commit")
        if not args.image or not args.dtb:
            parser.error("supply --bundle and --commit or both --image and --dtb")
        output, report = build(args.stock_boot.read_bytes(), args.image.read_bytes(),
                               args.dtb.read_bytes(), layout_profile=args.layout_profile,
                               ramdisk_profile=args.ramdisk_profile)
    if args.diagnostic_profile != "stock":
        if not args.bundle or args.ramdisk_profile != "system-erofs":
            parser.error("diagnostic profiles require matched bundle and system-erofs profile")
        from a31_66_boot_diagnostics import apply
        output, diagnostics = apply(output, args.diagnostic_profile)
        report.update(diagnostics=diagnostics, output_sha256=hashlib.sha256(output).hexdigest())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(output)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()


