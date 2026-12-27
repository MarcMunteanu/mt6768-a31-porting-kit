// SPDX-License-Identifier: GPL-2.0
/*
 * Power domain of the connectivity chip (Wi-Fi, Bluetooth, GPS) in the MT6768.
 *
 * The kernel has no driver for the MT6768 power controller. The donor's driver would also
 * take over the display and GPU domains, which LK and a31_gpu_power.c control, so this one
 * handles only "conn". Registers and bits: clk-mt6768-pg.c of Samsung's 4.14 tree and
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
#define SPM_CONN_PWR_CON	0x32c
#define CONN_STATUS		BIT(1)
#define PWR_RST_B		BIT(0)
#define PWR_ISO			BIT(1)
#define PWR_ON			BIT(2)
#define PWR_ON_2ND		BIT(3)
#define PWR_CLK_DIS		BIT(4)

#define WAIT_US			10000

struct a31_conn {
	struct generic_pm_domain pd;
	void __iomem *spm;
	void __iomem *infra;
};

/* Bus protection, in the order used to isolate the chip. */
static const struct {
	u32 set, clr, sta, mask;
} a31_conn_bus[] = {
	{ 0x2a0, 0x2a4, 0x228, BIT(13) },
	{ 0x2a8, 0x2ac, 0x258, BIT(18) },
	{ 0x2a0, 0x2a4, 0x228, BIT(14) | BIT(16) },
};

static void update(struct a31_conn *conn, u32 clear, u32 set)
{
	void __iomem *con = conn->spm + SPM_CONN_PWR_CON;

	writel((readl(con) & ~clear) | set, con);
}

static int wait_status(struct a31_conn *conn, u32 want)
{
	u32 value;
	int ret;

	ret = readl_poll_timeout_atomic(conn->spm + SPM_PWR_STATUS, value,
					(value & CONN_STATUS) == want, 1, WAIT_US);
	return ret ?: readl_poll_timeout_atomic(conn->spm + SPM_PWR_STATUS_2ND, value,
						(value & CONN_STATUS) == want, 1, WAIT_US);
}

static void bus_release(struct a31_conn *conn)
{
	int i;

	for (i = ARRAY_SIZE(a31_conn_bus) - 1; i >= 0; i--)
		writel(a31_conn_bus[i].mask, conn->infra + a31_conn_bus[i].clr);
}

static int bus_isolate(struct a31_conn *conn)
{
	unsigned int i;
	u32 value;
	int ret;

	for (i = 0; i < ARRAY_SIZE(a31_conn_bus); i++) {
		u32 mask = a31_conn_bus[i].mask;

		writel(mask, conn->infra + a31_conn_bus[i].set);
		ret = readl_poll_timeout_atomic(conn->infra + a31_conn_bus[i].sta, value,
						(value & mask) == mask, 1, WAIT_US);
		if (ret) {
			pr_err("bus step %u is busy: %08x\n", i, value);
			/* The chip stays on, so its bus must stay open. */
			bus_release(conn);
			return ret;
		}
	}
	return 0;
}

static void report(struct a31_conn *conn, const char *what, int ret)
{
	pr_info("%s: %d, con %08x status %08x %08x\n", what, ret,
		readl(conn->spm + SPM_CONN_PWR_CON), readl(conn->spm + SPM_PWR_STATUS),
		readl(conn->spm + SPM_PWR_STATUS_2ND));
}

static int a31_conn_on(struct generic_pm_domain *pd)
{
	struct a31_conn *conn = container_of(pd, struct a31_conn, pd);
	int ret;

	update(conn, 0, PWR_ON);
	update(conn, 0, PWR_ON_2ND);
	ret = wait_status(conn, CONN_STATUS);
	if (!ret) {
		update(conn, PWR_CLK_DIS, 0);
		update(conn, PWR_ISO, 0);
		update(conn, 0, PWR_RST_B);
		bus_release(conn);
	}
	report(conn, "on", ret);
	return ret;
}

static int a31_conn_off(struct generic_pm_domain *pd)
{
	struct a31_conn *conn = container_of(pd, struct a31_conn, pd);
	int ret = bus_isolate(conn);

	if (ret)
		return ret;
	update(conn, 0, PWR_ISO);
	update(conn, 0, PWR_CLK_DIS);
	update(conn, PWR_RST_B, 0);
	update(conn, PWR_ON, 0);
	update(conn, PWR_ON_2ND, 0);
	/* The bus is isolated and the switch is open: report a slow status, but count it as off. */
	ret = wait_status(conn, 0);
	report(conn, "off", ret);
	return 0;
}

static int a31_conn_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	void __iomem *regs[2];
	struct a31_conn *conn;
	unsigned int i;
	int ret;

	conn = devm_kzalloc(dev, sizeof(*conn), GFP_KERNEL);
	if (!conn)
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
	conn->spm = regs[0];
	conn->infra = regs[1];
	conn->pd.name = "a31-conn";
	conn->pd.power_on = a31_conn_on;
	conn->pd.power_off = a31_conn_off;
	/* The chip keeps its firmware during suspend: wmt_drv marks it as a wakeup source. */
	conn->pd.flags = GENPD_FLAG_ACTIVE_WAKEUP;
	report(conn, "from LK", 0);
	ret = pm_genpd_init(&conn->pd, NULL,
			    !(readl(conn->spm + SPM_PWR_STATUS) & CONN_STATUS));
	if (ret)
		return ret;
	ret = of_genpd_add_provider_simple(dev->of_node, &conn->pd);
	if (ret)
		pm_genpd_remove(&conn->pd);
	return ret;
}

static const struct of_device_id a31_conn_match[] = {
	{ .compatible = "luxury,a31-conn-power" },
	{ }
};
MODULE_DEVICE_TABLE(of, a31_conn_match);

/* No remove: the chip's driver cannot be unloaded either. */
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
MODULE_DESCRIPTION("A31 connectivity power domain");
MODULE_LICENSE("GPL");
