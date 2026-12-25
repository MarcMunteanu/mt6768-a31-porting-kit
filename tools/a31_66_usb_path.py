#!/usr/bin/env python3
"""Add a small driver that connects the A31 USB data lines to the processor.

The S2MU106 MUIC switches D+/D- between USB, UART and open. Nothing in the 6.6
image sets it, so the PC sees no device. Register values follow Samsung's
s2mu106-muic.c (_s2mu106_muic_sel_path and _s2mu106_muic_set_path_mode).
This is bring-up code: no cable detection and no charging control.
"""
import argparse
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import check
else:
    from a31_66_rtc_dedup import check

NAME = "a31_usb_path"
RULE = "obj-y += " + NAME + ".o\n"
SOURCE = r'''// SPDX-License-Identifier: GPL-2.0
/* A31 bring-up: route D+/D- to the USB controller through the S2MU106 MUIC. */
#define pr_fmt(fmt) "A31 usb path: " fmt

#include <linux/i2c.h>
#include <linux/init.h>
#include <linux/of.h>

#define MUIC_ADDR	0x3e
#define DEVICE_TYP1	0x47
#define MUIC_CTRL1	0x6d
#define MANUAL_SW_CTRL	0x70
#define AUTO_SW		0x04	/* clear for manual switching */
#define PATH_MASK	0xfc	/* D- in bits 7:5, D+ in bits 4:2 */
#define PATH_USB	0x24

static int __init muic_read(struct i2c_adapter *bus, u8 reg)
{
	union i2c_smbus_data data;
	int ret = i2c_smbus_xfer(bus, MUIC_ADDR, 0, I2C_SMBUS_READ, reg,
				 I2C_SMBUS_BYTE_DATA, &data);

	return ret ? ret : data.byte;
}

static int __init muic_update(struct i2c_adapter *bus, u8 reg, u8 mask, u8 bits)
{
	union i2c_smbus_data data;
	int old = muic_read(bus, reg);
	int ret;

	if (old < 0)
		return old;
	data.byte = (old & ~mask) | bits;
	ret = i2c_smbus_xfer(bus, MUIC_ADDR, 0, I2C_SMBUS_WRITE, reg,
			     I2C_SMBUS_BYTE_DATA, &data);
	pr_info("reg %#x: %#x -> %#x, ret %d, now %#x\n",
		reg, old, data.byte, ret, muic_read(bus, reg));
	return ret;
}

static int __init a31_usb_path_init(void)
{
	struct device_node *usb, *node;
	struct i2c_adapter *bus;
	int type;

	if (!of_machine_is_compatible("samsung,a31"))
		return 0;
	usb = of_find_compatible_node(NULL, NULL, "mediatek,mt6768-musb");
	node = of_parse_phandle(usb, "samsung,muic-i2c", 0);
	of_node_put(usb);
	if (!node)
		return 0;
	bus = of_get_i2c_adapter_by_node(node);
	of_node_put(node);
	if (!bus) {
		pr_err("I2C bus not ready\n");
		return 0;
	}
	type = muic_read(bus, DEVICE_TYP1);
	pr_info("attached device type %#x\n", type);
	if (type >= 0 && !muic_update(bus, MANUAL_SW_CTRL, PATH_MASK, PATH_USB))
		muic_update(bus, MUIC_CTRL1, AUTO_SW, 0);
	i2c_put_adapter(bus);
	return 0;
}
late_initcall_sync(a31_usb_path_init);
'''


def patch(kernel):
    makefile, target = kernel / "drivers/i2c/Makefile", kernel / "drivers/i2c" / (NAME + ".c")
    text = makefile.read_text()
    check(NAME not in text and not target.exists(), "USB path driver already added")
    check("i2c-core.o" in text and text.endswith("\n"), "unexpected drivers/i2c/Makefile")
    target.write_text(SOURCE)
    makefile.write_text(text + RULE)


def verify(kernel):
    image = (kernel / "arch/arm64/boot/Image").read_bytes()
    check(b"A31 usb path: " in image and b"samsung,muic-i2c" in image, "USB path driver absent from Image")
    symbols = {line.split()[-1] for line in (kernel / "System.map").read_text().splitlines()}
    check("a31_usb_path_init" in symbols, "USB path driver not linked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "verify"))
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    (patch if args.action == "configure" else verify)(args.kernel)
