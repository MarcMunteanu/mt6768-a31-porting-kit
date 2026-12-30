#!/usr/bin/env python3
"""Hide two Bluetooth commands that the chip announces and then rejects. See kernel/a31-6.6/bt/a31_bt_quirk.h."""
import shutil
import sys
from pathlib import Path

HEADER = Path(__file__).resolve().parents[1] / "kernel/a31-6.6/bt/a31_bt_quirk.h"
STATE = "static UINT8 i_buf[BT_BUFFER_SIZE]; /* Input buffer for read */\n"
OPEN = "\trstflag = 0;\n\tbt_ftrace_flag = 1;\n\tbtonflag = 1;\n"
READ = "\t\t} else {\t/* Got something from STP driver */\n"
CALL = """\t\t\tunsigned int rejected;

\t\t\tif (a31_bt_fix_rx(&a31_rx, i_buf, retval, &rejected))
\t\t\t\tpr_info("A31 bluetooth: hid the erroneous data reporting commands\\n");
\t\t\tif (rejected)
\t\t\t\tpr_info_ratelimited("A31 bluetooth: the chip does not know command 0x%04x\\n", rejected);
"""


def patch(text):
    for anchor in (STATE, OPEN, READ):
        if text.count(anchor) != 1:
            raise ValueError("unexpected Bluetooth driver: " + anchor.strip())
    if "a31_bt" in text:
        raise ValueError("already patched")
    text = text.replace(STATE, STATE + '#include "a31_bt_quirk.h"\nstatic struct a31_bt_rx a31_rx; /* under rd_mtx */\n')
    text = text.replace(OPEN, "\tmemset(&a31_rx, 0, sizeof(a31_rx));\n" + OPEN)
    return text.replace(READ, READ + CALL)


def main(source):
    path = Path(source)
    path.write_text(patch(path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    shutil.copy(HEADER, path.parent / HEADER.name)


if __name__ == "__main__":
    main(sys.argv[1])
