"""Preserve the observed A315F pstore no-map policy in the ramoops candidate.

Only a zero-length no-map property is added. This does not certify ownership,
bootloader fixups, runtime mapping, or a flashable image.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct

from a31_66_rtc_dedup import parse, check, cell

RAMOOPS = "/reserved-memory/ramoops@4d010000"
COMPAT = b"samsung,a31\0mediatek,MT6768\0"
EXPECTED = {
    "status": b"okay\0", "max-reason": cell(2),
    "pmsg-size": cell(0x40000), "console-size": cell(0x40000),
    "record-size": cell(0x20000),
    "reg": struct.pack(">QQ", 0x4d010000, 0xe0000),
    "compatible": b"ramoops\0",
}


def validate(nodes, nomap):
    check(nodes["/"]["compatible"] == COMPAT, "expected A31 root")
    for path in ("/", "/reserved-memory"):
        check(nodes[path]["#address-cells"] == cell(2) and
              nodes[path]["#size-cells"] == cell(2), "unexpected memory cell width")
    check(nodes["/reserved-memory"]["ranges"] == b"", "translated reserved memory")
    check(nodes["/mmc@11230000"].get("samsung,a31-stock-bootdevice-name") == b"",
          "expected A315F first-stage variant")
    expected = dict(EXPECTED, **({"no-map": b""} if nomap else {}))
    check(nodes[RAMOOPS] == expected, "unexpected ramoops policy or geometry")
    check(not any(p.startswith(RAMOOPS + "/") for p in nodes), "unexpected ramoops child")


def verify(before, after):
    h, nodes, _, names = parse(before)
    ah, actual, _, actual_names = parse(after)
    validate(nodes, False)
    validate(actual, True)
    expected = copy.deepcopy(nodes)
    expected[RAMOOPS]["no-map"] = b""
    check(actual == expected, "unexpected DT semantic mutation")
    check(before[h[4]:h[2]] == after[ah[4]:ah[2]], "changed FDT reservation map")
    check(h[0] == ah[0] and h[2] == ah[2] and h[4:9] == ah[4:9], "changed FDT identity")
    check(names == actual_names and all(ah[i] == h[i] + 12 for i in (1, 3, 9)),
          "unexpected FDT layout delta")
    check(len(after) - len(before) == 12, "unexpected property delta")
    return {"schema": 1, "input_sha256": hashlib.sha256(before).hexdigest(),
            "output_sha256": hashlib.sha256(after).hexdigest(),
            "changed_property": RAMOOPS + "/no-map", "changed_properties": 1,
            "base": "0x4d010000", "size": "0xe0000", "delta_bytes": 12,
            "reservation_map_unchanged": True, "runtime_mapping_verified": False,
            "ownership_verified": False, "physical_boot_verified": False,
            "flashable": False}


def transform(data):
    h, nodes, ends, names = parse(data)
    validate(nodes, False)
    check(b"no-map\0" in names, "missing existing no-map string")
    prop = cell(3) + cell(0) + cell(names.index(b"no-map\0"))
    pos = ends[RAMOOPS]
    result = bytearray(data[:pos] + prop + data[pos:])
    for index in (1, 3, 9):
        h[index] += len(prop)
    struct.pack_into(">10I", result, 0, *h)
    result = bytes(result)
    return result, verify(data, result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "report"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    result, report = transform(args.input.read_bytes())
    args.output.write_bytes(result)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
