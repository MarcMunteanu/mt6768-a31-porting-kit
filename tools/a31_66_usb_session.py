#!/usr/bin/env python3
"""Connect the A31 USB port in device mode, and log the USB state.

The upstream T-PHY driver sets VBUSVALID and AVALID but only forces IDDIG, so
the controller follows the PHY's own VBUS inputs. Samsung's set_usb_phy_mode()
forces every session signal instead (register 0x6c = 0x3f2f in device mode).

The S2MU106 MUIC switches D+/D- between USB, UART and open, and keeps its
registers across a reboot. Samsung's driver opens the switch on shutdown, so
the kernel must select the USB path itself, as _s2mu106_muic_sel_path() does.

Both are always on: this is bring-up code without cable detection.
"""
import argparse
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import check
else:
    from a31_66_rtc_dedup import check

PHY = "drivers/phy/mediatek/phy-mtk-tphy.c"
NAME = "a31_usb_state"
RULE = "obj-y += " + NAME + ".o\n"
DEVICE_CASE = """	case PHY_MODE_USB_DEVICE:
		tmp |= P2C_FORCE_IDDIG | P2C_RG_IDDIG;
		break;
"""
SESSION_MASK, SESSION_DEVICE = 0x3f3f, 0x3f2f
DEVICE_SESSION = f"""	case PHY_MODE_USB_DEVICE:
		/* A31: the PHY does not see VBUS, so force all session signals. */
		tmp = (tmp & ~{SESSION_MASK:#x}) | {SESSION_DEVICE:#x};
		dev_info(tphy->dev, "A31 forced device session %#x\\n", tmp);
		break;
"""
SOURCE = r'''// SPDX-License-Identifier: GPL-2.0
/* A31 bring-up: route D+/D- to USB, then log the USB state after adb binds. */
#define pr_fmt(fmt) "A31 usb state: " fmt

#include <linux/i2c.h>
#include <linux/init.h>
#include <linux/io.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/workqueue.h>

#define MUIC_ADDR	0x3e
#define DEVICE_TYP1	0x47
#define MUIC_CTRL1	0x6d
#define MANUAL_SW_CTRL	0x70
#define AUTO_SW		0x04	/* clear for manual switching */
#define PATH_MASK	0xfc	/* D- in bits 7:5, D+ in bits 4:2 */
#define PATH_USB	0x24

static int muic_read(struct i2c_adapter *bus, u8 reg)
{
	union i2c_smbus_data data;
	int ret = i2c_smbus_xfer(bus, MUIC_ADDR, 0, I2C_SMBUS_READ, reg,
				 I2C_SMBUS_BYTE_DATA, &data);

	return ret ? ret : data.byte;
}

static int muic_update(struct i2c_adapter *bus, u8 reg, u8 mask, u8 bits)
{
	union i2c_smbus_data data;
	int old = muic_read(bus, reg);
	int ret;

	if (old < 0)
		return old;
	data.byte = (old & ~mask) | bits;
	ret = i2c_smbus_xfer(bus, MUIC_ADDR, 0, I2C_SMBUS_WRITE, reg,
			     I2C_SMBUS_BYTE_DATA, &data);
	pr_info("muic reg %#x: %#x -> %#x, ret %d, now %#x\n",
		reg, old, data.byte, ret, muic_read(bus, reg));
	return ret;
}

static struct i2c_adapter *muic_bus(void)
{
	struct device_node *usb, *node;
	struct i2c_adapter *bus;

	usb = of_find_compatible_node(NULL, NULL, "mediatek,mt6768-musb");
	node = of_parse_phandle(usb, "samsung,muic-i2c", 0);
	of_node_put(usb);
	bus = node ? of_get_i2c_adapter_by_node(node) : NULL;
	of_node_put(node);
	return bus;
}

static void a31_usb_state_log(struct work_struct *work)
{
	struct device_node *usb;
	struct i2c_adapter *bus;
	void __iomem *mac, *phy;

	usb = of_find_compatible_node(NULL, NULL, "mediatek,mt6768-musb");
	if (!usb)
		return;
	mac = of_iomap(usb, 0);
	phy = of_iomap(usb, 1);
	if (mac && phy)
		pr_info("faddr %#x power %#x devctl %#x phy 18=%#x 20=%#x 68=%#x 6c=%#x\n",
			readb(mac), readb(mac + 0x01), readb(mac + 0x60),
			readl(phy + 0x818), readl(phy + 0x820),
			readl(phy + 0x868), readl(phy + 0x86c));
	if (mac)
		iounmap(mac);
	if (phy)
		iounmap(phy);
	of_node_put(usb);

	bus = muic_bus();
	if (!bus)
		return;
	pr_info("muic type %#x switch %#x control %#x\n", muic_read(bus, DEVICE_TYP1),
		muic_read(bus, MANUAL_SW_CTRL), muic_read(bus, MUIC_CTRL1));
	i2c_put_adapter(bus);
}
static DECLARE_DELAYED_WORK(a31_usb_state_work, a31_usb_state_log);

static int __init a31_usb_state_init(void)
{
	struct i2c_adapter *bus;

	if (!of_machine_is_compatible("samsung,a31"))
		return 0;
	bus = muic_bus();
	if (bus) {
		if (!muic_update(bus, MANUAL_SW_CTRL, PATH_MASK, PATH_USB))
			muic_update(bus, MUIC_CTRL1, AUTO_SW, 0);
		i2c_put_adapter(bus);
	} else {
		pr_err("MUIC I2C bus not ready\n");
	}
	schedule_delayed_work(&a31_usb_state_work, 13 * HZ);
	return 0;
}
late_initcall(a31_usb_state_init);
'''


def patch(kernel):
    makefile, target = kernel / "drivers/i2c/Makefile", kernel / "drivers/i2c" / (NAME + ".c")
    phy = kernel / PHY
    text, driver = makefile.read_text(), phy.read_text()
    check(NAME not in text and not target.exists(), "USB state log already added")
    check("i2c-core.o" in text and text.endswith("\n"), "unexpected drivers/i2c/Makefile")
    check(driver.count(DEVICE_CASE) == 1, "unexpected device mode in the T-PHY driver")
    phy.write_text(driver.replace(DEVICE_CASE, DEVICE_SESSION))
    target.write_text(SOURCE)
    makefile.write_text(text + RULE)


def verify(kernel):
    image = (kernel / "arch/arm64/boot/Image").read_bytes()
    check(b"A31 forced device session" in image, "forced device session absent from Image")
    symbols = {line.split()[-1] for line in (kernel / "System.map").read_text().splitlines()}
    check("a31_usb_state_init" in symbols, "USB state log not linked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "verify"))
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    (patch if args.action == "configure" else verify)(args.kernel)
