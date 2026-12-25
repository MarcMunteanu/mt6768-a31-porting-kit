#!/usr/bin/env python3
"""Check that the stock A31 DTBO can be merged into the 6.6 boot DTB.

Offline check only: it proves label closure and a clean libfdt merge, not
bootloader behaviour or physical boot.
"""
import argparse
import hashlib
import json
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import parse, check
else:
    from a31_66_rtc_dedup import parse, check

CONTRACT = Path(__file__).resolve().parents[1] / "sources/a31-6.6-stock-dtbo-contract.json"
CONTAINER = "/a31-dtbo-compat"
BINDING = {"compatible", "reg", "device_type"}
# Boot-critical nodes that the stock 4.14 overlay must leave untouched.
PROTECTED = ("/memory", "/cpus", "/psci", "/timer", "/interrupt-controller",
             "/mmc@11230000", "/mmc@11240000")
# The packaged DTB carries ramoops at the root; see a31_66_lk_handoff.py.
RAMOOPS = ("/reserved-memory/ramoops@4d010000", "/ramoops@4d010000")


def contract():
    data = json.loads(CONTRACT.read_text())
    labels, inert = data["external_labels"], data["inert_labels"]
    check(labels == sorted(set(labels)) and set(inert) <= set(labels), "invalid DTBO contract")
    return set(labels), dict(inert)


def check_base(data):
    """Every external label must resolve; anchors must stay unbindable."""
    labels, inert = contract()
    nodes = parse(data)[1]
    symbols = {k: v.rstrip(b"\0").decode() for k, v in nodes.get("/__symbols__", {}).items()}
    missing = sorted(labels - symbols.keys())
    check(not missing, "stock DTBO labels missing from base: " + ", ".join(missing))
    dangling = sorted(name for name in labels if symbols[name] not in nodes)
    check(not dangling, "stock DTBO labels are dangling: " + ", ".join(dangling))
    for name in labels:
        path = symbols[name]
        if name in inert:
            check(path == CONTAINER + "/" + inert[name], "unexpected anchor path: " + name)
            check(not BINDING & nodes[path].keys(), "anchor is bindable: " + name)
        else:
            check(not path.startswith(CONTAINER), "real label uses an anchor: " + name)
    check(not BINDING & nodes[CONTAINER].keys(), "anchor container is bindable")
    return nodes


def check_overlay(data):
    """The overlay must ask for exactly the audited external labels."""
    labels, _ = contract()
    actual = set(parse(data)[1].get("/__fixups__", {}))
    check(actual == labels, "stock DTBO label drift: " + ", ".join(sorted(actual ^ labels)))


def check_i2c(nodes):
    """Two enabled children with one address on a bus: Linux creates only the first."""
    seen = {}
    for path, props in nodes.items():
        bus = path.rpartition("/")[0]
        if not bus.rpartition("/")[2].startswith("i2c@") or "compatible" not in props \
                or len(props.get("reg", b"")) != 4 or props.get("status") == b"disabled\0":
            continue
        key = (bus, props["reg"])
        check(key not in seen, "duplicate I2C device: %s and %s" % (seen.get(key), path))
        seen[key] = path


def check_known_duplicate(nodes):
    """Negative control for DTBs built before CT-010, which carry the duplicate."""
    try:
        check_i2c(nodes)
    except ValueError as error:
        check("s2mu106" in str(error), str(error))
    else:
        raise ValueError("expected duplicate I2C device is gone; drop --known-i2c-duplicate")


def check_merged(base, merged, known_duplicate=False):
    """Compare boot-critical nodes and anchors across the merge."""
    before, after = check_base(base), parse(merged)[1]
    (check_known_duplicate if known_duplicate else check_i2c)(after)
    ramoops = [p for p in RAMOOPS if p in before]
    check(len(ramoops) == 1 and [p for p in RAMOOPS if p in after] == ramoops, "unexpected ramoops owner")
    for root in PROTECTED + tuple(ramoops):
        def subtree(nodes):
            return {p: v for p, v in nodes.items() if p == root or p.startswith(root + "/")}
        check(bool(subtree(before)), "protected node absent: " + root)
        check(subtree(before) == subtree(after), "stock DTBO changed " + root)
    _, inert = contract()
    for name in inert.values():
        check(not BINDING & after[CONTAINER + "/" + name].keys(), "merge made anchor bindable: " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--overlay", type=Path)
    parser.add_argument("--merged", type=Path)
    parser.add_argument("--known-i2c-duplicate", action="store_true",
                        help="require the S2MU106 duplicate of DTBs built before CT-010")
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    if not (args.base or args.overlay) or (args.merged and not args.base):
        parser.error("supply --base and/or --overlay; --merged requires --base")
    inputs = {k: getattr(args, k).read_bytes() for k in ("base", "overlay", "merged") if getattr(args, k)}
    if "base" in inputs:
        check_base(inputs["base"])
    if "overlay" in inputs:
        check_overlay(inputs["overlay"])
    if "merged" in inputs:
        check_merged(inputs["base"], inputs["merged"], args.known_i2c_duplicate)
    report = {"schema": 1, "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in inputs.items()},
              "label_closure": "base" in inputs, "overlay_labels_match": "overlay" in inputs,
              "protected_nodes_unchanged": "merged" in inputs,
              "bootloader_merge_verified": False, "physical_boot_verified": False}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
