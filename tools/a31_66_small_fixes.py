#!/usr/bin/env python3
"""Correct two small errors that image 77 reported on the phone.

  configure KERNEL | verify KERNEL

- The MMC driver registers its trace function once for each of its two hosts, and the kernel warns about the second time.
  The hosts are probed at the same time, so the first one is found with an atomic operation.
- When memory is short for a moment, a read ahead of EROFS fails on purpose and the page is read again later. The kernel
  printed a page of text each time. Linux 6.7 and newer are silent here, too.
"""
import re
import sys
from pathlib import Path

EDITS = {
    "drivers/mmc/host/a31-native/mtk-mmc.c": (
        "static int msdc_install_tracepoints(struct msdc_host *host)\n{\n	int i;\n",
        "static int msdc_install_tracepoints(struct msdc_host *host)\n{\n	static atomic_t a31_installed;\n	int i;\n\n"
        "	if (atomic_xchg(&a31_installed, 1))\n		return 0;\n"),
    "fs/erofs/zdata.c": (
        "						GFP_NOWAIT | __GFP_NORETRY\n",
        "						GFP_NOWAIT | __GFP_NORETRY | __GFP_NOWARN\n"),
}


def port(name, text):
    old, new = EDITS[name]
    if text.count(old) != 1:
        raise ValueError("unexpected source: " + name)
    return text.replace(old, new)


def configure(kernel):
    results = {name: port(name, (kernel / name).read_text(encoding="utf-8")) for name in EDITS}
    for name, text in results.items():
        (kernel / name).write_text(text, encoding="utf-8", newline="\n")


def verify(kernel):
    symbols = (kernel / "System.map").read_text()
    # Clang puts the name of the function before the name of a static variable in it.
    if len(re.findall(r" b (?:\w+\.)?a31_installed(?:\.\d+)?$", symbols, re.M)) != 1:
        raise ValueError("the trace function of the MMC driver is not limited to one host")
    for name, (_, new) in EDITS.items():
        if (kernel / name).read_text(encoding="utf-8").count(new) != 1:
            raise ValueError("not corrected: " + name)
    print("The two small corrections are in the kernel")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("configure", "verify"):
        sys.exit(__doc__)
    {"configure": configure, "verify": verify}[sys.argv[1]](Path(sys.argv[2]))
