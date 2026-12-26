// SPDX-License-Identifier: GPL-2.0
/*
 * Key matrix of the MT6768, used by the volume up button of the Galaxy A31.
 *
 * Follows the Samsung driver drivers/input/keyboard/mediatek/kpd.c: it writes only the debounce
 * time, and the pins and the scanned lines stay as the bootloader left them. The key map comes
 * from the overlay in the dtbo partition. Power and volume down are on the MT6358.
 */
#define pr_fmt(fmt) "A31 keypad: " fmt

#include <linux/bits.h>
#include <linux/clk.h>
#include <linux/input.h>
#include <linux/interrupt.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_wakeup.h>

#define KP_MEM(i)		(0x04 + 4 * (i))
#define KP_DEBOUNCE		0x18
#define KP_DEBOUNCE_MASK	GENMASK(13, 0)
#define KP_DEBOUNCE_STOCK	0x400
#define KP_KEYS			72
#define KP_WORDS		DIV_ROUND_UP(KP_KEYS, 16)
/* The last line of each group of nine is for keys of the MT6358, not of the matrix. */
#define KP_IS_PMIC_KEY(i)	((i) % 9 == 8)

struct a31_keypad {
	void __iomem *base;
	struct input_dev *input;
	u32 map[KP_KEYS];
	u16 state[KP_WORDS];
};

static irqreturn_t a31_keypad_irq(int irq, void *data)
{
	struct a31_keypad *keypad = data;
	int i;

	pm_wakeup_event(keypad->input->dev.parent, 500);
	for (i = 0; i < KP_WORDS; i++) {
		u16 state = readw(keypad->base + KP_MEM(i));
		unsigned long change = state ^ keypad->state[i];
		int bit;

		keypad->state[i] = state;
		for_each_set_bit(bit, &change, 16) {
			int key = i * 16 + bit;

			/* A cleared bit is a pressed key. */
			if (key < KP_KEYS && keypad->map[key])
				input_report_key(keypad->input, keypad->map[key], !(state & BIT(bit)));
		}
	}
	input_sync(keypad->input);
	return IRQ_HANDLED;
}

static int a31_keypad_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	u32 debounce = KP_DEBOUNCE_STOCK;
	struct a31_keypad *keypad;
	struct clk *clk;
	int irq, ret, i, keys = 0;

	keypad = devm_kzalloc(dev, sizeof(*keypad), GFP_KERNEL);
	if (!keypad)
		return -ENOMEM;
	ret = of_property_read_u32_array(dev->of_node, "mediatek,kpd-hw-init-map", keypad->map, KP_KEYS);
	if (ret)
		return dev_err_probe(dev, ret, "no key map from the dtbo partition\n");
	of_property_read_u32(dev->of_node, "mediatek,kpd-key-debounce", &debounce);

	keypad->base = devm_platform_ioremap_resource(pdev, 0);
	if (IS_ERR(keypad->base))
		return PTR_ERR(keypad->base);
	clk = devm_clk_get_enabled(dev, "kpd");
	if (IS_ERR(clk))
		return dev_err_probe(dev, PTR_ERR(clk), "no clock\n");
	keypad->input = devm_input_allocate_device(dev);
	if (!keypad->input)
		return -ENOMEM;
	keypad->input->name = "mtk-kpd";
	keypad->input->id.bustype = BUS_HOST;
	for (i = 0; i < KP_KEYS; i++) {
		if (KP_IS_PMIC_KEY(i) || keypad->map[i] > KEY_MAX)
			keypad->map[i] = 0;
		if (!keypad->map[i])
			continue;
		input_set_capability(keypad->input, EV_KEY, keypad->map[i]);
		pr_info("key %d has code %u\n", i, keypad->map[i]);
		keys++;
	}
	if (!keys)
		return dev_err_probe(dev, -EINVAL, "the key map is empty\n");
	ret = input_register_device(keypad->input);
	if (ret)
		return ret;

	writew(debounce & KP_DEBOUNCE_MASK, keypad->base + KP_DEBOUNCE);
	/* Start from the released state, so a key held during boot is reported later. */
	memset(keypad->state, 0xff, sizeof(keypad->state));
	irq = platform_get_irq(pdev, 0);
	if (irq < 0)
		return irq;
	device_init_wakeup(dev, true);
	ret = devm_request_threaded_irq(dev, irq, NULL, a31_keypad_irq, IRQF_ONESHOT, "mtk-kpd", keypad);
	if (ret)
		return dev_err_probe(dev, ret, "no interrupt\n");
	if (enable_irq_wake(irq))
		pr_warn("cannot wake the phone\n");
	return 0;
}

static const struct of_device_id a31_keypad_match[] = {
	{ .compatible = "mediatek,kp" },
	{ }
};
MODULE_DEVICE_TABLE(of, a31_keypad_match);

static struct platform_driver a31_keypad_driver = {
	.probe = a31_keypad_probe,
	.driver = {
		.name = "a31-keypad",
		.of_match_table = a31_keypad_match,
		.suppress_bind_attrs = true,
	},
};
module_platform_driver(a31_keypad_driver);

MODULE_DESCRIPTION("Galaxy A31 key matrix");
MODULE_LICENSE("GPL");
