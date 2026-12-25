#!/usr/bin/env python3
"""Move ramoops out of /reserved-memory, where the A31 bootloader rejects it.

LK reserves 0x4d010000 itself, then halts in reserved_memory_conflict_check()
if any /reserved-memory child of the merged DTB overlaps one of its own blocks.
Linux 6.6 also probes a ramoops node at the root, and LK's own no-map node keeps
the region reserved. Offline check only: no claim about physical boot.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import parse, check, cell
else:
    from a31_66_rtc_dedup import parse, check, cell

CONTRACT = Path(__file__).resolve().parents[1] / "sources/a31-lk-reservations.json"
PARENT = "/reserved-memory"
OLD = PARENT + "/ramoops@4d010000"
NEW = "/ramoops@4d010000"
REGION = (0x4d010000, 0xe0000)


def lk_blocks():
    return [(b["name"], int(b["start"], 16), int(b["end"], 16))
            for b in json.loads(CONTRACT.read_text())["blocks"]]


def conflicts(nodes, blocks=None):
    """Repeat LK's check: first reg pair of each direct reserved-memory child."""
    found = []
    for path, props in nodes.items():
        if path.rpartition("/")[0] != PARENT or "reg" not in props:
            continue
        check(len(props["reg"]) >= 16, "short reserved-memory reg: " + path)
        start, size = struct.unpack_from(">QQ", props["reg"])
        for name, low, high in lk_blocks() if blocks is None else blocks:
            if start < high and low < start + size:
                found.append((path, name))
    return found


def validate_ramoops(nodes, path):
    props = nodes[path]
    check(props.get("compatible") == b"ramoops\0" and
          props.get("reg") == struct.pack(">QQ", *REGION) and
          props.get("no-map") == b"" and
          props.get("status", b"okay\0") in (b"okay\0", b"ok\0"),
          "unexpected ramoops node")
    check(not any(p.startswith(path + "/") for p in nodes), "unexpected ramoops child")
    for parent_path in ("/", PARENT):
        check(nodes[parent_path].get("#address-cells") == nodes[parent_path].get("#size-cells") == cell(2),
              "unexpected cells: " + parent_path)


def verify(nodes):
    found = conflicts(nodes)
    check(not found, "LK would halt: " + ", ".join(p + " overlaps " + b for p, b in found))
    check(NEW in nodes and OLD not in nodes, "ramoops is not at the root")
    validate_ramoops(nodes, NEW)


def node_start(data, header, wanted):
    """Offset of a node's FDT_BEGIN_NODE token. The tree was validated by parse()."""
    pos, stack = header[2], []
    while True:
        token, = struct.unpack_from(">I", data, pos)
        if token == 1:
            end = data.index(b"\0", pos + 4)
            stack.append(data[pos + 4:end].decode())
            if "/".join(stack) == wanted:
                return pos
            pos = (end + 4) & ~3
        elif token == 2:
            stack.pop()
            pos += 4
        elif token == 3:
            size, = struct.unpack_from(">I", data, pos + 4)
            pos = (pos + 15 + size) & ~3
        elif token == 4:
            pos += 4
        else:
            raise ValueError("node absent: " + wanted)


def transform(data):
    header, nodes, ends, _ = parse(data)
    if NEW in nodes and OLD not in nodes:
        verify(nodes)
        return data
    check(OLD in nodes and NEW not in nodes, "ramoops is not in /reserved-memory")
    validate_ramoops(nodes, OLD)
    check(not any(OLD.encode() in value for p in nodes.values() for value in p.values()),
          "ramoops path is referenced")
    parent, start = node_start(data, header, PARENT), node_start(data, header, OLD)
    stop = ends[OLD] + 4
    # Same bytes in a new place: sizes, offsets and strings stay as they were.
    result = data[:parent] + data[start:stop] + data[parent:start] + data[stop:]
    actual = parse(result)[1]
    expected = {(NEW if p == OLD else p): v for p, v in nodes.items()}
    check(actual == expected and len(result) == len(data), "unexpected DT mutation")
    verify(actual)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, help="write the moved DTB; omit to only verify the input")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    data = args.input.read_bytes()
    result = transform(data) if args.out else data
    verify(parse(result)[1])
    if args.out:
        args.out.write_bytes(result)
    report = {"schema": 1, "input_sha256": hashlib.sha256(data).hexdigest(),
              "output_sha256": hashlib.sha256(result).hexdigest(), "lk_conflicts": [],
              "physical_boot_verified": False}
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
