#!/usr/bin/env python3
"""Add the display devices of the stock 4.14 kernel, for its hardware composer library.

  configure KERNEL A31_STOCK | verify KERNEL

The driver is our own: kernel/a31-6.6/disp_mgr/a31_disp_mgr.c. The structures of its commands come from
the pinned stock header. It draws through a31_66_display.sh, which must be configured first.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "kernel/a31-6.6"
TARGET = "drivers/misc/a31_disp_mgr"
STOCK_HEADER = "drivers/misc/mediatek/video/include/disp_session.h"
KCONFIG = """config A31_DISP_MGR
	bool "Galaxy A31 display devices for the stock hardware composer"
	depends on DRM_A31_LK && SYNC_FILE && !DMABUF_DEBUG

"""


def configure(kernel, stock):
    target = kernel / TARGET
    shutil.copytree(ROOT / "disp_mgr", target)
    shutil.copyfile(ROOT / "display/a31_display.h", target / "a31_display.h")
    shutil.copyfile(stock / STOCK_HEADER, target / "disp_session.h")
    (target / "Makefile").write_text(
        "obj-$(CONFIG_A31_DISP_MGR) += a31_disp_mgr.o\n"
        "# The kernel checks the type of every indirect call when it runs (CFI).\n"
        "ccflags-y += -Werror=incompatible-function-pointer-types-strict\n")
    misc = kernel / "drivers/misc"
    text = (misc / "Kconfig").read_text()
    if text.count("\nendmenu") != 1:
        raise ValueError("unexpected drivers/misc/Kconfig")
    (misc / "Kconfig").write_text(text.replace("\nendmenu", "\n" + KCONFIG + "endmenu"))
    with (misc / "Makefile").open("a") as makefile:
        makefile.write("\nobj-$(CONFIG_A31_DISP_MGR)\t+= a31_disp_mgr/\n")
    subprocess.run([str(kernel / "scripts/config"), "--file", str(kernel / ".config"), "-e", "A31_DISP_MGR"], check=True)
    make = ["make", "-C", str(kernel), "ARCH=arm64", "LLVM=1"]
    subprocess.run([*make, "olddefconfig"], check=True)
    if "CONFIG_A31_DISP_MGR=y" not in (kernel / ".config").read_text().split("\n"):
        raise ValueError("CONFIG_A31_DISP_MGR was not accepted")
    subprocess.run([*make, "-k", TARGET + "/"], check=True)


def verify(kernel):
    symbols = (kernel / "System.map").read_text()
    for name in ("a31_display_present", "a31_mgr_ioctl", "a31_fb_ioctl"):
        if len(re.findall(rf" [tT] {name}$", symbols, re.M)) != 1:
            raise ValueError("not linked once: " + name)
    if b"a31_disp_mgr.enable\0" not in (kernel / "arch/arm64/boot/Image").read_bytes():
        raise ValueError("the enable option is not in the Image")
    print("The display devices are in the Image")


if __name__ == "__main__":
    if sys.argv[1:2] == ["configure"] and len(sys.argv) == 4:
        configure(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif sys.argv[1:2] == ["verify"] and len(sys.argv) == 3:
        verify(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
