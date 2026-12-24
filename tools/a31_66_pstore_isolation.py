#!/usr/bin/env python3
"""Experimental DTB variant: retain no-map reservation, remove ramoops binding."""
import argparse
import hashlib
import struct
import json
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import parse, check
else:
    from a31_66_rtc_dedup import parse, check

NODE = "/reserved-memory/ramoops@4d010000"

def transform(data):
    h, nodes, _, names = parse(data)
    check(b"samsung,a31" in nodes["/"]["compatible"].split(b"\0"), "not A31")
    props = nodes[NODE]
    check(props.get("reg") == struct.pack(">QQ", 0x4d010000, 0xe0000), "wrong region")
    check(props.get("no-map") == b"", "missing no-map")
    check(props.get("compatible") == b"ramoops\0", "unexpected binding")
    # Same length, no changes to offsets, node status or reservation map.
    replacement = b"a31test\0"
    # Avoid platform bus name fallback matching the ramoops driver.
    old_name = b"ramoops@4d010000"
    new_name = b"a31test@4d010000"
    pos = h[2]
    stack = []
    result = bytearray(data)
    changed = 0
    while pos < h[2] + h[9]:
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == 1:
            end = data.index(b"\0", pos)
            stack.append(data[pos:end].decode())
            if "/".join(stack) == NODE:
                check(data[pos:end] == old_name, "unexpected node name")
                result[pos:end] = new_name
            pos = (end + 4) & ~3
        elif token == 2:
            stack.pop()
        elif token == 3:
            size, key = struct.unpack_from(">II", data, pos)
            pos += 8
            if "/".join(stack) == NODE and names[key:].split(b"\0", 1)[0] == b"compatible":
                check(size == len(replacement), "wrong property length")
                result[pos:pos+size] = replacement
                changed += 1
            pos = (pos + size + 3) & ~3
        elif token == 9:
            break
        elif token != 4:
            raise ValueError("invalid token")
    check(changed == 1, "expected one binding change")
    props["compatible"] = replacement
    result = bytes(result)
    nodes[NODE.replace("ramoops@", "a31test@")] = nodes.pop(NODE)
    check(parse(result)[1] == nodes, "unexpected DT change")
    check(result[h[4]:h[2]] == data[h[4]:h[2]], "reservation map changed")
    return result, {"profile": "pstore-binding-isolation", "input_sha256": hashlib.sha256(data).hexdigest(),
                    "output_sha256": hashlib.sha256(result).hexdigest(),
                    "physical_boot_verified": False, "pstore_logging_expected": False, "driver_isolation_verified": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "report"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    result, report = transform(a.input.read_bytes())
    with a.output.open("xb") as f:
        f.write(result)
    with a.report.open("x") as f:
        json.dump(report, f, indent=2)
