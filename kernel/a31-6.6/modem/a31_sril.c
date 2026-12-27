// SPDX-License-Identifier: GPL-2.0
/*
 * Copyright (C) 2019 Samsung Electronics.
 *
 * The device nodes of Samsung's telephony service (rild, S-RIL) for the MediaTek modem driver, from
 * eccci/modem_io_device.c of the 4.14 kernel of this phone. rild does not use MediaTek's AT channels: it opens
 * /dev/umts_* and asks there whether the modem is ready. Without them it ends with "Modem boot failure" (image 61).
 *
 * Built into ccci_md_all. The device tree of the 6.6 kernel has no /mif_pdata, so its five nodes are written here.
 * 4.14 writes every message to the kernel log; they hold SIM and subscriber data, so this does not.
 */
#include <linux/fs.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/poll.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/skbuff.h>

#include "ccci_config.h"
#include "ccci_common_config.h"
#include "ccci_fsm.h"
#include "port_t.h"

/* modem_prj.h of the 4.14 kernel */
#define IOCTL_MODEM_RESET		_IO('o', 0x21)
#define IOCTL_MODEM_STATUS		_IO('o', 0x27)
#define IOCTL_MODEM_FORCE_CRASH_EXIT	_IO('o', 0x34)

enum { STATE_OFFLINE = 0, STATE_CRASH_EXIT = 2, STATE_BOOTING = 3, STATE_ONLINE = 4 };

#define A31_SIM_SLOTS	2

int a31_sril_init(void);
unsigned int port_char_dev_poll(struct file *fp, struct poll_table_struct *poll);

struct a31_iod {
	struct miscdevice misc;
	int minor;	/* of the port in md_ccci_ports_6293 */
};

static int a31_sril_open(struct inode *inode, struct file *file)
{
	struct a31_iod *iod = container_of(file->private_data, struct a31_iod, misc);
	struct port_t *port = port_get_by_minor(iod->minor);

	if (!port)
		return -EBUSY;
	pr_info("A31 S-RIL: %s (%s) opened by %s, modem state %d\n", iod->misc.name, port->name, current->comm,
		ccci_fsm_get_md_state());
	/* As in 4.14 more than one user may open it. */
	atomic_inc(&port->usage_cnt);
	file->private_data = port;
	nonseekable_open(inode, file);
	port_user_register(port);
	return 0;
}

static __poll_t a31_sril_poll(struct file *file, struct poll_table_struct *wait)
{
	struct port_t *port = file->private_data;
	__poll_t mask = (__force __poll_t)port_char_dev_poll(file, wait);

	if (port->rx_ch != CCCI_RIL_IPC0_RX && port->rx_ch != CCCI_RIL_IPC1_RX)
		return mask;
	switch (ccci_fsm_get_md_state()) {
	case GATED:
	case BOOT_WAITING_FOR_HS2:
	case RESET:
	case EXCEPTION:
		if (port->md_state_changed) {
			port->md_state_changed = 0;
			mask |= EPOLLHUP;
		}
		break;
	default:
		break;
	}
	return mask;
}

static long a31_sril_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	switch (cmd) {
	case IOCTL_MODEM_STATUS:
		switch (ccci_fsm_get_md_state()) {
		case GATED:
		case RESET:
			return STATE_OFFLINE;
		case BOOT_WAITING_FOR_HS2:
			return STATE_BOOTING;
		case READY:
			return STATE_ONLINE;
		case EXCEPTION:
			return STATE_CRASH_EXIT;
		default:
			return port_dev_ioctl(file, CCCI_IOC_GET_MD_STATE, arg);
		}
	case IOCTL_MODEM_FORCE_CRASH_EXIT:
		return port_dev_ioctl(file, CCCI_IOC_FORCE_MD_ASSERT, arg);
	case IOCTL_MODEM_RESET:
		return port_dev_ioctl(file, CCCI_IOC_MD_RESET, arg);
	case CCCI_IOC_ENTER_DEEP_FLIGHT_ENHANCED:
	case CCCI_IOC_LEAVE_DEEP_FLIGHT_ENHANCED:
		return port_dev_ioctl(file, cmd, arg);
	default:
		return 0;
	}
}

static const struct file_operations a31_sril_fops = {
	.owner = THIS_MODULE,
	.open = a31_sril_open,
	.release = port_dev_close,
	.poll = a31_sril_poll,
	.unlocked_ioctl = a31_sril_ioctl,
	.compat_ioctl = a31_sril_ioctl,
	.write = port_dev_write,
	.read = port_dev_read,
};

#define A31_IOD(_name, _minor) \
	{ .misc = { .minor = MISC_DYNAMIC_MINOR, .name = _name, .fops = &a31_sril_fops }, .minor = _minor }

/* /mif_pdata/iodevs of the 4.14 device tree: name and minor. */
static struct a31_iod a31_iods[] = {
	A31_IOD("umts_boot0", 30),
	A31_IOD("umts_ipc0", 28),
	A31_IOD("umts_ipc1", 29),
	A31_IOD("umts_router", 3),
	A31_IOD("umts_csd", 30),
};

/* 4.14 finds no mif,gpio_ds_det in the device tree of this phone and then always says two. */
static int a31_simslot_show(struct seq_file *m, void *v)
{
	seq_printf(m, "%u\n", A31_SIM_SLOTS);
	return 0;
}

/* Called at the end of ccci_port_init(), when the ports exist. */
int a31_sril_init(void)
{
	int i, ret;

	for (i = 0; i < ARRAY_SIZE(a31_iods); i++) {
		ret = misc_register(&a31_iods[i].misc);
		if (ret) {
			pr_err("A31 S-RIL: %s failed: %d\n", a31_iods[i].misc.name, ret);
			while (i--)
				misc_deregister(&a31_iods[i].misc);
			return ret;
		}
	}
	if (!proc_create_single("simslot_count", 0444, NULL, a31_simslot_show))
		pr_err("A31 S-RIL: no /proc/simslot_count\n");
	return 0;
}
