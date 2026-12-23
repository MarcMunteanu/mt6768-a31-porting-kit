# SPDX-License-Identifier: GPL-2.0
"""Instrument stable Linux init boundaries; printk retention is not guaranteed."""
from pathlib import Path
import sys

STAGES = (
    ("setup_arch(&command_line);", "ARCH_SETUP_RETURNED"),
    ("console_init();", "CONSOLE_INIT_RETURNED"),
    ("do_basic_setup();", "BASIC_SETUP_RETURNED"),
)

def instrument(source):
    for anchor, stage in STAGES:
        needle = "\t" + anchor + "\n"
        marker = '\tpr_notice("LUXURY_V43_STAGE: ' + stage + '\\n");\n'
        if source.count(needle) != 1:
            raise ValueError("unexpected init source anchor: " + anchor)
        if marker in source:
            if source.count(marker) != 1 or needle + marker not in source:
                raise ValueError("misplaced boot marker: " + stage)
        else:
            source = source.replace(needle, needle + marker)
    anchor = "\tsetup_arch(&command_line);\n"
    before = '\tpr_notice("LUXURY_V43_STAGE: ARCH_SETUP_ENTERED\\n");\n'
    if before not in source:
        source = source.replace(anchor, before + anchor)
    # setup_arch has completed memblock discovery; report actual usable RAM.
    include = "#include <linux/memblock.h>\n"
    if include not in source:
        source = include + source
    marker = '\tpr_notice("LUXURY_DRAM: memblock_bytes=%llu\\n", (unsigned long long)memblock_phys_mem_size());\n'
    anchor = '\tpr_notice("LUXURY_V43_STAGE: ARCH_SETUP_RETURNED\\n");\n'
    if marker not in source:
        source = source.replace(anchor, anchor + marker)
    return source

if __name__ == "__main__":
    path = Path(sys.argv[1])
    original = path.read_text()
    result = instrument(original)
    if result != original:
        path.write_text(result)
