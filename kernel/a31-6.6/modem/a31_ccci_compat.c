// SPDX-License-Identifier: GPL-2.0
/*
 * What the MediaTek modem driver needs from drivers this kernel does not have.
 * Four functions:
 * - the crash dump (mrdump) and the interrupt dump only help to analyse a crash of the modem
 * - the display would move its MIPI or oscillator clock when the modem reports interference; this display driver
 *   cannot do that, so the request is only logged and the reception may suffer on some bands
 * And who may switch the modem's supplies in the MT6358. The 4.14 kernel sets this for every supply at boot
 * (PMIC_LP_INIT_SETTING); the regulator driver of this kernel does not. Only the modem's own supplies are set here.
 */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>

/* Bits of OP_EN and OP_CFG: 0 software, 1 to 3 the clock requests SRCLKEN0 to 2. */
#define A31_USERS	GENMASK(3, 0)
#define A31_SOFTWARE	BIT(0)
#define A31_SRCLKEN1	BIT(2)

static const struct {
	const char *name;
	u16 op_en, op_cfg, users;
} a31_rails[] = {
	/* The core of the modem must keep its voltage while the modem sleeps. */
	{ "vmodem", 0x1590, 0x1596, A31_SOFTWARE },
	/* The radio supplies are on while the modem asks for them (OP_CFG 0: on and off, not low power). */
	{ "vfe28", 0x1c0a, 0x1c10, A31_SOFTWARE | A31_SRCLKEN1 },
	{ "vrf18", 0x1c1e, 0x1c24, A31_SOFTWARE | A31_SRCLKEN1 },
	{ "vrf12", 0x1c32, 0x1c38, A31_SOFTWARE | A31_SRCLKEN1 },
};

/* Read only, to compare with the 4.14 kernel: the supplies the modem uses (enable, users, voltage) and the oscillator. */
static const u16 a31_shown[] = {
	0x1588, 0x158a, 0x1590, 0x1596, 0x159e, 0x15a0, 0x15a6,	/* vmodem */
	0x1488, 0x148a, 0x1490, 0x1496, 0x149e,			/* vcore */
	0x1690, 0x1696, 0x169e, 0x1710, 0x1716, 0x171e,		/* vs1, vs2 */
	0x1ba6, 0x1bae, 0x1bb4, 0x1bc0,				/* vsram_others */
	0x1a88, 0x1a8a, 0x1a90,					/* vxo22 */
	0x1c08, 0x1c0a, 0x1c10, 0x1c1c, 0x1c1e, 0x1c24, 0x1c30, 0x1c32, 0x1c38,	/* vfe28, vrf18, vrf12 */
	0x788, 0x790, 0x798, 0x79c, 0x7a2, 0x7aa, 0x7b2, 0x7b8,	/* DCXO */
};

static struct regmap *a31_pmic;

static int a31_rails_get(char *buffer, const struct kernel_param *kp)
{
	int i, ret, len = 0;
	u32 value;

	if (!a31_pmic)
		return -ENODEV;
	for (i = 0; i < ARRAY_SIZE(a31_shown); i++) {
		ret = regmap_read(a31_pmic, a31_shown[i], &value);
		if (ret)
			return ret;
		len += sysfs_emit_at(buffer, len, "%x=%x ", a31_shown[i], value);
	}
	return len + sysfs_emit_at(buffer, len, "\n");
}

static const struct kernel_param_ops a31_rails_ops = { .get = a31_rails_get };
module_param_cb(rails, &a31_rails_ops, NULL, 0444);

int mrdump_mini_add_extra_file(unsigned long vaddr, unsigned long paddr, unsigned long size, const char *name);
void mt_irq_dump_status(unsigned int irq);
void mtk_disp_mipi_ccci_callback(unsigned int en, unsigned int usrdata);
void mtk_disp_osc_ccci_callback(unsigned int en, unsigned int usrdata);

int mrdump_mini_add_extra_file(unsigned long vaddr, unsigned long paddr, unsigned long size, const char *name)
{
	return -1;
}
EXPORT_SYMBOL_GPL(mrdump_mini_add_extra_file);

void mt_irq_dump_status(unsigned int irq)
{
	pr_info("A31 CCCI: no status dump for interrupt %u\n", irq);
}
EXPORT_SYMBOL_GPL(mt_irq_dump_status);

void mtk_disp_mipi_ccci_callback(unsigned int en, unsigned int usrdata)
{
	pr_info("A31 CCCI: the modem asks for another MIPI clock (%u, %u), not supported\n", en, usrdata);
}
EXPORT_SYMBOL_GPL(mtk_disp_mipi_ccci_callback);

void mtk_disp_osc_ccci_callback(unsigned int en, unsigned int usrdata)
{
	pr_info("A31 CCCI: the modem asks for another panel clock (%u, %u), not supported\n", en, usrdata);
}
EXPORT_SYMBOL_GPL(mtk_disp_osc_ccci_callback);

static int __init a31_ccci_compat_init(void)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "mediatek,mt6358");
	struct platform_device *pdev = node ? of_find_device_by_node(node) : NULL;
	struct regmap *map = pdev ? dev_get_regmap(pdev->dev.parent, NULL) : NULL;
	u32 en, cfg, new_en, new_cfg;
	int i, ret = 0;

	of_node_put(node);
	if (pdev)
		put_device(&pdev->dev);
	if (!map) {
		pr_err("A31 CCCI: no PMIC, the modem must not start\n");
		return -ENODEV;
	}
	for (i = 0; i < ARRAY_SIZE(a31_rails) && !ret; i++) {
		ret = regmap_read(map, a31_rails[i].op_en, &en);
		ret = ret ?: regmap_read(map, a31_rails[i].op_cfg, &cfg);
		/* First what a clock request does, then who may do it. */
		ret = ret ?: regmap_update_bits(map, a31_rails[i].op_cfg, a31_rails[i].users & ~A31_SOFTWARE, 0);
		ret = ret ?: regmap_update_bits(map, a31_rails[i].op_en, A31_USERS, a31_rails[i].users);
		ret = ret ?: regmap_read(map, a31_rails[i].op_en, &new_en);
		ret = ret ?: regmap_read(map, a31_rails[i].op_cfg, &new_cfg);
		if (!ret)
			pr_info("A31 CCCI: %s users %#x -> %#x, config %#x -> %#x\n", a31_rails[i].name, en, new_en,
				cfg, new_cfg);
	}
	if (ret) {
		pr_err("A31 CCCI: the PMIC does not answer: %d\n", ret);
		return ret;
	}
	a31_pmic = map;
	return 0;
}
module_init(a31_ccci_compat_init);

/* There is no exit on purpose: the settings must stay while the modem can run. */
MODULE_DESCRIPTION("Functions the MediaTek modem driver expects from other drivers");
MODULE_LICENSE("GPL");
