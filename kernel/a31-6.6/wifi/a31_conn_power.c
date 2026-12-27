// SPDX-License-Identifier: GPL-2.0
/*
 * Power domains of the connectivity chip (Wi-Fi, Bluetooth, GPS) and of the modem in the MT6768.
 *
 * The kernel has no driver for the MT6768 power controller. The donor's driver would also
 * take over the display and GPU domains, which LK and a31_gpu_power.c control, so this one
 * handles only "conn" (0) and "md1" (1). Registers and bits: clk-mt6768-pg.c of Samsung's 4.14 tree and
 * mtk-scpsys-mt6768.c of the donor.
 *
 * Every wait has a limit.
 */
#define pr_fmt(fmt) "A31 CONN: " fmt

#include <linux/bits.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/pm_domain.h>

#define SPM_PWR_STATUS		0x180
#define SPM_PWR_STATUS_2ND	0x184
#define SPM_MD_SRAM_ISO_CON	0x394
#define SPM_MD_EXTRA_PWR_CON	0x398
#define PWR_RST_B		BIT(0)
#define PWR_ISO			BIT(1)
#define PWR_ON			BIT(2)
#define PWR_ON_2ND		BIT(3)
#define PWR_CLK_DIS		BIT(4)
#define SRAM_PDN		BIT(8)

#define WAIT_US			10000

struct a31_bus_step {
	u32 set, clr, sta, mask;
};

#define STEP_0(bits)	{ 0x2a0, 0x2a4, 0x228, bits }
#define STEP_1(bits)	{ 0x2a8, 0x2ac, 0x258, bits }

struct a31_domain_data {
	const char *name;
	u32 con;
	u32 status;
	bool modem;
	/* Bus protection, in the order used to isolate the domain. */
	struct a31_bus_step bus[3];
};

static const struct a31_domain_data a31_domains[] = {
	{ "conn", 0x32c, BIT(1), false,
	  { STEP_0(BIT(13)), STEP_1(BIT(18)), STEP_0(BIT(14) | BIT(16)) } },
	{ "md1", 0x320, BIT(0), true,
	  { STEP_0(BIT(7)), STEP_0(BIT(3) | BIT(4)), STEP_1(BIT(6)) } },
};

struct a31_domain {
	struct generic_pm_domain pd;
	const struct a31_domain_data *data;
	void __iomem *spm;
	void __iomem *infra;
};

struct a31_power {
	struct genpd_onecell_data cells;
	struct generic_pm_domain *list[ARRAY_SIZE(a31_domains)];
	struct a31_domain domains[ARRAY_SIZE(a31_domains)];
};

static void update(struct a31_domain *dom, u32 offset, u32 clear, u32 set)
{
	writel((readl(dom->spm + offset) & ~clear) | set, dom->spm + offset);
}

static int wait_status(struct a31_domain *dom, u32 want)
{
	u32 value;
	int ret;

	ret = readl_poll_timeout_atomic(dom->spm + SPM_PWR_STATUS, value,
					(value & dom->data->status) == want, 1, WAIT_US);
	return ret ?: readl_poll_timeout_atomic(dom->spm + SPM_PWR_STATUS_2ND, value,
						(value & dom->data->status) == want, 1, WAIT_US);
}

static void bus_release(struct a31_domain *dom)
{
	const struct a31_bus_step *bus = dom->data->bus;
	int i;

	for (i = ARRAY_SIZE(dom->data->bus) - 1; i >= 0; i--)
		writel(bus[i].mask, dom->infra + bus[i].clr);
}

static int bus_isolate(struct a31_domain *dom)
{
	const struct a31_bus_step *bus = dom->data->bus;
	unsigned int i;
	u32 value;
	int ret;

	for (i = 0; i < ARRAY_SIZE(dom->data->bus); i++) {
		writel(bus[i].mask, dom->infra + bus[i].set);
		ret = readl_poll_timeout_atomic(dom->infra + bus[i].sta, value,
						(value & bus[i].mask) == bus[i].mask, 1, WAIT_US);
		if (ret) {
			pr_err("%s: bus step %u is busy: %08x\n", dom->data->name, i, value);
			/* The domain stays on, so its bus must stay open. */
			bus_release(dom);
			return ret;
		}
	}
	return 0;
}

static void report(struct a31_domain *dom, const char *what, int ret)
{
	pr_info("%s %s: %d, con %08x status %08x %08x\n", dom->data->name, what, ret,
		readl(dom->spm + dom->data->con), readl(dom->spm + SPM_PWR_STATUS),
		readl(dom->spm + SPM_PWR_STATUS_2ND));
}

static int a31_domain_on(struct generic_pm_domain *pd)
{
	struct a31_domain *dom = container_of(pd, struct a31_domain, pd);
	u32 con = dom->data->con;
	int ret;

	if (dom->data->modem)
		update(dom, con, PWR_RST_B, 0);
	update(dom, con, 0, PWR_ON);
	update(dom, con, 0, PWR_ON_2ND);
	ret = wait_status(dom, dom->data->status);
	if (ret)
		goto out;
	if (dom->data->modem) {
		update(dom, con, SRAM_PDN, 0);
		update(dom, SPM_MD_SRAM_ISO_CON, 0, BIT(0));
		update(dom, con, PWR_ISO, 0);
		update(dom, con, PWR_CLK_DIS, 0);
		update(dom, con, 0, PWR_RST_B);
		update(dom, SPM_MD_EXTRA_PWR_CON, BIT(0), 0);
	} else {
		update(dom, con, PWR_CLK_DIS, 0);
		update(dom, con, PWR_ISO, 0);
		update(dom, con, 0, PWR_RST_B);
	}
	bus_release(dom);
out:
	report(dom, "on", ret);
	return ret;
}

static int a31_domain_off(struct generic_pm_domain *pd)
{
	struct a31_domain *dom = container_of(pd, struct a31_domain, pd);
	u32 con = dom->data->con;
	int ret = bus_isolate(dom);

	if (ret)
		return ret;
	if (dom->data->modem) {
		update(dom, SPM_MD_EXTRA_PWR_CON, 0, BIT(0));
		update(dom, con, 0, PWR_CLK_DIS);
		update(dom, con, 0, PWR_ISO);
		update(dom, SPM_MD_SRAM_ISO_CON, BIT(0), 0);
		update(dom, con, 0, SRAM_PDN);
	} else {
		update(dom, con, 0, PWR_ISO);
		update(dom, con, 0, PWR_CLK_DIS);
		update(dom, con, PWR_RST_B, 0);
	}
	update(dom, con, PWR_ON, 0);
	update(dom, con, PWR_ON_2ND, 0);
	/* The bus is isolated and the switch is open: report a slow status, but count it as off. */
	ret = wait_status(dom, 0);
	report(dom, "off", ret);
	return 0;
}

static int add_domain(struct a31_domain *dom, const struct a31_domain_data *data,
		      void __iomem *spm, void __iomem *infra)
{
	dom->data = data;
	dom->spm = spm;
	dom->infra = infra;
	dom->pd.name = data->name;
	dom->pd.power_on = a31_domain_on;
	dom->pd.power_off = a31_domain_off;
	/* Both chips keep running during suspend: their drivers mark them as wakeup sources. */
	dom->pd.flags = GENPD_FLAG_ACTIVE_WAKEUP;
	report(dom, "from LK", 0);
	return pm_genpd_init(&dom->pd, NULL, !(readl(spm + SPM_PWR_STATUS) & data->status));
}

static int a31_conn_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	void __iomem *regs[2];
	struct a31_power *power;
	unsigned int i;
	int ret;

	power = devm_kzalloc(dev, sizeof(*power), GFP_KERNEL);
	if (!power)
		return -ENOMEM;
	for (i = 0; i < ARRAY_SIZE(regs); i++) {
		struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, i);

		/* The clock drivers map these blocks too, so do not request them. */
		if (!res)
			return -EINVAL;
		regs[i] = devm_ioremap(dev, res->start, resource_size(res));
		if (!regs[i])
			return -ENOMEM;
	}
	for (i = 0; i < ARRAY_SIZE(a31_domains); i++) {
		ret = add_domain(&power->domains[i], &a31_domains[i], regs[0], regs[1]);
		if (ret)
			goto remove;
		power->list[i] = &power->domains[i].pd;
	}
	power->cells.domains = power->list;
	power->cells.num_domains = ARRAY_SIZE(a31_domains);
	ret = of_genpd_add_provider_onecell(dev->of_node, &power->cells);
	if (!ret)
		return 0;
remove:
	while (i--)
		pm_genpd_remove(power->list[i]);
	return ret;
}

static const struct of_device_id a31_conn_match[] = {
	{ .compatible = "luxury,a31-conn-power" },
	{ }
};
MODULE_DEVICE_TABLE(of, a31_conn_match);

/* No remove: the drivers of the two chips cannot be unloaded either. */
static struct platform_driver a31_conn_driver = {
	.probe = a31_conn_probe,
	.driver = {
		.name = "a31-conn-power",
		.of_match_table = a31_conn_match,
		.suppress_bind_attrs = true,
	},
};

static int __init a31_conn_init(void)
{
	return platform_driver_register(&a31_conn_driver);
}
module_init(a31_conn_init);
MODULE_DESCRIPTION("A31 connectivity and modem power domains");
MODULE_LICENSE("GPL");
