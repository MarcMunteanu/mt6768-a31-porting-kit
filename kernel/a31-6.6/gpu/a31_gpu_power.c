// SPDX-License-Identifier: GPL-2.0
/*
 * Supplies, power domains and clock of the Mali-G52 in the MT6768.
 *
 * The order and the register values are the ones of Samsung's 4.14 tree
 * (mtk_gpufreq_core.c, clk-mt6768-pg.c and mali_kbase_config_mt6768.c). The GPU runs
 * at one fixed operating point of the stock table: there is no frequency scaling yet.
 *
 * Every wait has a limit. After a failed power-up the GPU stays off.
 */
#define pr_fmt(fmt) "A31 GPU: " fmt

#include <linux/clk.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/iopoll.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/regulator/consumer.h>

#include "a31_gpu.h"

/*
 * SEG_GPU_DVFS_FREQ11, VOLT11 and VSRAM11 of the stock table: the fastest point that keeps the
 * lowest memory supply. The stock limit of the MT6768 is 823 MHz, and LK leaves 0.8 V here.
 */
#define GPU_HZ			716000000UL
#define VGPU_UV			750000
#define VSRAM_UV		850000
#define VOLT_STEP_UV		6250

#define SPM_PWR_STATUS		0x180
#define SPM_PWR_STATUS_2ND	0x184
#define PWR_RST_B		BIT(0)
#define PWR_ISO			BIT(1)
#define PWR_ON			BIT(2)
#define PWR_ON_2ND		BIT(3)
#define PWR_CLK_DIS		BIT(4)
#define SRAM_PDN		BIT(8)
#define SRAM_PDN_ACK		BIT(12)

#define INFRA_PROTECT_SET	0x2a0
#define INFRA_PROTECT_CLR	0x2a4
#define INFRA_PROTECT_STA1	0x228
#define MFG_PROTECT_STEP1	BIT(25)
#define MFG_PROTECT_STEP2	(BIT(21) | BIT(22))

#define MFG_CG_SET		0x004
#define MFG_CG_CLR		0x008
#define MFG_CG_BG3D		BIT(0)
#define MFG_ASYNC_CON		0x020
#define MFG_ASYNC_CON_1		0x024
#define MFG_GLOBAL_CON		0x0b0
#define MFG_QCHANNEL_CON	0x0b4
#define MFG_TIMESTAMP		0x130
#define MFG_DEBUG_SEL		0x170
#define MFG_DEBUG_TOP		0x178
#define MFG_BUS_IDLE		BIT(2)

#define WAIT_US			10000

struct a31_domain {
	const char *name;
	u32 con;
	u32 status;
	bool sram;	/* memory without a bus: switched together with the domain */
};

enum { DOMAIN_ASYNC, DOMAIN_MFG, DOMAIN_CORE0, DOMAIN_CORE1, DOMAIN_COUNT };

static const struct a31_domain a31_domains[DOMAIN_COUNT] = {
	[DOMAIN_ASYNC] = { "async", 0x334, BIT(14), false },
	[DOMAIN_MFG]   = { "mfg",   0x338, BIT(11), false },
	[DOMAIN_CORE0] = { "core0", 0x34c, BIT(12), true },
	[DOMAIN_CORE1] = { "core1", 0x310, BIT(13), true },
};

enum { REG_MFG, REG_SPM, REG_INFRA, REG_COUNT };

struct a31_gpu {
	struct device *dev;
	void __iomem *regs[REG_COUNT];
	struct clk *mux, *main, *sub, *pll;
	struct regulator *vgpu, *vsram;
	struct mutex lock;	/* power state */
	bool on;
	bool logged;
};

static struct a31_gpu *a31_gpu;

static u32 rd(struct a31_gpu *gpu, unsigned int block, u32 offset)
{
	return readl(gpu->regs[block] + offset);
}

static void wr(struct a31_gpu *gpu, unsigned int block, u32 offset, u32 value)
{
	writel(value, gpu->regs[block] + offset);
}

static void update(struct a31_gpu *gpu, unsigned int block, u32 offset, u32 clear, u32 set)
{
	wr(gpu, block, offset, (rd(gpu, block, offset) & ~clear) | set);
}

static int wait_bits(struct a31_gpu *gpu, unsigned int block, u32 offset, u32 mask, u32 want)
{
	u32 value;

	return readl_poll_timeout(gpu->regs[block] + offset, value, (value & mask) == want,
				  1, WAIT_US);
}

static int domain_status(struct a31_gpu *gpu, const struct a31_domain *pd, u32 want)
{
	int ret = wait_bits(gpu, REG_SPM, SPM_PWR_STATUS, pd->status, want);

	return ret ?: wait_bits(gpu, REG_SPM, SPM_PWR_STATUS_2ND, pd->status, want);
}

static int domain_on(struct a31_gpu *gpu, const struct a31_domain *pd)
{
	int ret;

	update(gpu, REG_SPM, pd->con, 0, PWR_ON);
	update(gpu, REG_SPM, pd->con, 0, PWR_ON_2ND);
	ret = domain_status(gpu, pd, pd->status);
	if (ret)
		return ret;
	update(gpu, REG_SPM, pd->con, PWR_CLK_DIS, 0);
	update(gpu, REG_SPM, pd->con, PWR_ISO, 0);
	update(gpu, REG_SPM, pd->con, 0, PWR_RST_B);
	if (!pd->sram)
		return 0;
	update(gpu, REG_SPM, pd->con, SRAM_PDN, 0);
	return wait_bits(gpu, REG_SPM, pd->con, SRAM_PDN_ACK, 0);
}

static int domain_off(struct a31_gpu *gpu, const struct a31_domain *pd)
{
	int ret = 0;

	if (pd->sram) {
		update(gpu, REG_SPM, pd->con, 0, SRAM_PDN);
		ret = wait_bits(gpu, REG_SPM, pd->con, SRAM_PDN_ACK, SRAM_PDN_ACK);
	}
	update(gpu, REG_SPM, pd->con, 0, PWR_ISO);
	update(gpu, REG_SPM, pd->con, 0, PWR_CLK_DIS);
	update(gpu, REG_SPM, pd->con, PWR_RST_B, 0);
	update(gpu, REG_SPM, pd->con, PWR_ON, 0);
	update(gpu, REG_SPM, pd->con, PWR_ON_2ND, 0);
	return ret ?: domain_status(gpu, pd, 0);
}

/* The memory and the bus of the domain that holds the MFG registers and the L2 cache. */
static int bus_on(struct a31_gpu *gpu)
{
	int ret;

	update(gpu, REG_SPM, a31_domains[DOMAIN_MFG].con, SRAM_PDN, 0);
	ret = wait_bits(gpu, REG_SPM, a31_domains[DOMAIN_MFG].con, SRAM_PDN_ACK, 0);
	if (ret)
		return ret;
	wr(gpu, REG_INFRA, INFRA_PROTECT_CLR, MFG_PROTECT_STEP2);
	wr(gpu, REG_INFRA, INFRA_PROTECT_CLR, MFG_PROTECT_STEP1);
	return 0;
}

static int bus_off(struct a31_gpu *gpu)
{
	int ret;

	wr(gpu, REG_INFRA, INFRA_PROTECT_SET, MFG_PROTECT_STEP1);
	ret = wait_bits(gpu, REG_INFRA, INFRA_PROTECT_STA1, MFG_PROTECT_STEP1, MFG_PROTECT_STEP1);
	if (ret)
		return ret;
	wr(gpu, REG_INFRA, INFRA_PROTECT_SET, MFG_PROTECT_STEP2);
	ret = wait_bits(gpu, REG_INFRA, INFRA_PROTECT_STA1, MFG_PROTECT_STEP2, MFG_PROTECT_STEP2);
	if (ret)
		return ret;
	update(gpu, REG_SPM, a31_domains[DOMAIN_MFG].con, 0, SRAM_PDN);
	return wait_bits(gpu, REG_SPM, a31_domains[DOMAIN_MFG].con, SRAM_PDN_ACK, SRAM_PDN_ACK);
}

static int domains_on(struct a31_gpu *gpu)
{
	unsigned int i;
	int ret;

	for (i = 0; i < DOMAIN_COUNT; i++) {
		ret = domain_on(gpu, &a31_domains[i]);
		if (!ret && i == DOMAIN_MFG)
			ret = bus_on(gpu);
		if (ret) {
			pr_err("domain %s did not start: %d, con %08x status %08x %08x\n",
			       a31_domains[i].name, ret, rd(gpu, REG_SPM, a31_domains[i].con),
			       rd(gpu, REG_SPM, SPM_PWR_STATUS), rd(gpu, REG_SPM, SPM_PWR_STATUS_2ND));
			return ret;
		}
	}
	return 0;
}

/* The bus must be isolated before the domain loses its power. */
static int domains_off(struct a31_gpu *gpu)
{
	int i, ret;

	for (i = DOMAIN_COUNT - 1; i >= 0; i--) {
		ret = i == DOMAIN_MFG ? bus_off(gpu) : 0;
		if (!ret)
			ret = domain_off(gpu, &a31_domains[i]);
		if (ret) {
			pr_err("domain %s did not stop: %d\n", a31_domains[i].name, ret);
			return ret;
		}
	}
	return 0;
}

static int supplies_on(struct a31_gpu *gpu)
{
	int ret = regulator_enable(gpu->vsram);

	if (ret)
		return ret;
	ret = regulator_enable(gpu->vgpu);
	if (ret)
		regulator_disable(gpu->vsram);
	return ret;
}

static void supplies_off(struct a31_gpu *gpu)
{
	regulator_disable(gpu->vgpu);
	regulator_disable(gpu->vsram);
}

static void setup_registers(struct a31_gpu *gpu)
{
	wr(gpu, REG_MFG, MFG_CG_CLR, MFG_CG_BG3D);
	update(gpu, REG_MFG, MFG_GLOBAL_CON, BIT(8) | BIT(10), 0);
	update(gpu, REG_MFG, MFG_ASYNC_CON, 0, GENMASK(25, 22));
	update(gpu, REG_MFG, MFG_ASYNC_CON_1, 0, BIT(0));
	wr(gpu, REG_MFG, MFG_TIMESTAMP, BIT(0));
}

/* Returns 1 if the GPU lost its state, 0 if it was already on, or an error. */
int a31_gpu_power_on(void)
{
	struct a31_gpu *gpu = a31_gpu;
	int ret = 0;

	mutex_lock(&gpu->lock);
	if (gpu->on)
		goto unlock;
	ret = supplies_on(gpu);
	if (ret)
		goto unlock;
	/* The memories of the domains need the core clock to switch. */
	ret = clk_prepare_enable(gpu->mux);
	if (ret)
		goto supplies;
	/* After an error the domains keep their supplies: their state is not known. */
	ret = domains_on(gpu);
	if (ret)
		goto unlock;
	setup_registers(gpu);
	gpu->on = true;
	if (!gpu->logged)
		pr_info("on: %lu Hz, vgpu %d uV, vsram %d uV, status %08x\n",
			clk_get_rate(gpu->mux), regulator_get_voltage(gpu->vgpu),
			regulator_get_voltage(gpu->vsram), rd(gpu, REG_SPM, SPM_PWR_STATUS));
	gpu->logged = true;
	ret = 1;
	goto unlock;
supplies:
	supplies_off(gpu);
unlock:
	mutex_unlock(&gpu->lock);
	return ret;
}

void a31_gpu_power_off(void)
{
	struct a31_gpu *gpu = a31_gpu;

	mutex_lock(&gpu->lock);
	if (!gpu->on)
		goto unlock;
	wr(gpu, REG_MFG, MFG_QCHANNEL_CON, BIT(0));
	wr(gpu, REG_MFG, MFG_DEBUG_SEL, 3);
	if (wait_bits(gpu, REG_MFG, MFG_DEBUG_TOP, MFG_BUS_IDLE, MFG_BUS_IDLE)) {
		/* Cutting the power during a transfer can hang the whole chip. */
		pr_err_ratelimited("bus is busy, the GPU stays on\n");
		goto unlock;
	}
	wr(gpu, REG_MFG, MFG_CG_SET, MFG_CG_BG3D);
	gpu->on = false;
	if (domains_off(gpu))
		goto unlock;
	clk_disable_unprepare(gpu->mux);
	supplies_off(gpu);
unlock:
	mutex_unlock(&gpu->lock);
}

/* The GPU driver calls this first. It waits until the supplies are known. */
int a31_gpu_power_get(struct device *user)
{
	/* Pairs with the release in the probe. */
	struct a31_gpu *gpu = smp_load_acquire(&a31_gpu);

	if (!gpu)
		return dev_err_probe(user, -EPROBE_DEFER, "no GPU supply yet\n");
	if (!device_link_add(user, gpu->dev, DL_FLAG_AUTOREMOVE_CONSUMER))
		return -EINVAL;
	return 0;
}

static int a31_gpu_clock(struct a31_gpu *gpu)
{
	int ret;

	/* The PLL must not feed the GPU while its rate changes. */
	ret = clk_set_parent(gpu->mux, gpu->sub);
	if (!ret)
		ret = clk_set_rate(gpu->pll, GPU_HZ);
	if (!ret)
		ret = clk_set_parent(gpu->mux, gpu->main);
	if (ret)
		return dev_err_probe(gpu->dev, ret, "cannot set the clock\n");
	if (abs((long)(clk_get_rate(gpu->mux) - GPU_HZ)) > 1000000)
		return dev_err_probe(gpu->dev, -ERANGE, "clock is %lu Hz\n",
				     clk_get_rate(gpu->mux));
	return 0;
}

static int a31_gpu_voltage(struct a31_gpu *gpu)
{
	int ret;

	/* The memory supply must be 0.1 to 0.25 V above the core supply. */
	ret = regulator_set_voltage(gpu->vsram, VSRAM_UV, VSRAM_UV + VOLT_STEP_UV);
	if (!ret)
		ret = regulator_set_voltage(gpu->vgpu, VGPU_UV, VGPU_UV + VOLT_STEP_UV);
	return ret ? dev_err_probe(gpu->dev, ret, "cannot set the voltage\n") : 0;
}

static int a31_gpu_power_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct a31_gpu *gpu;
	unsigned int i;
	int ret;

	gpu = devm_kzalloc(dev, sizeof(*gpu), GFP_KERNEL);
	if (!gpu)
		return -ENOMEM;
	gpu->dev = dev;
	mutex_init(&gpu->lock);
	for (i = 0; i < REG_COUNT; i++) {
		struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, i);

		/* The clock drivers map these blocks too, so do not request them. */
		if (!res)
			return -EINVAL;
		gpu->regs[i] = devm_ioremap(dev, res->start, resource_size(res));
		if (!gpu->regs[i])
			return -ENOMEM;
	}
	gpu->mux = devm_clk_get(dev, "mux");
	gpu->main = devm_clk_get(dev, "main");
	gpu->sub = devm_clk_get(dev, "sub");
	gpu->pll = devm_clk_get(dev, "pll");
	if (IS_ERR(gpu->mux) || IS_ERR(gpu->main) || IS_ERR(gpu->sub) || IS_ERR(gpu->pll))
		return dev_err_probe(dev, -EPROBE_DEFER, "no clocks yet\n");
	gpu->vgpu = devm_regulator_get_optional(dev, "vgpu");
	gpu->vsram = devm_regulator_get_optional(dev, "vsram");
	if (IS_ERR(gpu->vgpu) || IS_ERR(gpu->vsram))
		return dev_err_probe(dev, -EPROBE_DEFER, "no regulators yet\n");
	pr_info("from LK: status %08x, clock %lu Hz, vgpu %d uV, vsram %d uV\n",
		rd(gpu, REG_SPM, SPM_PWR_STATUS), clk_get_rate(gpu->mux),
		regulator_get_voltage(gpu->vgpu), regulator_get_voltage(gpu->vsram));
	ret = a31_gpu_voltage(gpu);
	if (!ret)
		ret = a31_gpu_clock(gpu);
	if (ret)
		return ret;
	/* Pairs with the acquire in a31_gpu_power_get(). */
	smp_store_release(&a31_gpu, gpu);
	return 0;
}

static const struct of_device_id a31_gpu_power_match[] = {
	{ .compatible = "luxury,a31-gpu-power" },
	{ }
};

static struct platform_driver a31_gpu_power_driver = {
	.probe = a31_gpu_power_probe,
	.driver = {
		.name = "a31-gpu-power",
		.of_match_table = a31_gpu_power_match,
		.suppress_bind_attrs = true,
	},
};
builtin_platform_driver(a31_gpu_power_driver);
