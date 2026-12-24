# SPDX-License-Identifier: GPL-2.0
#!/usr/bin/env python3
"""Opt-in A315F legacy ramoops geometry, preserving the bootloader console.

Evidence: effective parameters from the owner's working 4.14.186 kernel and
Samsung SM-A315F 7094c6dc fs/pstore/ram.c. Default native layout stays unchanged.
No claim of early kernel entry, log persistence or physical boot success.
"""
import argparse
import copy
import hashlib
import json
import struct
from pathlib import Path
from a31_66_rtc_dedup import parse, check, cell
from a31_66_first_boot_memory import RAMOOPS, EXPECTED, validate

PROPERTY = "samsung,a315f-legacy-layout"
VALUES = {"record-size": 0x1000, "console-size": 0x40000,
          "ftrace-size": 0x1000, "pmsg-size": 0x10000,
          "mem-type": 0, "ecc-size": 0, "flags": 0}
DECL = "\tphys_addr_t paddr;\n\tint err = -EINVAL;"
GUARD_ANCHOR = "\tif (pdata->record_size && !is_power_of_2(pdata->record_size))"
GUARD = '''	/* A315F recovery reads the Samsung 4.14 persistent-memory layout. */
	a31_legacy = of_property_read_bool(dev_of_node(dev),
					 "samsung,a315f-legacy-layout");
	if (a31_legacy &&
	    (!of_machine_is_compatible("samsung,a31") ||
	     pdata->mem_address != 0x4d010000 || pdata->mem_size != 0xe0000 ||
	     pdata->record_size != 0x1000 || pdata->console_size != 0x40000 ||
	     pdata->ftrace_size != 0x1000 || pdata->pmsg_size != 0x10000 ||
	     pdata->mem_type || pdata->ecc_info.ecc_size || pdata->flags)) {
		dev_err(dev, "unsupported A315F legacy ramoops geometry\\n");
		err = -EINVAL;
		goto fail_out;
	}

'''
DUMP = '''	dump_mem_sz = cxt->size - cxt->console_size - cxt->ftrace_size
			- cxt->pmsg_size;'''
PMSG = '''	err = ramoops_init_prz("pmsg", dev, cxt, &cxt->mprz, &paddr,
				cxt->pmsg_size, 0);
	if (err)
		goto fail_init;
'''
FTRACE = "\tcxt->max_ftrace_cnt = (cxt->flags & RAMOOPS_FLAG_FTRACE_PER_CPU)"
END = "\tcxt->pstore.data = cxt;"


def replace_once(text, before, after):
    check(text.count(before) == 1, "source drift or already applied: " + before[:60])
    return text.replace(before, after, 1)


def patch_source(text):
    check(PROPERTY not in text, "ramoops layout already patched")
    # Fail closed on allocation order changes in the source-locked kernel.
    start = text.index(DUMP)
    end = text.index(END, start)
    block = text[start:end]
    check(block.index('"dmesg"') < block.index('"console"') <
          block.index('"pmsg"') < block.index('"ftrace"'), "unexpected native allocation order")
    text = replace_once(text, DECL, "\tphys_addr_t paddr;\n\tbool a31_legacy;\n\tint err = -EINVAL;")
    text = replace_once(text, GUARD_ANCHOR, GUARD + GUARD_ANCHOR)
    # Validate subtraction before allocating persistent zones; malformed
    # geometry must not wrap an unsigned size into a huge dump region.
    text = replace_once(text, DUMP, '''\tif (a31_legacy &&
\t    cxt->size <= 2 * cxt->console_size + cxt->ftrace_size +
\t                 cxt->pmsg_size) {
\t\terr = -EINVAL;
\t\tgoto fail_init;
\t}
''' + DUMP[:-1] + " - (a31_legacy ? cxt->console_size : 0);")
    text = replace_once(text, PMSG, '''	/* Keep Samsung's bootloader console reserved and completely untouched. */
	if (a31_legacy)
		paddr += cxt->console_size;
	else {
''' + "\n".join("\t" + l for l in PMSG.rstrip().splitlines()) + "\n\t}\n")
    text = replace_once(text, END, '''	if (a31_legacy) {
''' + "\n".join("\t" + l for l in PMSG.rstrip().splitlines()) + '''
		pr_info("A31 v4 ramoops: legacy console/pmsg layout\\n");
	}

''' + END)
    return text


def verify_recovery_reference():
    """Reject drift between the compiled legacy geometry and both measured readers."""
    evidence = Path(__file__).resolve().parents[1] / "sources/a31-6.6-ramoops-layout-evidence.json"
    data = json.loads(evidence.read_text())
    expected = {"mem_address": 0x4d010000, "mem_size": 0xe0000,
                "record_size": VALUES["record-size"], "console_size": VALUES["console-size"],
                "ftrace_size": VALUES["ftrace-size"], "pmsg_size": VALUES["pmsg-size"],
                "mem_type": VALUES["mem-type"], "ecc": VALUES["ecc-size"]}
    for reference in (data["effective_parameters"],
                      data["recovery_crosscheck"]["effective_parameters"]):
        check(all(reference.get(k) == v for k, v in expected.items()),
              "measured recovery ramoops geometry drift")
    check(data["recovery_crosscheck"]["effective_parameters"]["dump_oops"] == 1,
          "unexpected recovery dump policy")
    check(data["source"]["order"] == ["dump", "console", "bconsole", "ftrace", "pmsg"],
          "unexpected legacy allocation order")


def transform_dtb(data):
    verify_recovery_reference()
    h, nodes, _, names = parse(data)
    validate(nodes, True)
    # Detect an already-present firmware pstore alias before producing a
    # second Linux owner of the same physical persistent memory.
    for path, props in nodes.items():
        if path == RAMOOPS or not path.startswith("/reserved-memory/"):
            continue
        if props.get("status") == b"disabled\\0":
            continue
        reg = props.get("reg", b"")
        if len(reg) % 16:
            continue
        for offset in range(0, len(reg), 16):
            base, size = struct.unpack_from(">QQ", reg, offset)
            check(not (size and base < 0x4d0f0000 and base + size > 0x4d010000),
                  "overlapping persistent RAM reservation: " + path)
    expected = copy.deepcopy(nodes)
    expected[RAMOOPS].update({k: cell(v) for k, v in VALUES.items()})
    expected[RAMOOPS][PROPERTY] = b""
    # Re-encode the target node's properties only; leave all other tokens intact.
    pos = h[2]
    end = h[2] + h[9]
    target = None
    stack = []
    def pad(b):
        return b + bytes(-len(b) % 4)
    while pos < end:
        token = struct.unpack_from(">I", data, pos)[0]
        tstart = pos
        pos += 4
        if token == 1:
            name_end = data.index(b"\0", pos)
            name = data[pos:name_end].decode()
            stack.append(name)
            pos = (name_end + 4) & ~3
            if "/".join(stack) == RAMOOPS:
                target = pos
        elif token == 2:
            if "/".join(stack) == RAMOOPS:
                check(target is not None, "missing target start")
                strings = names
                props = b""
                for key, value in expected[RAMOOPS].items():
                    kb = key.encode() + b"\0"
                    if kb not in strings:
                        strings += kb
                    props += cell(3) + cell(len(value)) + cell(strings.index(kb)) + pad(value)
                body = data[h[2]:target] + props + data[tstart:h[2]+h[9]]
                newh = list(h)
                delta = len(body) - h[9]
                newh[1] += delta + len(strings) - len(names)
                newh[3] += delta
                newh[8] = len(strings)
                newh[9] = len(body)
                result = struct.pack(">10I", *newh) + data[40:h[2]] + body + strings
                actual = parse(result)[1]
                check(actual == expected, "unexpected DT mutation")
                check(result[newh[4]:newh[2]] == data[h[4]:h[2]], "reservation map mutation")
                return result, {"schema": 1, "input_sha256": sha(data), "output_sha256": sha(result),
                    "base": "0x4d010000", "size": "0xe0000", "layout": "a315f-legacy-v4",
                    "dump": ["0x4d010000", "0x4f000"],
                    "console": ["0x4d05f000", "0x40000"],
                    "bootloader_console_preserved": ["0x4d09f000", "0x40000"],
                    "ftrace": ["0x4d0df000", "0x1000"],
                    "pmsg": ["0x4d0e0000", "0x10000"],
                    "ftrace_reader_compatibility_verified": False,
                    "physical_logging_verified": False, "physical_boot_verified": False}
            stack.pop()
        elif token == 3:
            n = struct.unpack_from(">I", data, pos)[0]
            pos = (pos + 8 + n + 3) & ~3
        elif token == 4:
            pass
        elif token == 9:
            break
        else:
            raise ValueError("invalid FDT token")
    raise ValueError("ramoops node missing")


def sha(data):
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="mode", required=True)
    source = sub.add_parser("source")
    source.add_argument("path", type=Path)
    dt = sub.add_parser("dtb")
    dt.add_argument("input", type=Path)
    dt.add_argument("output", type=Path)
    for parser in (source, dt):
        parser.add_argument("report", type=Path)
    args = cli.parse_args()
    if args.mode == "source":
        before = args.path.read_text()
        after = patch_source(before)
        args.path.write_text(after)
        report = {"schema": 1, "source_sha256": sha(before.encode()),
                  "patched_sha256": sha(after.encode()), "physical_logging_verified": False}
    else:
        result, report = transform_dtb(args.input.read_bytes())
        args.output.write_bytes(result)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
