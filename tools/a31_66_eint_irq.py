#!/usr/bin/env python3
"""Normalize the two verified legacy EINT interrupt specifiers offline.

The stock irq_domain_simple_ops translates only the first two cells. The
native EINT driver must use the same domain contract before conversion.
The extra legacy cells are retained in the report. The donor-only MT6370
node is not certified as actual A31 hardware. No live driver is enabled.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from a31_66_dtb_boot_deps import Fdt

PIN = "20170af3979a5f3b3ca55337ebd00f115f86494ecd7e91188bc2f54c8ffabd77"
PCTL = "/pinctrl"
EXPECTED = {
    "/pwrap@1000d000/mt6358-pmic": [144, 4, 144, 0],
    "/i2c@11016000/mt6370@34": [20, 8, 20, 0],
}


def validate_domain(eint, domain):
    # Reject a custom xlate or a change in the expected domain registration.
    if not re.search(r'irq_domain_add_linear\s*\([^;]+&irq_domain_simple_ops\s*,\s*NULL\s*\)', eint, re.S):
        raise ValueError("unreviewed native EINT domain")
    if not re.search(r'const struct irq_domain_ops irq_domain_simple_ops\s*=\s*\{\s*\.xlate\s*=\s*irq_domain_xlate_onetwocell\s*,?\s*\};', domain):
        raise ValueError("unreviewed simple domain operations")
    match = re.search(r'int irq_domain_xlate_onetwocell\([^{}]*\)\s*\{([^{}]*)\}', domain, re.S)
    if not match:
        raise ValueError("missing simple domain translation")
    body = match[1]
    if not re.search(r'\*out_hwirq\s*=\s*intspec\[0\]\s*;', body) or not re.search(r'\*out_type\s*=\s*intspec\[1\]\s*&\s*IRQ_TYPE_SENSE_MASK\s*;', body):
        raise ValueError("unexpected IRQ translation")
    if re.search(r'intspec\[(?![01]\])', body):
        raise ValueError("additional interrupt cells consumed")


def plan(fdt):
    if fdt.cells(PCTL, "#interrupt-cells") != [4]:
        raise ValueError("unexpected pinctrl interrupt width")
    ph = fdt.cells(PCTL, "phandle")
    if len(ph) != 1:
        raise ValueError("invalid controller phandle")
    consumers = {}
    for node, props in fdt.nodes.items():
        if "interrupts-extended" in props or "interrupt-map" in props:
            raise ValueError("extended interrupt graph needs review")
        if "interrupts" not in props:
            continue
        current = node
        while "interrupt-parent" not in fdt.nodes[current]:
            if current == "/":
                raise ValueError("missing interrupt parent")
            current = current.rsplit("/", 1)[0] or "/"
        if fdt.cells(current, "interrupt-parent") == ph:
            consumers[node] = fdt.cells(node, "interrupts")
    if consumers != EXPECTED:
        raise ValueError("unexpected EINT consumer graph: " + repr(consumers))
    for node, spec in consumers.items():
        if spec[0] >= 186 or spec[1] not in (1, 2, 3, 4, 8) or spec[2:] != [spec[0], 0]:
            raise ValueError("unreviewed legacy IRQ metadata")
    return consumers


def apply(base, out, report, native_eint, native_domain, stock_eint, stock_domain):
    if hashlib.sha256(base.read_bytes()).hexdigest() != PIN:
        raise ValueError("unreviewed EINT resource candidate")
    validate_domain(stock_eint.read_text(), stock_domain.read_text())
    validate_domain(native_eint.read_text(), native_domain.read_text())
    before = Fdt(base)
    consumers = plan(before)
    if base.resolve() == out.resolve():
        raise ValueError("refuse in-place DT change")
    shutil.copyfile(base, out)
    try:
        for node, spec in consumers.items():
            subprocess.run(["fdtput", "-t", "x", str(out), node, "interrupts",
                            format(spec[0], "x"), format(spec[1], "x")], check=True)
        subprocess.run(["fdtput", "-t", "x", str(out), PCTL, "#interrupt-cells", "2"], check=True)
        after = Fdt(out)
        expected = {(node, "interrupts") for node in consumers} | {(PCTL, "#interrupt-cells")}
        if before.nodes.keys() != after.nodes.keys():
            raise ValueError("unexpected node changes")
        actual = {(node, key) for node in before.nodes for key in before.nodes[node].keys() | after.nodes[node].keys()
                  if before.nodes[node].get(key) != after.nodes[node].get(key)}
        if actual != expected or after.cells(PCTL, "#interrupt-cells") != [2]:
            raise ValueError("unexpected changes")
        if any(after.cells(node, "interrupts") != spec[:2] for node, spec in consumers.items()):
            raise ValueError("IRQ mapping changed")
        report.write_text(json.dumps({
            "base_sha256": PIN,
            "candidate_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            "irq_domain_translation": "stock and native simple one/two-cell",
            "consumers": {n: {"legacy": s, "native": s[:2], "stock_board_verified": "mt6358-pmic" in n}
                          for n, s in consumers.items()},
            "parent_irq_unchanged": True,
            "physical_irq_verified": False,
            "flashable": False,
            "remaining": ["EINT port/line geometry", "debounce", "donor-only MT6370 hardware identity", "live probe"]
        }, indent=2) + "\n")
    except BaseException:
        out.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "output", "report", "native_eint", "native_domain", "stock_eint", "stock_domain"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    apply(a.base, a.output, a.report, a.native_eint, a.native_domain, a.stock_eint, a.stock_domain)
