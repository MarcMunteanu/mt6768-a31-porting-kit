#!/usr/bin/env python3
"""Add /dev/ion and /proc/ged with the stock 4.14 interface to Linux 6.6.

  configure KERNEL A31_STOCK | verify KERNEL

Both drivers are our own, in kernel/a31-6.6/ion. a31_ion.c gets its memory from the DMA-BUF heaps.
a31_ged.c keeps the facts that gralloc attaches to each image.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "kernel/a31-6.6/ion"
TARGET = "drivers/misc/a31_ion"
STOCK_HEADER = "drivers/staging/android/uapi/ion.h"
STOCK_GED = "drivers/misc/mediatek/gpu/ged/include/ged_bridge_id.h"
KCONFIG = """config A31_ION
	bool "Galaxy A31 /dev/ion and /proc/ged"
	depends on ARM64 && DMABUF_HEAPS_SYSTEM=y

"""


def check_stock(text):
    """The numbers of the stock commands must be those of our header."""
    ours = (ROOT / "a31_ion_abi.h").read_text()
    for name in ("ALLOC", "FREE", "MAP", "SHARE", "IMPORT", "CUSTOM", "SYNC", "HEAP_QUERY"):
        stock = re.findall(rf"#define ION_IOC_{name}\s+_IOWR\(ION_IOC_MAGIC,\s*(\d+),", text)
        mine = re.findall(rf"#define ION_IOC_{name}\s+_IOWR\('I', (\d+),", ours)
        if len(stock) != 1 or stock != mine:
            raise ValueError(f"ION_IOC_{name}: stock {stock}, ours {mine}")


def check_ged(text):
    pattern = r"^#define (GED_BRIDGE_COMMAND_\w+)\s+(\d+)$"
    ours = re.findall(pattern, (ROOT / "a31_ged_abi.h").read_text(), re.M)
    if not ours or ours != re.findall(pattern, text, re.M):
        raise ValueError("the GED commands differ from the stock header")


def configure(kernel, stock):
    check_stock((stock / STOCK_HEADER).read_text())
    check_ged((stock / STOCK_GED).read_text())
    target = kernel / TARGET
    shutil.copytree(ROOT, target)
    (target / "Makefile").write_text(
        "obj-$(CONFIG_A31_ION) += a31_ion.o a31_ged.o\n"
        "# The kernel checks the type of every indirect call when it runs (CFI).\n"
        "ccflags-y += -Werror=incompatible-function-pointer-types-strict\n")
    misc = kernel / "drivers/misc"
    text = (misc / "Kconfig").read_text()
    if text.count("\nendmenu") != 1:
        raise ValueError("unexpected drivers/misc/Kconfig")
    (misc / "Kconfig").write_text(text.replace("\nendmenu", "\n" + KCONFIG + "endmenu"))
    with (misc / "Makefile").open("a") as makefile:
        makefile.write("\nobj-$(CONFIG_A31_ION)\t+= a31_ion/\n")
    subprocess.run([str(kernel / "scripts/config"), "--file", str(kernel / ".config"), "-e", "A31_ION"], check=True)
    make = ["make", "-C", str(kernel), "ARCH=arm64", "LLVM=1"]
    subprocess.run([*make, "olddefconfig"], check=True)
    if "CONFIG_A31_ION=y" not in (kernel / ".config").read_text().split("\n"):
        raise ValueError("CONFIG_A31_ION was not accepted")
    subprocess.run([*make, "-k", TARGET + "/"], check=True)


def verify(kernel):
    symbols = (kernel / "System.map").read_text()
    for name in ("a31_ion_ioctl", "a31_ion_compat_ioctl", "a31_ion_init", "a31_ged_ioctl", "a31_ged_compat_ioctl"):
        if len(re.findall(rf" [tT] {name}$", symbols, re.M)) != 1:
            raise ValueError("not linked once: " + name)
    print("/dev/ion and /proc/ged are in the Image")


if __name__ == "__main__":
    if sys.argv[1:2] == ["configure"] and len(sys.argv) == 4:
        configure(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif sys.argv[1:2] == ["verify"] and len(sys.argv) == 3:
        verify(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
