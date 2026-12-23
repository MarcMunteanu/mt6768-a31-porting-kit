"""Read-only A31 handoff audit. Output contains geometry, never raw FDT properties.

A live legacy handoff is reference evidence. It cannot certify a new kernel's
bootloader handoff or transfer ownership of pstore/ramoops memory.
"""
import argparse
import json
import struct
from pathlib import Path

from a31_66_a315f_placement import compare_fdt, verify
from a31_66_boot_memory_gate import memory, parse, sha

PSTORE = "/reserved-memory/mblock-14-pstore"
RAMOOPS = "/reserved-memory/ramoops@4d010000"
DTB_SLOT = "/reserved-memory/mblock-24-dtb_addr_mrdump"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def interval(props):
    raw = props.get("reg", b"")
    require(len(raw) == 16, "expected one 64-bit address/size range")
    base, size = struct.unpack(">QQ", raw)
    require(size and base + size <= 1 << 64, "invalid reserved interval")
    return base, base + size


def ownership_geometry(candidate, reference, dtb_bytes):
    """Recognize the two reviewed geometries without relaxing overlap checks."""
    require(type(dtb_bytes) is int and dtb_bytes > 64, "invalid DT table length")
    pstore, ramoops, slot = reference[PSTORE], candidate[RAMOOPS], reference[DTB_SLOT]
    require(pstore.get("compatible") == b"mediatek,pstore\0", "unreviewed pstore owner")
    require(ramoops.get("compatible") == b"ramoops\0", "unreviewed candidate logger")
    require(slot.get("compatible") == b"mediatek,dtb_addr_mrdump\0", "unreviewed DTB slot")
    require(pstore.get("no-map") == b"" and "reusable" not in pstore,
            "unreviewed pstore memory attributes")
    p, q, d = interval(pstore), interval(ramoops), interval(slot)
    # These addresses come from the existing candidate boot-v2 contract.
    require(p == q == (0x4d010000, 0x4d0f0000), "logger geometry differs")
    require(d[0] == 0x4bc80000 and d[1] == 0x4bd00000, "DTB slot differs")
    require(dtb_bytes <= d[1] - d[0], "candidate exceeds DTB slot")
    sizes = []
    for key in ("record-size", "console-size", "pmsg-size"):
        raw = ramoops.get(key, b"")
        require(len(raw) == 4, "invalid ramoops partition size")
        n = int.from_bytes(raw, "big")
        require(n and n & (n - 1) == 0, "ramoops size is not a power of two")
        sizes.append(n)
    if "samsung,a315f-legacy-layout" in ramoops:
        require(sizes == [0x1000, 0x40000, 0x10000],
                "legacy logger geometry differs")
        require(ramoops.get("ftrace-size") == struct.pack(">I", 0x1000),
                "legacy ftrace geometry differs")
        sizes.extend([0x40000, 0x1000])  # untouched bootloader console and ftrace
    require(sum(sizes) <= q[1] - q[0], "ramoops buffers exceed reservation")
    return {
        "pstore_and_ramoops_same_interval": True,
        "pstore_interval": list(p),
        "pstore_attribute_transition": "legacy no-map to candidate ramoops",
        "dt_table_interval": [d[0], d[0] + dtb_bytes],
        "dt_table_slot_interval": list(d),
        "dt_table_remaining_bytes": d[1] - d[0] - dtb_bytes,
        "ownership_transition_verified": False,
        "physical_handoff_verified": False,
    }


def audit(bundle, reference):
    image = (bundle / "Image").read_bytes()
    dt = (bundle / "dt/mt6768-a315f-reserved.dtb").read_bytes()
    config = (bundle / ".config").read_text()
    baseline = verify(image, dt, config)
    comparison = compare_fdt(baseline, dt, reference)
    candidate = parse(dt)[1]
    live = parse(reference)[1]
    geometry = ownership_geometry(candidate, live, 64 + len(dt))
    # An attached FDT need not contain any model identifier. Do not infer it.
    live_regions, _, _ = memory(live)
    candidate_regions, _, _ = memory(candidate)
    return {
        "schema": 1,
        "candidate_image_sha256": sha(image),
        "candidate_dtb_sha256": sha(dt),
        "candidate_ram_banks_base_size": [list(x) for x in candidate_regions],
        "reference_ram_banks_base_size": [list(x) for x in live_regions],
        "candidate_static_ram_covers_live": candidate_regions == live_regions,
        "reference_device_model_verified": False,
        "ownership_geometry": geometry,
        "conservative_reference_comparison": comparison,
        "ion_independent_fit_under_reference": "/reserved-memory/ion-carveout-heap" not in comparison["no_fit"],
        "legacy_ion_abi_verified": False,
        "flashable": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--reference-fdt", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.bundle, args.reference_fdt.read_bytes())
    args.out.write_text(json.dumps(result, indent=2) + "\n")
