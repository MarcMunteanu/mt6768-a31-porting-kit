// SPDX-License-Identifier: GPL-2.0
/*
 * CPU temperature sensors of the MT6768.
 *
 * Three hardware controllers read eight sensors through AUXADC channel 11. The setup and
 * the formula are the ones of Samsung's 4.14 tree (thermal/mt6768/src/mtk_tc.c). The
 * hardware reset on overheating is not used.
 */
#define pr_fmt(fmt) "A31 CPU temp: " fmt

#include <linux/bits.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/io.h>
#include <linux/of.h>

#include "a31_cpufreq.h"

#define TEMPMONCTL0		0x000
#define TEMPMONCTL1		0x004
#define TEMPMONCTL2		0x008
#define TEMPMONINT		0x00c
#define TEMPMONIDET0		0x014
#define TEMPMSRCTL0		0x038
#define TEMPMSRCTL1		0x03c
#define TEMPAHBPOLL		0x040
#define TEMPAHBTO		0x044
#define TEMPADCPNP0		0x048
#define TEMPADCMUX		0x054
#define TEMPADCEN		0x060
#define TEMPPNPMUXADDR		0x064
#define TEMPADCMUXADDR		0x068
#define TEMPADCENADDR		0x074
#define TEMPADCVALIDADDR	0x078
#define TEMPADCVOLTADDR		0x07c
#define TEMPRDCTRL		0x080
#define TEMPADCVALIDMASK	0x084
#define TEMPADCVOLTAGESHIFT	0x088
#define TEMPADCWRITECTRL	0x08c
#define TEMPMSR0		0x090
#define CONTROLLER_SIZE		0x100

#define AUXADC_PHYS		0x11001000
#define AUXADC_CON0		0x000
#define AUXADC_CON1_SET		0x008
#define AUXADC_CON1_CLR		0x00c
#define AUXADC_DAT11		0x040
#define AUXADC_MISC		0x094
#define AUXADC_POWER		BIT(14)
#define AUXADC_CH11		BIT(11)

#define INFRA_RST_SET		0x120
#define INFRA_RST_CLR		0x124
#define TS_CON0			0x600
#define TS_CON0_BUFFER_OFF	GENMASK(29, 28)
#define TS_CON1_PHYS		0x1000c604

#define SENSORS			8
#define SENSORS_PER_CONTROLLER	3
#define RAW_MASK		0xfff
#define TEMP_MIN		(-20000)
#define TEMP_MAX		150000

static struct {
	void __iomem *therm;
	int oe, gain, degc, slope;
	int room[SENSORS];
} cal;

int a31_devinfo(unsigned int index, u32 *value)
{
	struct device_node *chosen = of_find_node_by_path("/chosen");
	const u32 *words;
	int size = 0;

	words = of_get_property(chosen, "atag,devinfo", &size);
	of_node_put(chosen);
	/* The first word is the number of words that follow. LK writes them in CPU order. */
	if (!words || (index + 2) * sizeof(u32) > size || index >= words[0])
		return -ENODATA;
	*value = words[index + 1];
	return 0;
}

static int read_calibration(struct device *dev)
{
	u32 w0, w1, w2, w3;
	int ge, oe, offset[SENSORS];
	unsigned int i;

	if (a31_devinfo(101, &w0) || a31_devinfo(100, &w1) || a31_devinfo(102, &w2) ||
	    a31_devinfo(114, &w3))
		return dev_err_probe(dev, -ENODATA, "no sensor calibration from LK\n");
	if (!(w1 & BIT(0)))
		return dev_err_probe(dev, -EINVAL, "this chip has no sensor calibration\n");
	ge = w0 >> 22;
	oe = (w0 >> 12) & 0x3ff;
	offset[0] = (w1 >> 17) & 0x1ff;
	offset[1] = (w1 >> 8) & 0x1ff;
	offset[2] = w0 & 0x1ff;
	offset[3] = w2 >> 23;
	offset[4] = (w2 >> 5) & 0x1ff;
	offset[5] = w3 & 0x1ff;
	offset[6] = (w3 >> 9) & 0x1ff;
	offset[7] = (w3 >> 18) & 0x1ff;
	cal.degc = (w1 >> 1) & 0x3f;
	/* The slope counts only when the ID bit is set. */
	cal.slope = w0 & BIT(9) ? w1 >> 26 : 0;
	if (w1 & BIT(7))
		cal.slope = -cal.slope;
	if (ge < 265 || ge > 758 || oe < 265 || oe > 758 || !cal.degc)
		return dev_err_probe(dev, -EINVAL, "bad sensor calibration\n");
	cal.oe = oe - 512;
	cal.gain = 10000 + (ge - 512) * 10000 / 4096;
	for (i = 0; i < SENSORS; i++) {
		if (offset[i] > 484)
			return dev_err_probe(dev, -EINVAL, "bad calibration of sensor %u\n", i);
		cal.room[i] = (offset[i] + 3350 - cal.oe) * 10000 / 4096 * 10000 / cal.gain;
	}
	return 0;
}

static int raw_to_millidegrees(int raw, int room)
{
	int value = (((raw - cal.oe) * 10000) >> 12) * 10000 / cal.gain - room;

	value = value * 15 / 18;
	return (cal.degc * 10 / 2 - value * 1000 / (1534 + cal.slope * 10)) * 100;
}

static void setup_controller(void __iomem *base, unsigned int first)
{
	const unsigned int count = min_t(unsigned int, SENSORS - first, SENSORS_PER_CONTROLLER);
	unsigned int i;

	writel(0, base + TEMPMONINT);
	writel(0x0000000c, base + TEMPMONCTL1);
	writel(0x0001003b, base + TEMPMONCTL2);
	writel(0x0000030d, base + TEMPAHBPOLL);
	writel(0x00000492, base + TEMPMSRCTL0);
	writel(0xffffffff, base + TEMPAHBTO);
	for (i = 0; i < 3; i++)
		writel(0, base + TEMPMONIDET0 + i * 4);
	writel(AUXADC_CH11, base + TEMPADCMUX);
	writel(AUXADC_PHYS + AUXADC_CON1_CLR, base + TEMPADCMUXADDR);
	writel(AUXADC_CH11, base + TEMPADCEN);
	writel(AUXADC_PHYS + AUXADC_CON1_SET, base + TEMPADCENADDR);
	writel(AUXADC_PHYS + AUXADC_DAT11, base + TEMPADCVALIDADDR);
	writel(AUXADC_PHYS + AUXADC_DAT11, base + TEMPADCVOLTADDR);
	writel(0, base + TEMPRDCTRL);
	writel(0x2c, base + TEMPADCVALIDMASK);
	writel(0, base + TEMPADCVOLTAGESHIFT);
	/* The value that selects each sensor is its number. */
	for (i = 0; i < count; i++)
		writel(first + i, base + TEMPADCPNP0 + i * 4);
	writel(TS_CON1_PHYS, base + TEMPPNPMUXADDR);
	writel(3, base + TEMPADCWRITECTRL);
}

int a31_cpu_temp_read(int *millidegrees)
{
	int hottest = TEMP_MIN;
	unsigned int i;

	for (i = 0; i < SENSORS; i++) {
		void __iomem *base = cal.therm + i / SENSORS_PER_CONTROLLER * CONTROLLER_SIZE;
		int raw = readl(base + TEMPMSR0 + i % SENSORS_PER_CONTROLLER * 4) & RAW_MASK;
		int temp = raw_to_millidegrees(raw, cal.room[i]);

		if (!raw || temp < TEMP_MIN || temp > TEMP_MAX)
			return -EIO;
		hottest = max(hottest, temp);
	}
	*millidegrees = hottest;
	return 0;
}

int a31_cpu_temp_init(struct device *dev, void __iomem *therm, void __iomem *auxadc,
		      void __iomem *infra, void __iomem *apmixed)
{
	unsigned int first;
	int temp, ret;

	ret = read_calibration(dev);
	if (ret)
		return ret;
	cal.therm = therm;
	writel(BIT(0), infra + INFRA_RST_SET);
	udelay(10);
	writel(BIT(0), infra + INFRA_RST_CLR);
	writel(readl(apmixed + TS_CON0) & ~TS_CON0_BUFFER_OFF, apmixed + TS_CON0);
	udelay(200);
	writel(readl(auxadc + AUXADC_MISC) | AUXADC_POWER, auxadc + AUXADC_MISC);
	writel(readl(auxadc + AUXADC_CON0) & ~AUXADC_CH11, auxadc + AUXADC_CON0);
	writel(AUXADC_CH11, auxadc + AUXADC_CON1_CLR);
	for (first = 0; first < SENSORS; first += SENSORS_PER_CONTROLLER)
		setup_controller(therm + first / SENSORS_PER_CONTROLLER * CONTROLLER_SIZE, first);
	writel(AUXADC_CH11, auxadc + AUXADC_CON1_SET);
	for (first = 0; first < SENSORS; first += SENSORS_PER_CONTROLLER) {
		void __iomem *base = therm + first / SENSORS_PER_CONTROLLER * CONTROLLER_SIZE;

		writel(readl(base + TEMPMSRCTL1) & ~0x10e, base + TEMPMSRCTL1);
		writel(BIT(min_t(unsigned int, SENSORS - first, SENSORS_PER_CONTROLLER)) - 1, base + TEMPMONCTL0);
	}
	/* One round takes 5 ms and the filter needs four samples. */
	msleep(60);
	ret = a31_cpu_temp_read(&temp);
	if (ret || temp < 5000 || temp > 95000) {
		for (first = 0; first < SENSORS; first++)
			pr_err("sensor %u raw %08x\n", first,
			       readl(therm + first / SENSORS_PER_CONTROLLER * CONTROLLER_SIZE +
				     TEMPMSR0 + first % SENSORS_PER_CONTROLLER * 4));
		return dev_err_probe(dev, ret ?: -ERANGE, "no plausible CPU temperature\n");
	}
	pr_info("%d millidegrees\n", temp);
	return 0;
}
