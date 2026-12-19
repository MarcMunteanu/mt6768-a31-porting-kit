"""A315F-only source build. Preserve the boot-v2 addresses and verify the ARM64 contract."""
import json
import re
import sys
import struct
from a31_66_dynamic_reservation import feasible_ranges, joint_witness
from pathlib import Path
from a31_66_boot_memory_gate import arm64_header, aligned, memory, parse, overlap, sha


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def configure(source):
    pattern = r"(?m)^(\s*\.quad\s+)0(\s*// Image load offset from start of RAM, little-endian\s*)$"
    result, count = re.subn(pattern, r"\g<1>0x80000\g<2>", source)
    require(count == 1, "unexpected ARM64 header source")
    return result


def dynamic_layout(nodes, regions, fixed, paths, loads):
    """Independent feasibility under the DT map, without bootloader fixups."""
    banks = [(a, a+n) for a, n in regions]
    blocked = [(a, a+n) for _, a, n in fixed]
    for name, addr, length in loads:
        end = addr + length
        require(length > 0 and any(lo <= addr < end <= hi for lo, hi in banks), name)
        require(all(end <= lo or addr >= hi for lo, hi in blocked), name + " overlap")
        blocked.append((addr, end))
    requests = {}
    for path in paths:
        props = nodes[path]
        def scalar(key):
            data = props.get(key, b"")
            require(len(data) == 8, path + " invalid " + key)
            return int.from_bytes(data, "big")
        size, alignment = scalar("size"), scalar("alignment")
        raw = props.get("alloc-ranges")
        require(raw and len(raw) % 16 == 0, path + " invalid alloc-ranges")
        allowed = [(a, a+n) for a, n in struct.iter_unpack(">QQ", raw)]
        spans = feasible_ranges(size, alignment, banks, blocked, allowed)
        requests[path] = dict(size=size, alignment=alignment, allowed=allowed,
                              independent_fit=bool(spans), free_intervals=spans)
    return dict(requests=requests, exclusions=loads, banks=banks,
                no_fit=sorted(p for p, v in requests.items() if not v["independent_fit"]),
                simultaneous_placement_verified=False)


def verify(image, dt, config):
    offset, size, flags = arm64_header(image)
    require(offset == 0x80000 and aligned(0x40080000, offset), "A315F load offset")
    for key in ("RELOCATABLE", "RANDOMIZE_BASE", "ARM64_4K_PAGES"):
        require("CONFIG_" + key + "=y" in config.splitlines(), key)
    header, nodes, _, _ = parse(dt)
    require(dt[header[4]:header[2]] == bytes(16), "unreviewed FDT reservation map")
    regions, fixed, dynamic = memory(nodes)
    require((0x40000000, 1046499328) in regions, "RAM base")
    require(0x40080000 + size <= 0x47c80000, "ramdisk overlap")
    for path, addr, length in fixed:
        require(not overlap(0x40080000, size, addr, length), path)
    # A315FXXU5DXJ1 compressed ramdisk and single-entry boot-v2 DT table.
    layout = dynamic_layout(nodes, regions, fixed, dynamic, [
        ("Image", 0x40080000, size), ("ramdisk", 0x47c80000, 1482668),
        ("dt_table", 0x4bc80000, 64 + len(dt))])
    expected = {"ssmr-reserved-cma_memory", "reserve-memory-sspm_share",
                "reserve-memory-scp_share", "ion-carveout-heap",
                "consys-reserve-memory", "wifi-reserve-memory"}
    require(set(dynamic) == {"/reserved-memory/" + n for n in expected},
            "reservation inventory")
    require(set(layout["no_fit"]) <= {"/reserved-memory/ion-carveout-heap"},
            "new dynamic reservation failure: " + str(layout["no_fit"]))
    # Do not let a different ION constraint inherit the known stock warning.
    ion = "/reserved-memory/ion-carveout-heap"
    req = layout["requests"][ion]
    require((req["size"], req["alignment"], req["allowed"]) ==
            (0x9000, 0x1000, [(0xc0000000, 0x4c0000000)]) and
            nodes[ion].get("compatible") == b"mediatek,ion-carveout-heap\0" and
            nodes[ion].get("no-map") == b"", "unreviewed ION geometry")
    # Under the pinned 4 KiB build, model an additional 16 MiB default
    # CMA pool with conservative 16 MiB alignment. Firmware may override it.
    for key in ("DMA_CMA=y", "CMA_SIZE_SEL_MBYTES=y", "CMA_SIZE_MBYTES=16"):
        require("CONFIG_" + key in config.splitlines(), "review default CMA: " + key)
    require(not any("linux,cma-default" in v for v in nodes.values()), "DT CMA override")
    require(any(p == "/reserved-memory/ramoops@4d010000" and
                (a, n) == (0x4d010000, 0xe0000) for p, a, n in fixed),
            "ramoops exclusion missing")
    occupied = [(a, a+n) for _, a, n in fixed + layout["exclusions"]]
    pool = 16 << 20
    candidates = {p: v for p, v in layout["requests"].items() if v["independent_fit"]}
    candidates["default_cma_model"] = dict(size=pool, alignment=pool,
        free_intervals=feasible_ranges(pool, pool, layout["banks"], occupied))
    witness = joint_witness(candidates)
    require(witness is not None, "dynamic requests compete for the same space")
    layout["joint_model"] = dict(half_open_intervals=witness,
                                 excluded_requests=layout["no_fit"],
                                 default_cma_alignment=pool,
                                 all_dt_requests_fit=not layout["no_fit"],
                                 firmware_map_verified=False)
    if layout["no_fit"]:
        print("::warning::A315F physical test blocked by DT RAM map: " + str(layout["no_fit"]))
    return dict(dynamic_layout=layout, image_sha256=sha(image), dt_sha256=sha(dt), text_offset=hex(offset),
                effective_bytes=size, flags=flags, dynamic_unresolved=dynamic,
                header_alignment=True, physical_placement_verified=False, flashable=False)


if __name__ == "__main__":
    evidence = json.loads(Path("sources/a31-6.6-load-address-evidence.json").read_text())
    for profile in ("stock", "working_legacy"):
        entry = evidence[profile]
        require(entry["kernel_addr"] == "0x40080000" and entry["text_offset"] == "0x80000"
                and entry["ramdisk_addr"] == "0x47c80000", profile)
    stock = json.loads(Path("sources/a31-stock-boot-a315fxxu5dxj1.json").read_text())
    require(stock["stock_boot_sha256"] == evidence["stock"]["boot_sha256"]
            and stock["ramdisk_size"] == 1482668
            and evidence["stock"]["dtb_addr"] == "0x4bc80000", "stock load geometry")
    kernel = Path(sys.argv[2])
    if sys.argv[1] == "configure":
        path = kernel / "arch/arm64/kernel/head.S"
        path.write_text(configure(path.read_text()))
    elif sys.argv[1] == "verify":
        report = verify((kernel / "arch/arm64/boot/Image").read_bytes(),
                        Path("reports/mt6768-a315f-reserved.dtb").read_bytes(),
                        (kernel / ".config").read_text())
        Path("reports/a315f-placement.json").write_text(json.dumps(report, indent=2) + "\n")
    else:
        raise ValueError("unknown action")
