// SPDX-License-Identifier: GPL-2.0
/*
 * Battery and charging of the Galaxy A31 (Samsung S2MU106 fuel gauge and charger).
 *
 * The bootloader starts charging at 500 mA and 4350 mV with an 80 second watchdog. This
 * driver keeps those limits. It only restarts the watchdog while a31_charge_policy.h allows
 * charging, and turns charging off otherwise. If the kernel stops, the charger stops too.
 * It never writes to the fuel gauge. Register meanings come from the Samsung drivers
 * s2mu106_fuelgauge.c and s2mu106_charger.c.
 */
#define pr_fmt(fmt) "A31 battery: " fmt

#include <linux/i2c.h>
#include <linux/iio/consumer.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/power_supply.h>
#include <linux/property.h>
#include <linux/string.h>
#include <linux/workqueue.h>

#include "a31_charge_policy.h"

/* Fuel gauge */
#define FG_VOLTAGE		0x04
#define FG_CURRENT		0x06
#define FG_LEVEL		0x08
#define FG_START		0x1e
#define FG_RESET_STATE		0x1f
#define FG_STARTED		0x03

/* Charger. The interrupt registers 0x01 to 0x03 are left alone because a read clears them. */
#define CHG_ADDR		0x3d
#define CHG_STATUS0		0x0e
#define CHG_STATUS1		0x0f
#define CHG_STATUS_COUNT	6
#define CHG_CTRL0		0x18
#define CHG_CTRL_COUNT		25
#define CHG_INPUT(status0)	((status0) & 0x07)
#define CHG_INPUT_VALID		0x03
#define CHG_INPUT_IDLE		0x05	/* power is present, but nothing charges */
#define CHG_FAULT(status1)	((status1) >> 4)
#define CHG_FAULT_WATCHDOG	2	/* 1 is watchdog suspend, 2 is watchdog reset */
#define CHG_TOP_OFF		BIT(1)
#define CHG_DONE		BIT(0)
#define CHG_STATUS3		0x11
#define CHG_BATTERY_PRESENT	BIT(0)
#define CHG_MODE		0x18
#define CHG_MODE_MASK		0x0f
#define CHG_MODE_POWER		0x01	/* the cable powers the phone, the battery rests */
#define CHG_MODE_CHARGE		0x03
#define CHG_FLOAT		0x1d
#define CHG_CURRENT		0x1f
#define CHG_WATCHDOG		0x24
#define CHG_WATCHDOG_CLEAR	BIT(0)
#define CHG_WATCHDOG_ON		BIT(4)
#define CHG_SYNC		0x3a
#define CHG_SYNC_MASK		0x03
#define CHG_SYNC_AUTO		0x01

/* The converter driver returns millivolts, but the stock table has raw 12-bit values. */
#define ADC_FULL_MV		1500
#define ADC_STEPS		4096
#define TEMP_POINTS_MAX		32

/* The watchdog expires after 80 seconds. */
#define POLL_PERIOD		(20 * HZ)
#define POLLS_PER_LOG		3

/* A test phone that hangs must run empty soon. Values that make no sense mean no limit. */
static unsigned int max_level = 100;
module_param(max_level, uint, 0644);

struct a31_battery {
	struct i2c_client *client;
	struct power_supply *psy;
	struct power_supply *usb;
	struct delayed_work poll_work;
	unsigned int polls;
	const char *blocked;
	bool fault;
	struct mutex adc_lock;		/* protects the first lookup of adc */
	struct iio_channel *adc;
	struct device_node *stock;
	unsigned int points;
	u32 table_adc[TEMP_POINTS_MAX];
	s32 table_temp[TEMP_POINTS_MAX];
};

static int a31_fg_read(struct a31_battery *bat, u8 reg)
{
	int high, low, again, tries;

	/* The stock driver reads single bytes. Repeat if the value changes in between. */
	for (tries = 0; tries < 3; tries++) {
		high = i2c_smbus_read_byte_data(bat->client, reg + 1);
		low = i2c_smbus_read_byte_data(bat->client, reg);
		again = i2c_smbus_read_byte_data(bat->client, reg + 1);
		if (high < 0 || low < 0 || again < 0)
			return high < 0 ? high : low < 0 ? low : again;
		if (high == again)
			return high << 8 | low;
	}
	return -EAGAIN;
}

static int a31_charger_read(struct a31_battery *bat, u8 reg)
{
	union i2c_smbus_data data;
	int ret = i2c_smbus_xfer(bat->client->adapter, CHG_ADDR, 0, I2C_SMBUS_READ, reg,
				 I2C_SMBUS_BYTE_DATA, &data);

	return ret < 0 ? ret : data.byte;
}

static int a31_charger_update(struct a31_battery *bat, u8 reg, u8 mask, u8 bits)
{
	union i2c_smbus_data data;
	int ret = a31_charger_read(bat, reg);

	if (ret < 0)
		return ret;
	data.byte = (ret & ~mask) | bits;
	return i2c_smbus_xfer(bat->client->adapter, CHG_ADDR, 0, I2C_SMBUS_WRITE, reg,
			      I2C_SMBUS_BYTE_DATA, &data);
}

static int a31_get_level(struct a31_battery *bat, int *percent)
{
	int raw = a31_fg_read(bat, FG_LEVEL);

	if (raw < 0)
		return raw;
	/* Signed, 0x4000 is 100 % */
	*percent = clamp((s16)raw * 100 / 0x4000, 0, 100);
	return 0;
}

static int a31_get_voltage(struct a31_battery *bat, int *microvolt)
{
	int raw = a31_fg_read(bat, FG_VOLTAGE);

	if (raw < 0)
		return raw;
	*microvolt = (raw * 1000 >> 13) * 1000;
	return 0;
}

static int a31_get_current(struct a31_battery *bat, int *microamp)
{
	int raw = a31_fg_read(bat, FG_CURRENT);

	if (raw < 0)
		return raw;
	/* Negative in the chip means charging. Linux wants the opposite sign. */
	*microamp = -(s16)raw * 1000 / 4096 * 1000;
	return 0;
}

static int a31_convert_temp(struct a31_battery *bat, u32 raw)
{
	unsigned int i;

	if (raw <= bat->table_adc[0])
		return bat->table_temp[0];
	for (i = 1; i < bat->points; i++) {
		int span = bat->table_adc[i] - bat->table_adc[i - 1];

		if (raw <= bat->table_adc[i])
			return bat->table_temp[i - 1] + (bat->table_temp[i] - bat->table_temp[i - 1]) *
			       (int)(raw - bat->table_adc[i - 1]) / span;
	}
	return bat->table_temp[bat->points - 1];
}

static int a31_get_temp(struct a31_battery *bat, int *decidegree)
{
	struct iio_channel *adc;
	int ret, mv;

	if (!bat->points)
		return -ENODATA;
	/* The converter may appear later than the fuel gauge. */
	mutex_lock(&bat->adc_lock);
	if (!bat->adc) {
		adc = fwnode_iio_channel_get_by_name(of_fwnode_handle(bat->stock), "adc-temp");
		if (!IS_ERR(adc))
			bat->adc = adc;
	}
	adc = bat->adc;
	mutex_unlock(&bat->adc_lock);
	if (!adc)
		return -ENODATA;
	ret = iio_read_channel_processed(adc, &mv);
	if (ret < 0)
		return ret;
	*decidegree = a31_convert_temp(bat, DIV_ROUND_CLOSEST(mv * ADC_STEPS, ADC_FULL_MV));
	return 0;
}

static bool a31_input_present(int status0)
{
	return CHG_INPUT(status0) == CHG_INPUT_VALID || CHG_INPUT(status0) == CHG_INPUT_IDLE;
}

static int a31_get_status(struct a31_battery *bat, int *status)
{
	int input = a31_charger_read(bat, CHG_STATUS0);
	int charge = a31_charger_read(bat, CHG_STATUS1);
	int mode = a31_charger_read(bat, CHG_MODE);

	if (input < 0 || charge < 0 || mode < 0)
		return -EIO;
	if (!a31_input_present(input))
		*status = POWER_SUPPLY_STATUS_DISCHARGING;
	else if (bat->blocked && !strcmp(bat->blocked, "full"))
		*status = POWER_SUPPLY_STATUS_FULL;
	else if (CHG_INPUT(input) == CHG_INPUT_VALID && !CHG_FAULT(charge) &&
		 (mode & CHG_MODE_MASK) == CHG_MODE_CHARGE)
		*status = POWER_SUPPLY_STATUS_CHARGING;
	else
		*status = POWER_SUPPLY_STATUS_NOT_CHARGING;
	return 0;
}

static int a31_battery_get(struct power_supply *psy, enum power_supply_property property,
			   union power_supply_propval *val)
{
	struct a31_battery *bat = power_supply_get_drvdata(psy);
	int ret;

	switch (property) {
	case POWER_SUPPLY_PROP_STATUS:
		return a31_get_status(bat, &val->intval);
	case POWER_SUPPLY_PROP_CAPACITY:
		return a31_get_level(bat, &val->intval);
	case POWER_SUPPLY_PROP_VOLTAGE_NOW:
		return a31_get_voltage(bat, &val->intval);
	case POWER_SUPPLY_PROP_CURRENT_NOW:
		return a31_get_current(bat, &val->intval);
	case POWER_SUPPLY_PROP_TEMP:
		return a31_get_temp(bat, &val->intval);
	case POWER_SUPPLY_PROP_TECHNOLOGY:
		val->intval = POWER_SUPPLY_TECHNOLOGY_LION;
		return 0;
	case POWER_SUPPLY_PROP_PRESENT:
		ret = a31_charger_read(bat, CHG_STATUS3);
		if (ret < 0)
			return ret;
		val->intval = !!(ret & CHG_BATTERY_PRESENT);
		return 0;
	case POWER_SUPPLY_PROP_HEALTH:
		val->intval = bat->fault ? POWER_SUPPLY_HEALTH_UNSPEC_FAILURE : POWER_SUPPLY_HEALTH_GOOD;
		return 0;
	default:
		return -EINVAL;
	}
}

static enum power_supply_property a31_battery_properties[] = {
	POWER_SUPPLY_PROP_STATUS,
	POWER_SUPPLY_PROP_CAPACITY,
	POWER_SUPPLY_PROP_VOLTAGE_NOW,
	POWER_SUPPLY_PROP_CURRENT_NOW,
	POWER_SUPPLY_PROP_TEMP,
	POWER_SUPPLY_PROP_TECHNOLOGY,
	POWER_SUPPLY_PROP_PRESENT,
	POWER_SUPPLY_PROP_HEALTH,
};

static const struct power_supply_desc a31_battery_desc = {
	.name = "battery",
	.type = POWER_SUPPLY_TYPE_BATTERY,
	.properties = a31_battery_properties,
	.num_properties = ARRAY_SIZE(a31_battery_properties),
	.get_property = a31_battery_get,
};

static int a31_usb_get(struct power_supply *psy, enum power_supply_property property,
		       union power_supply_propval *val)
{
	int input = a31_charger_read(power_supply_get_drvdata(psy), CHG_STATUS0);

	if (property != POWER_SUPPLY_PROP_ONLINE)
		return -EINVAL;
	if (input < 0)
		return input;
	val->intval = a31_input_present(input);
	return 0;
}

static enum power_supply_property a31_usb_properties[] = { POWER_SUPPLY_PROP_ONLINE };

/* The kind of charger is not known, and the input limit is the one for USB. */
static const struct power_supply_desc a31_usb_desc = {
	.name = "usb",
	.type = POWER_SUPPLY_TYPE_USB,
	.properties = a31_usb_properties,
	.num_properties = ARRAY_SIZE(a31_usb_properties),
	.get_property = a31_usb_get,
};

static void a31_log_charger(struct a31_battery *bat, const char *name, u8 first, unsigned int count)
{
	u8 data[CHG_CTRL_COUNT];
	unsigned int i;

	for (i = 0; i < count; i++) {
		int ret = a31_charger_read(bat, first + i);

		if (ret < 0) {
			pr_err("charger register %02x: %d\n", first + i, ret);
			return;
		}
		data[i] = ret;
	}
	pr_info("charger %s from %02x: %*ph\n", name, first, (int)count, data);
}

static int a31_set_mode(struct a31_battery *bat, u8 mode)
{
	return a31_charger_update(bat, CHG_SYNC, CHG_SYNC_MASK, CHG_SYNC_AUTO) ?:
	       a31_charger_update(bat, CHG_MODE, CHG_MODE_MASK, mode);
}

/* On any error the watchdog is not restarted, so the charger stops by itself. */
static int a31_control_charge(struct a31_battery *bat)
{
	int input = a31_charger_read(bat, CHG_STATUS0), status = a31_charger_read(bat, CHG_STATUS1);
	int battery = a31_charger_read(bat, CHG_STATUS3), mode = a31_charger_read(bat, CHG_MODE);
	int limit = a31_charger_read(bat, CHG_FLOAT), fast = a31_charger_read(bat, CHG_CURRENT);
	int watchdog = a31_charger_read(bat, CHG_WATCHDOG);
	struct a31_charge_state state = { };
	const char *blocked;
	int ret, microvolt = 0;

	if (input < 0 || status < 0 || battery < 0 || mode < 0 || limit < 0 || fast < 0 || watchdog < 0)
		return -EIO;
	mode &= CHG_MODE_MASK;
	if (mode != CHG_MODE_CHARGE && mode != CHG_MODE_POWER)
		return 0;	/* off or powering a USB device: not ours */

	ret = a31_get_level(bat, &state.level) ?: a31_get_voltage(bat, &microvolt) ?:
	      a31_get_temp(bat, &state.temp);
	if (ret) {
		blocked = "no reading";
	} else {
		if (CHG_FAULT(status) > CHG_FAULT_WATCHDOG)
			bat->fault = true;
		else if (!a31_input_present(input))
			bat->fault = false;
		state.charging = mode == CHG_MODE_CHARGE;
		state.watchdog = !!(watchdog & CHG_WATCHDOG_ON);
		state.present = battery & CHG_BATTERY_PRESENT;
		state.fault = bat->fault;
		state.done = status & CHG_DONE;
		state.battery_mv = microvolt / 1000;
		state.float_mv = 3900 + (limit & 0x7f) * 5;
		state.current_ma = ((fast & 0x3f) + 1) * 50;
		state.max_level = clamp_val(READ_ONCE(max_level), 10, 100) == max_level ? max_level : 100;
		blocked = a31_charge_blocked(&state);
	}
	if (blocked != bat->blocked)
		pr_info("charging %s%s\n", blocked ? "stopped: " : "allowed", blocked ?: "");
	bat->blocked = blocked;

	if (blocked)
		return mode == CHG_MODE_CHARGE ? a31_set_mode(bat, CHG_MODE_POWER) : 0;
	ret = a31_charger_update(bat, CHG_WATCHDOG, CHG_WATCHDOG_CLEAR, CHG_WATCHDOG_CLEAR);
	if (ret)
		return ret;
	/* After a watchdog stop the charger needs a new start, as in the Samsung driver. */
	if (CHG_FAULT(status)) {
		pr_info("restart after watchdog, status %02x\n", status);
		ret = a31_set_mode(bat, CHG_MODE_POWER);
		mode = CHG_MODE_POWER;
	}
	return ret ?: mode == CHG_MODE_CHARGE ? 0 : a31_set_mode(bat, CHG_MODE_CHARGE);
}

static void a31_battery_log(struct a31_battery *bat)
{
	int level = -1, voltage = 0, now = 0, temp = 0, ret;

	ret = a31_get_level(bat, &level) ?: a31_get_voltage(bat, &voltage) ?: a31_get_current(bat, &now);
	pr_info("%d %%, %d mV, %d mA, read %d\n", level, voltage / 1000, now / 1000, ret);
	ret = a31_get_temp(bat, &temp);
	pr_info("temperature %d (0.1 C), read %d\n", temp, ret);
	a31_log_charger(bat, "status", CHG_STATUS0, CHG_STATUS_COUNT);
	a31_log_charger(bat, "control", CHG_CTRL0, CHG_CTRL_COUNT);
}

static void a31_battery_poll(struct work_struct *work)
{
	struct a31_battery *bat = container_of(work, struct a31_battery, poll_work.work);
	int ret = a31_control_charge(bat);

	if (ret)
		pr_err("charge control: %d\n", ret);
	if (!(bat->polls++ % POLLS_PER_LOG))
		a31_battery_log(bat);
	power_supply_changed(bat->usb);
	power_supply_changed(bat->psy);
	schedule_delayed_work(&bat->poll_work, POLL_PERIOD);
}

static void a31_read_table(struct a31_battery *bat)
{
	int count, i;

	bat->stock = of_find_compatible_node(NULL, NULL, "samsung,sec-battery");
	if (!bat->stock)
		return;
	count = of_property_count_u32_elems(bat->stock, "battery,temp_table_adc");
	if (count < 2 || count > TEMP_POINTS_MAX ||
	    of_property_count_u32_elems(bat->stock, "battery,temp_table_data") != count ||
	    of_property_read_u32_array(bat->stock, "battery,temp_table_adc", bat->table_adc, count) ||
	    of_property_read_u32_array(bat->stock, "battery,temp_table_data",
				       (u32 *)bat->table_temp, count))
		return;
	for (i = 1; i < count; i++)
		if (bat->table_adc[i] <= bat->table_adc[i - 1])
			return;
	bat->points = count;
}

static int a31_battery_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct power_supply_config config = { };
	struct platform_device *place;
	struct a31_battery *bat;
	int start, state;

	bat = devm_kzalloc(dev, sizeof(*bat), GFP_KERNEL);
	if (!bat)
		return -ENOMEM;
	bat->client = client;
	mutex_init(&bat->adc_lock);
	INIT_DELAYED_WORK(&bat->poll_work, a31_battery_poll);

	start = i2c_smbus_read_byte_data(client, FG_START);
	state = i2c_smbus_read_byte_data(client, FG_RESET_STATE);
	if (start < 0 || state < 0)
		return dev_err_probe(dev, start < 0 ? start : state, "fuel gauge does not answer\n");
	/* The gauge keeps its battery model while the battery is connected. */
	if (start != FG_STARTED || state)
		pr_warn("gauge was reset (%02x %02x), the level is not reliable\n", start, state);
	a31_read_table(bat);

	config.drv_data = bat;
	config.of_node = dev->of_node;
	/*
	 * Android may only read a battery below the stock node samsung_mobile_device:battery. Without
	 * a level it assumes 0 % and turns the phone off.
	 */
	place = bat->stock ? of_find_device_by_node(bat->stock) : NULL;
	if (!place)
		pr_warn("no stock battery device, Android will not find the battery\n");
	/* Not managed: managed resources would belong to the other device. */
	bat->usb = power_supply_register(place ? &place->dev : dev, &a31_usb_desc, &config);
	if (IS_ERR(bat->usb))
		return dev_err_probe(dev, PTR_ERR(bat->usb), "cannot register the cable\n");
	bat->psy = power_supply_register(place ? &place->dev : dev, &a31_battery_desc, &config);
	if (IS_ERR(bat->psy)) {
		power_supply_unregister(bat->usb);
		return dev_err_probe(dev, PTR_ERR(bat->psy), "cannot register\n");
	}
	pr_info("monitor ready, %u temperature points\n", bat->points);
	schedule_delayed_work(&bat->poll_work, 5 * HZ);
	return 0;
}

static const struct of_device_id a31_battery_match[] = {
	{ .compatible = "samsung,s2mu106-fuelgauge" },
	{ }
};

/* Never unbound, so the poll work and the converter channel stay valid. */
static struct i2c_driver a31_battery_driver = {
	.driver = {
		.name = "a31-battery",
		.of_match_table = a31_battery_match,
		.suppress_bind_attrs = true,
	},
	.probe = a31_battery_probe,
};
builtin_i2c_driver(a31_battery_driver);
