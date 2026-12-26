// SPDX-License-Identifier: GPL-2.0
/*
 * Imagis IST40XX touchscreen of the Galaxy A31.
 *
 * The protocol comes from the Samsung driver in drivers/input/touchscreen/imagis/ist4050.
 * This driver only reads touches. It uses the firmware and the calibration that are
 * already in the chip and never writes its flash.
 */
#define pr_fmt(fmt) "A31 touch: " fmt

#include <linux/bitfield.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/input.h>
#include <linux/input/mt.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/property.h>
#include <linux/regulator/consumer.h>
#include <asm/unaligned.h>

/* Address prefixes */
#define IST_DIRECT		BIT(31)
#define IST_BURST		BIT(27)
#define IST_HIB			(0x800bU << 16)

#define IST_I2C_CTRL		(IST_DIRECT | 0x30000000)
#define IST_I2C_32BIT		0x003912d8
#define IST_CHIP_ID		(IST_DIRECT | 0x40001000)
#define IST_INFO		(IST_DIRECT | IST_BURST)
#define IST_HIB_BASE		(IST_HIB | 0x30000100)
#define IST_INTR_MSG		(IST_HIB_BASE | 0x04)
#define IST_COORD		(IST_HIB_BASE | IST_BURST | 0x08)
#define IST_EXT_COORD		(IST_DIRECT | IST_BURST | 0x4270)

/* Commands */
#define IST_FW_START		0x01
#define IST_FW_HOLD		0x02
#define IST_SET_MODE		0x22
#define IST_MODE_POWER		BIT(8)

/* Words of the information block */
#define IST_INFO_WORDS		32
#define IST_INFO_CHIP_ID	0x00
#define IST_INFO_VER_MAIN	0x01
#define IST_INFO_VER_FW		0x02
#define IST_INFO_LCD		0x10
#define IST_INFO_SWAP		0x17
#define IST_INFO_CHECKSUM	0x1f
#define IST_SWAP_XY		BIT(0)

/* Interrupt messages */
#define IST_MSG_READY		0x8ead8ead
#define IST_MSG_EXCEPT_MASK	0xffffff00
#define IST_MSG_EXCEPT		0xe11ce900
#define IST_MSG_SIG		GENMASK(31, 24)
#define IST_MSG_TOUCH		0x77
#define IST_MSG_VALID		BIT(11)
#define IST_MSG_COUNT		GENMASK(15, 12)

/* A touch has four words. Only the first two are used here. */
#define IST_TOUCH_WORDS		4
#define IST_FIRST_TOUCHES	5
#define IST_MAX_TOUCHES		15
#define IST_EVENT		GENMASK(1, 0)
#define IST_EVENT_COORD		0
#define IST_ID			GENMASK(5, 2)
#define IST_STATUS		GENMASK(7, 6)
#define IST_PRESS		1
#define IST_MOVE		2
#define IST_X_HIGH		GENMASK(15, 8)
#define IST_Y_HIGH		GENMASK(23, 16)
#define IST_Y_LOW		GENMASK(27, 24)
#define IST_X_LOW		GENMASK(31, 28)
#define IST_MAJOR		GENMASK(7, 0)
#define IST_MINOR		GENMASK(15, 8)
#define IST_PRESSURE		GENMASK(21, 16)

#define IST_POWER_ON_MS		60
#define IST_POWER_OFF_MS	30
#define IST_HOLD_MS		30
#define IST_MAX_ERRORS		20
#define IST_START_TRIES		3
#define IST_LOGGED_TOUCHES	5

struct a31_touch {
	struct i2c_client *client;
	struct input_dev *input;
	struct regulator *avdd;
	unsigned int width;
	unsigned int height;
	unsigned int errors;
	bool powered;
	unsigned int touches;
	u8 buf[IST_INFO_WORDS * 4] ____cacheline_aligned;
};

static int a31_read(struct a31_touch *ts, u32 reg, u32 *data, unsigned int words)
{
	__be32 address = cpu_to_be32(reg);
	struct i2c_msg msg[] = {
		{ .addr = ts->client->addr, .len = sizeof(address), .buf = (u8 *)&address },
		{ .addr = ts->client->addr, .flags = I2C_M_RD, .len = words * 4, .buf = ts->buf },
	};
	unsigned int i;
	int ret;

	ret = i2c_transfer(ts->client->adapter, msg, ARRAY_SIZE(msg));
	if (ret != ARRAY_SIZE(msg))
		return ret < 0 ? ret : -EIO;
	for (i = 0; i < words; i++)
		data[i] = get_unaligned_be32(ts->buf + i * 4);
	return 0;
}

static int a31_write(struct a31_touch *ts, u32 reg, u32 value)
{
	u8 data[8];
	int ret;

	put_unaligned_be32(reg, data);
	put_unaligned_be32(value, data + 4);
	ret = i2c_master_send(ts->client, data, sizeof(data));
	if (ret != sizeof(data))
		return ret < 0 ? ret : -EIO;
	return 0;
}

static int a31_power_on(struct a31_touch *ts)
{
	int ret = regulator_enable(ts->avdd);

	if (ret)
		return ret;
	ts->powered = true;
	msleep(IST_POWER_ON_MS);
	/* 32-bit bus mode. The stock driver does not treat a failure here as fatal. */
	ret = a31_write(ts, IST_I2C_CTRL, IST_I2C_32BIT);
	if (ret)
		pr_warn("bus mode not set: %d\n", ret);
	return 0;
}

static void a31_power_off(void *data)
{
	struct a31_touch *ts = data;

	if (ts->powered)
		regulator_disable(ts->avdd);
	ts->powered = false;
}

static int a31_power_cycle(struct a31_touch *ts)
{
	a31_power_off(ts);
	msleep(IST_POWER_OFF_MS);
	return a31_power_on(ts);
}

static int a31_start(struct a31_touch *ts)
{
	int ret = a31_write(ts, IST_SET_MODE, IST_MODE_POWER);

	return ret ?: a31_write(ts, IST_FW_START, 1);
}

static int a31_read_info(struct a31_touch *ts)
{
	u32 info[IST_INFO_WORDS], chip, size, sum = 0;
	unsigned int i;
	int ret, release;

	ret = a31_write(ts, IST_FW_HOLD, 1);
	if (ret)
		return ret;
	msleep(IST_HOLD_MS);
	ret = a31_read(ts, IST_INFO, info, IST_INFO_WORDS) ?: a31_read(ts, IST_CHIP_ID, &chip, 1);
	release = a31_write(ts, IST_FW_HOLD, 0);
	msleep(IST_HOLD_MS);
	if (ret || release)
		return ret ?: release;

	for (i = 0; i < IST_INFO_CHECKSUM; i++)
		sum += info[i];
	if (sum != info[IST_INFO_CHECKSUM]) {
		pr_err("information checksum %08x, expected %08x\n", sum, info[IST_INFO_CHECKSUM]);
		return -EBADMSG;
	}
	size = info[IST_INFO_LCD];
	if (info[IST_INFO_SWAP] & IST_SWAP_XY)
		size = swahw32(size);
	ts->width = size >> 16;
	ts->height = size & 0xffff;
	pr_info("chip %x (%x) firmware %x main %x size %ux%u\n", chip, info[IST_INFO_CHIP_ID],
		info[IST_INFO_VER_FW], info[IST_INFO_VER_MAIN], ts->width, ts->height);
	if (!chip || chip == 0xffff || chip != info[IST_INFO_CHIP_ID] || !ts->width || !ts->height)
		return -ENODEV;
	return 0;
}

static void a31_release_all(struct a31_touch *ts)
{
	input_mt_sync_frame(ts->input);
	input_sync(ts->input);
}

/* Runs in the interrupt thread, so the oneshot interrupt is masked here. */
static void a31_restart(struct a31_touch *ts)
{
	int ret;

	ts->errors = 0;
	a31_release_all(ts);
	ret = a31_power_cycle(ts) ?: a31_start(ts);
	pr_info("restarted: %d\n", ret);
}

static bool a31_report_touch(struct a31_touch *ts, const u32 *data)
{
	unsigned int id = FIELD_GET(IST_ID, data[0]);
	unsigned int status = FIELD_GET(IST_STATUS, data[0]);
	unsigned int x = FIELD_GET(IST_X_HIGH, data[0]) << 4 | FIELD_GET(IST_X_LOW, data[0]);
	unsigned int y = FIELD_GET(IST_Y_HIGH, data[0]) << 4 | FIELD_GET(IST_Y_LOW, data[0]);
	bool down = status == IST_PRESS || status == IST_MOVE;

	if (FIELD_GET(IST_EVENT, data[0]) != IST_EVENT_COORD || !id)
		return false;
	if (status == IST_PRESS && ts->touches < IST_LOGGED_TOUCHES) {
		ts->touches++;
		pr_info("touch %u works\n", ts->touches);
	}
	input_mt_slot(ts->input, id - 1);
	input_mt_report_slot_state(ts->input, MT_TOOL_FINGER, down);
	if (!down)
		return true;
	input_report_abs(ts->input, ABS_MT_POSITION_X, min(x, ts->width - 1));
	input_report_abs(ts->input, ABS_MT_POSITION_Y, min(y, ts->height - 1));
	input_report_abs(ts->input, ABS_MT_TOUCH_MAJOR, FIELD_GET(IST_MAJOR, data[1]));
	input_report_abs(ts->input, ABS_MT_TOUCH_MINOR, FIELD_GET(IST_MINOR, data[1]));
	input_report_abs(ts->input, ABS_MT_PRESSURE, FIELD_GET(IST_PRESSURE, data[1]));
	return true;
}

static int a31_read_touches(struct a31_touch *ts, u32 *data, unsigned int count)
{
	unsigned int first = min_t(unsigned int, count, IST_FIRST_TOUCHES);
	int ret = a31_read(ts, IST_COORD, data, first * IST_TOUCH_WORDS);

	/* The bounce buffer holds eight touches, so read the rest in two parts. */
	while (!ret && first < count) {
		unsigned int part = min_t(unsigned int, count - first, IST_FIRST_TOUCHES);

		ret = a31_read(ts, IST_EXT_COORD + (first - IST_FIRST_TOUCHES) * IST_TOUCH_WORDS * 4,
			       data + first * IST_TOUCH_WORDS, part * IST_TOUCH_WORDS);
		first += part;
	}
	return ret;
}

static irqreturn_t a31_touch_irq(int irq, void *dev)
{
	struct a31_touch *ts = dev;
	u32 data[IST_MAX_TOUCHES * IST_TOUCH_WORDS];
	unsigned int count, i;
	bool reported = false;
	u32 msg;
	int ret;

	ret = a31_read(ts, IST_INTR_MSG, &msg, 1);
	if (ret)
		goto error;
	if (msg == IST_MSG_READY)
		return IRQ_HANDLED;
	if ((msg & IST_MSG_EXCEPT_MASK) == IST_MSG_EXCEPT) {
		pr_err("chip exception %08x\n", msg);
		a31_restart(ts);
		return IRQ_HANDLED;
	}
	if (!msg || msg == U32_MAX)
		goto error;
	/* Calibration, gesture and test messages are not used. */
	if (FIELD_GET(IST_MSG_SIG, msg) != IST_MSG_TOUCH || !(msg & IST_MSG_VALID)) {
		pr_info_ratelimited("message %08x ignored\n", msg);
		return IRQ_HANDLED;
	}
	ts->errors = 0;
	count = FIELD_GET(IST_MSG_COUNT, msg);
	if (!count)
		return IRQ_HANDLED;
	ret = a31_read_touches(ts, data, count);
	if (ret)
		goto error;
	for (i = 0; i < count; i++)
		reported |= a31_report_touch(ts, data + i * IST_TOUCH_WORDS);
	if (reported) {
		input_mt_sync_frame(ts->input);
		input_sync(ts->input);
	}
	return IRQ_HANDLED;

error:
	pr_err_ratelimited("read error %d, message %08x\n", ret, ret ? 0 : msg);
	if (++ts->errors >= IST_MAX_ERRORS)
		a31_restart(ts);
	return IRQ_HANDLED;
}

static int a31_register_input(struct a31_touch *ts)
{
	struct input_dev *input = devm_input_allocate_device(&ts->client->dev);
	int ret;

	if (!input)
		return -ENOMEM;
	ts->input = input;
	input->name = "sec_touchscreen";
	input->id.bustype = BUS_I2C;
	input_set_abs_params(input, ABS_MT_POSITION_X, 0, ts->width - 1, 0, 0);
	input_set_abs_params(input, ABS_MT_POSITION_Y, 0, ts->height - 1, 0, 0);
	input_set_abs_params(input, ABS_MT_TOUCH_MAJOR, 0, 255, 0, 0);
	input_set_abs_params(input, ABS_MT_TOUCH_MINOR, 0, 255, 0, 0);
	input_set_abs_params(input, ABS_MT_PRESSURE, 0, 63, 0, 0);
	ret = input_mt_init_slots(input, IST_MAX_TOUCHES, INPUT_MT_DIRECT | INPUT_MT_DROP_UNUSED);
	return ret ?: input_register_device(input);
}

static int a31_touch_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct gpio_desc *gpio;
	struct a31_touch *ts;
	const char *supply;
	int ret, irq, tries = IST_START_TRIES;
	u32 msg;

	ts = devm_kzalloc(dev, sizeof(*ts), GFP_KERNEL);
	if (!ts)
		return -ENOMEM;
	ts->client = client;
	/* The stock node names the regulator in a string instead of using a phandle. */
	ret = device_property_read_string(dev, "imagis,regulator_avdd", &supply);
	if (ret)
		return dev_err_probe(dev, ret, "no supply name\n");
	ts->avdd = devm_regulator_get_optional(dev, supply);
	if (IS_ERR(ts->avdd)) {
		ret = PTR_ERR(ts->avdd);
		/* A lookup by name cannot tell a late supply from a missing one. */
		return dev_err_probe(dev, ret == -ENODEV ? -EPROBE_DEFER : ret, "no %s\n", supply);
	}
	gpio = devm_gpiod_get(dev, "imagis,irq", GPIOD_IN);
	if (IS_ERR(gpio))
		return dev_err_probe(dev, PTR_ERR(gpio), "no interrupt pin\n");
	irq = gpiod_to_irq(gpio);
	if (irq < 0)
		return dev_err_probe(dev, irq, "no interrupt\n");

	ret = a31_power_on(ts);
	if (ret)
		return dev_err_probe(dev, ret, "no power\n");
	ret = devm_add_action_or_reset(dev, a31_power_off, ts);
	if (ret)
		return ret;
	while ((ret = a31_read_info(ts)) && --tries) {
		pr_warn("no information: %d, power cycle\n", ret);
		ret = a31_power_cycle(ts);
		if (ret)
			break;
	}
	if (ret)
		return dev_err_probe(dev, ret, "chip does not answer\n");
	ret = a31_register_input(ts);
	if (ret)
		return ret;
	/* The interrupt is an edge. Take the power-on message so that the line is released. */
	ret = a31_read(ts, IST_INTR_MSG, &msg, 1);
	pr_info("first message %08x, read %d\n", ret ? 0 : msg, ret);
	ret = devm_request_threaded_irq(dev, irq, NULL, a31_touch_irq,
					IRQF_TRIGGER_FALLING | IRQF_ONESHOT, "a31-touch", ts);
	if (ret)
		return dev_err_probe(dev, ret, "cannot use interrupt %d\n", irq);
	ret = a31_start(ts);
	if (ret)
		return dev_err_probe(dev, ret, "cannot start\n");
	pr_info("ready, interrupt %d\n", irq);
	return 0;
}

static const struct of_device_id a31_touch_match[] = {
	{ .compatible = "imagis,ist40xx-ts" },
	{ }
};

static struct i2c_driver a31_touch_driver = {
	.driver = {
		.name = "a31-ist40xx",
		.of_match_table = a31_touch_match,
		.suppress_bind_attrs = true,
	},
	.probe = a31_touch_probe,
};
builtin_i2c_driver(a31_touch_driver);
