// SPDX-License-Identifier: GPL-2.0
/*
 * The codec calibrates the headphone output with the ADC and the eFuse of the PMIC. The PMIC core driver of this kernel
 * does not create these two devices; the donor's does.
 */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>

static const char * const a31_snd_devices[] = { "mediatek,mt6358-efuse", "mediatek,mt6358-auxadc" };

static int __init a31_snd_devices_init(void)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "mediatek,mt6358");
	struct platform_device *pmic = node ? of_find_device_by_node(node) : NULL;
	int i, ret = 0;

	/* Both drivers take the registers from the driver data of their parent. */
	if (!pmic || !platform_get_drvdata(pmic)) {
		pr_err("A31 sound: no PMIC\n");
		ret = -ENODEV;
	}
	for (i = 0; i < ARRAY_SIZE(a31_snd_devices) && !ret; i++) {
		struct device_node *child = of_get_compatible_child(node, a31_snd_devices[i]);

		if (!child || !of_platform_device_create(child, NULL, &pmic->dev)) {
			pr_err("A31 sound: cannot create %s\n", a31_snd_devices[i]);
			ret = -ENODEV;
		}
		of_node_put(child);
	}
	if (pmic)
		put_device(&pmic->dev);
	of_node_put(node);
	return ret;
}
module_init(a31_snd_devices_init);

/* No exit: the codec keeps using both devices. */
MODULE_DESCRIPTION("PMIC devices that the A31 sound codec needs");
MODULE_LICENSE("GPL");
