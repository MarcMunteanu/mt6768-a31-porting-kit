#!/usr/bin/env python3
"""Let the A31 storage controllers probe while DVFSRC stays disabled.

The DVFSRC driver returns -ENODEV until its voltages are reviewed on hardware.
fw_devlink then holds back every consumer that names it, so eMMC never probes.
The MSDC driver treats dvfsrc-vcore as optional. Without the property, vcore
stays at the bootloader level: the PMIC buck is always-on and nothing scales it.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
if __package__:
    from .a31_66_lk_handoff import node_start
    from .a31_66_rtc_dedup import parse, check
else:
    from a31_66_lk_handoff import node_start
    from a31_66_rtc_dedup import parse, check

HOSTS = ("/mmc@11230000", "/mmc@11240000")
SUPPLY = "dvfsrc-vcore-supply"
OPT_IN = "samsung,a315f-vcore-verified"
BUCK = "/pwrap@1000d000/mt6358-pmic/mt6358regulator/buck_vcore"


def verify(nodes):
    check(not any(OPT_IN in props for props in nodes.values()), "DVFSRC is enabled; keep its consumers")
    check(nodes.get(BUCK, {}).get("regulator-always-on") == b"", "vcore buck is not always-on")
    for host in HOSTS:
        check(host in nodes, "storage controller absent: " + host)
        check(SUPPLY not in nodes[host], "storage waits for DVFSRC: " + host)


def property_span(data, header, path, name):
    """Start and end of one property of a node, in a tree validated by parse()."""
    pos = node_start(data, header, path)
    pos = (data.index(b"\0", pos + 4) + 4) & ~3
    while True:
        token, = struct.unpack_from(">I", data, pos)
        if token == 4:
            pos += 4
            continue
        check(token == 3, "property absent: " + path + " " + name)
        size, offset = struct.unpack_from(">II", data, pos + 4)
        end = (pos + 15 + size) & ~3
        start = header[3] + offset
        if data[start:data.index(b"\0", start)].decode() == name:
            return pos, end
        pos = end


def transform(data):
    header, nodes = parse(data)[:2]
    result = data
    for host in HOSTS:
        if SUPPLY in nodes.get(host, {}):
            start, end = property_span(result, header, host, SUPPLY)
            # FDT_NOP keeps every offset in the tree unchanged.
            result = result[:start] + struct.pack(">I", 4) * ((end - start) // 4) + result[end:]
    actual = parse(result)[1]
    expected = {p: {k: v for k, v in props.items() if p not in HOSTS or k != SUPPLY}
                for p, props in nodes.items()}
    check(actual == expected and len(result) == len(data), "unexpected DT mutation")
    verify(actual)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, help="write the changed DTB; omit to only verify the input")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    data = args.input.read_bytes()
    result = transform(data) if args.out else data
    verify(parse(result)[1])
    if args.out:
        args.out.write_bytes(result)
    report = json.dumps({"schema": 1, "input_sha256": hashlib.sha256(data).hexdigest(),
                         "output_sha256": hashlib.sha256(result).hexdigest(),
                         "dvfsrc_enabled": False, "physical_boot_verified": False})
    if args.report:
        args.report.write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
