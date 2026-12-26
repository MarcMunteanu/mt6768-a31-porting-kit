#!/usr/bin/env python3
"""Keep the clocks of the MT6768 power firmware running.

sspm_sel and spm_sel feed coprocessors that run their own firmware. No Linux
driver claims them, so clk_disable_unused() gates them. The SSPM then stops and
its watchdog resets the phone about 21 s after boot (CT-017, CT-018).
"""
import argparse
import re
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import check
else:
    from a31_66_rtc_dedup import check

CLOCKS = ("sspm_sel", "spm_sel")
MACRO = "MUX_GATE_CLR_SET_UPD"


def transform(source):
    for name in CLOCKS:
        # Entries without a gate bit belong to the disabled bring-up table.
        entry = re.compile(r"\t" + MACRO + r"(\(\w+,\s*\"" + name + r"\",[^()\"]*?,\s*\d+,\s*CLK_CFG_UPDATE,\s*\d+)\),")
        source, count = entry.subn("\t" + MACRO + r"_FLAGS\1, CLK_IS_CRITICAL),", source)
        check(count == 1, "expected one gated entry for " + name)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="clk-mt6768.c, changed in place")
    path = parser.parse_args().source
    path.write_text(transform(path.read_text()))


if __name__ == "__main__":
    main()
