// SPDX-License-Identifier: GPL-2.0
/*
 * CPU frequency and voltage of the MT6768 in the Galaxy A31.
 *
 * Tables, order and register values are the ones of Samsung's 4.14 tree
 * (cpufreq_v1/src/mach/mt6768 and freqhopping/mt6768). There the SSPM firmware changes
 * the clock after the kernel starts it. Nothing starts it here, so this driver does the
 * steps: voltage up, clock, voltage down. FHCTL moves the PLL in small steps while the
 * CPUs run from it.
 *
 * - The voltages are the factory ones. 4.14 lowers them later for each chip.
 * - The PMIC keeps the CPU memory supply 0.1 V above the core supply by itself.
 * - The small cores and the bus between the clusters (CCI) share one supply.
 * - Without a working temperature sensor the driver does not start.
 * - Each step is measured once with a timed loop before cpufreq may use the table.
 */
#define pr_fmt(fmt) "A31 cpufreq: " fmt

#include <asm/arch_timer.h>
#include <linux/clk.h>
#include <linux/cpufreq.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_qos.h>
#include <linux/regmap.h>
#include <linux/regulator/consumer.h>
#include <linux/smp.h>
#include <linux/thermal.h>
#include <linux/workqueue.h>

#include "a31_cpufreq.h"

#define OPPS			16
#define VOLT_STEP_UV		6250
#define VSRAM_MIN_UV		850000
#define SETTLE_READS		20

#define FHCTL			0xe00
#define FHCTL_HP_EN		(FHCTL + 0x04)
#define FHCTL_CLK_CON		(FHCTL + 0x08)
#define FHCTL_RST_CON		(FHCTL + 0x0c)
#define FHCTL_SLOPE0		(FHCTL + 0x10)
#define FHCTL_SLOPE0_VALUE	0x6003c97
/* Offsets inside the block of one PLL. */
#define FH_CFG			0x00
#define FH_UPDNLMT		0x04
#define FH_DDS			0x08
#define FH_DVFS			0x0c
#define FH_MON			0x10
#define FH_CFG_ENABLE		BIT(0)
#define FH_CFG_DVFS		BIT(2)
#define DDS_MASK		GENMASK(21, 0)
#define DDS_TRIGGER		BIT(31)
#define POSDIV_MASK		GENMASK(26, 24)
#define POSDIV_SHIFT		24

#define CKDIV_DIVIDER(v)	(((v) >> 17) & 0x1f)
#define CKDIV_SOURCE(v)		(((v) >> 9) & 0x3)
/* 4.14 writes 8 for "divide by 1". LK leaves 0, which means the same. */
#define CKDIV_BY_ONE(v)		(CKDIV_DIVIDER(v) == 0 || CKDIV_DIVIDER(v) == 8)
#define CKDIV_FROM_PLL		1

/* PMIC: VSRAM follows VPROC with an offset, between two limits. */
#define VSRAM_TRACK_ON		(BIT(1) | BIT(2))
#define VSRAM_TRACK_OFFSET	0x1000
#define VSRAM_TRACK_LIMITS	0x6338

#define POLL_MS			250
#define LOG_POLLS		(30000 / POLL_MS)
#define HOT			80000
#define COOL			72000
#define TOO_HOT			95000
#define LEVELS			7
#define LEVEL_STEP		2
#define BAD_READS		4

enum { PLL_LL, PLL_L, PLL_CCI, PLLS };
enum { REG_APMIXED, REG_MCUCFG, REG_THERM, REG_AUXADC, REG_INFRA, REGS };

struct a31_opp {
	u16 mhz;
	u8 posdiv;	/* 0, 1, 2: divide by 1, 2, 4 */
	u32 uv;		/* the higher one of the tables for chip levels 0 and 3 */
};

struct a31_pll {
	const char *name;
	u32 con1;
	u32 fh;
	u32 fh_bit;
	u32 ckdiv;
	unsigned int cpu;	/* first CPU, or nr_cpu_ids for the bus */
	unsigned int index;
	struct a31_opp opp[OPPS];
};

/*
 * FHCTL block 0 moves the PLL at 0x20c and block 7 the one at 0x21c. The hopping_id of the
 * 4.14 cpufreq table says the opposite, but nothing uses it there.
 */
static struct a31_pll plls[PLLS] = {
	[PLL_LL] = {
		"small", 0x21c, FHCTL + 0xc8, BIT(7), 0xa2a0, 0, 0, {
		{ 1700, 1,  962500 }, { 1625, 1,  931250 }, { 1500, 1,  893750 },
		{ 1450, 1,  881250 }, { 1375, 1,  856250 }, { 1325, 1,  843750 },
		{ 1275, 1,  831250 }, { 1175, 1,  800000 }, { 1100, 1,  775000 },
		{ 1050, 1,  762500 }, {  999, 1,  743750 }, {  950, 1,  731250 },
		{  900, 1,  718750 }, {  850, 2,  700000 }, {  774, 2,  675000 },
		{  500, 2,  650000 } }
	},
	[PLL_L] = {
		"big", 0x20c, FHCTL + 0x3c, BIT(0), 0xa2a4, 6, 0, {
		{ 2000, 0, 1087500 }, { 1950, 0, 1075000 }, { 1900, 0, 1062500 },
		{ 1850, 0, 1050000 }, { 1800, 0, 1031250 }, { 1710, 0, 1000000 },
		{ 1621, 0,  968750 }, { 1532, 1,  931250 }, { 1443, 1,  900000 },
		{ 1354, 1,  868750 }, { 1295, 1,  843750 }, { 1176, 1,  800000 },
		{ 1087, 1,  768750 }, {  998, 1,  731250 }, {  909, 1,  700000 },
		{  850, 1,  675000 } }
	},
	[PLL_CCI] = {
		"bus", 0x22c, FHCTL + 0xdc, BIT(8), 0xa2e0, UINT_MAX, 0, {
		{ 1187, 1,  950000 }, { 1120, 1,  906250 }, { 1049, 1,  881250 },
		{ 1014, 1,  868750 }, {  961, 1,  843750 }, {  909, 1,  825000 },
		{  856, 1,  800000 }, {  821, 1,  787500 }, {  768, 1,  762500 },
		{  733, 2,  750000 }, {  698, 2,  737500 }, {  663, 2,  718750 },
		{  628, 2,  706250 }, {  593, 2,  693750 }, {  558, 2,  675000 },
		{  500, 2,  650000 } }
	},
};

/* Bus step for each pair of steps, [small][big], from the running 4.14 kernel. */
static const u8 cci_map[OPPS][OPPS] = {
	{ 3, 4, 4, 5, 5, 6, 6, 6, 6,  6,  6,  6,  6,  6,  6,  6 },
	{ 3, 4, 4, 5, 5, 6, 7, 7, 7,  7,  7,  7,  7,  7,  7,  7 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9,  9,  9,  9,  9,  9,  9,  9 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9,  9,  9,  9,  9,  9,  9,  9 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 10, 10, 10, 10, 10, 10, 10 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 11, 11, 11, 11, 11 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 12, 12, 12, 12, 12 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 13, 13, 13, 13 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 14, 14, 14 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 15, 15, 15 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 15, 15, 15 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 15, 15, 15 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 15, 15, 15 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 15, 15, 15 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 15, 15, 15 },
	{ 3, 4, 4, 5, 5, 6, 7, 8, 9, 11, 11, 13, 14, 15, 15, 15 },
};

struct a31_supply {
	const char *name;
	struct regulator *vproc, *vsram;
	u32 track;		/* first PMIC register of the tracking */
	int uv;
};

static struct {
	void __iomem *regs[REGS];
	/* supply[0]: small cores and bus, supply[1]: big cores */
	struct a31_supply supply[2];
	struct mutex lock;	/* voltages, PLLs and their index */
	bool broken;		/* a step failed: leave clock and voltage alone */
	struct cpufreq_frequency_table table[2][OPPS + 1];
	struct freq_qos_request limit[2];
	struct delayed_work poll;
	unsigned int level, polls, bad;
	int temp;
} a31 = {
	.supply = { { .name = "vproc12", .track = 0x1b6c }, { .name = "vproc11", .track = 0x1b64 } },
};

static u32 rd(u32 offset)
{
	return readl(a31.regs[REG_APMIXED] + offset);
}

static void wr(u32 value, u32 offset)
{
	writel(value, a31.regs[REG_APMIXED] + offset);
}

static unsigned int pll_khz(const struct a31_pll *pll)
{
	u32 con1 = rd(pll->con1);

	return (((u64)(con1 & DDS_MASK) * 26000) >> 14) >> ((con1 & POSDIV_MASK) >> POSDIV_SHIFT);
}

static void set_posdiv(const struct a31_pll *pll, unsigned int posdiv)
{
	wr((rd(pll->con1) & ~POSDIV_MASK) | posdiv << POSDIV_SHIFT, pll->con1);
	/* The next register write must come after the new divider is in use. */
	rd(pll->con1);
	udelay(1);
}

static int hop(const struct a31_pll *pll, u32 dds)
{
	unsigned long flags;
	unsigned int i;
	u32 mon;

	local_irq_save(flags);
	wr((rd(pll->con1) & DDS_MASK) | DDS_TRIGGER, pll->fh + FH_DDS);
	wr(rd(pll->fh + FH_CFG) | FH_CFG_DVFS, pll->fh + FH_CFG);
	wr(rd(pll->fh + FH_CFG) | FH_CFG_ENABLE, pll->fh + FH_CFG);
	wr(FHCTL_SLOPE0_VALUE, FHCTL_SLOPE0);
	wr(rd(FHCTL_HP_EN) | pll->fh_bit, FHCTL_HP_EN);
	mb(); /* FHCTL must own the PLL before the new value arrives. */
	wr(dds | DDS_TRIGGER, pll->fh + FH_DVFS);
	for (i = 0; i < 100; i++) {
		mon = rd(pll->fh + FH_MON) & DDS_MASK;
		if (mon == dds)
			break;
		udelay(10);
	}
	/* Give the PLL the value that it has now, also after a timeout. */
	mon = rd(pll->fh + FH_MON) & DDS_MASK;
	wr((rd(pll->con1) & ~DDS_MASK) | mon | DDS_TRIGGER, pll->con1);
	wr(rd(FHCTL_HP_EN) & ~pll->fh_bit, FHCTL_HP_EN);
	mb(); /* The PLL register is in charge again. */
	local_irq_restore(flags);
	return mon == dds ? 0 : -ETIMEDOUT;
}

static int set_pll(struct a31_pll *pll, unsigned int index)
{
	const struct a31_opp *opp = &pll->opp[index];
	unsigned int posdiv = (rd(pll->con1) & POSDIV_MASK) >> POSDIV_SHIFT;
	u32 dds = (((u32)opp->mhz << opp->posdiv) << 14) / 26;
	int ret;

	/* Divide more before the PLL moves and less after it, so the CPU never runs too fast. */
	if (posdiv < opp->posdiv)
		set_posdiv(pll, opp->posdiv);
	ret = hop(pll, dds);
	if (ret)
		return ret;
	if (posdiv > opp->posdiv)
		set_posdiv(pll, opp->posdiv);
	pll->index = index;
	return 0;
}

static int set_supply(struct a31_supply *supply, int uv)
{
	int ret, vproc = 0, vsram = 0, delta = abs(uv - supply->uv);
	unsigned int i;

	if (!delta)
		return 0;
	ret = regulator_set_voltage(supply->vproc, uv, uv + VOLT_STEP_UV - 1);
	if (ret)
		return ret;
	/* 7.5 mV per microsecond, plus the time of the command. */
	udelay(delta / 7500 + 6);
	/* The PMIC reports the voltage of this moment. It can still be on its way up. */
	for (i = 0; i < SETTLE_READS; i++) {
		vproc = regulator_get_voltage(supply->vproc);
		vsram = regulator_get_voltage(supply->vsram);
		if (vproc >= uv && vsram >= VSRAM_MIN_UV && vsram >= vproc)
			break;
		udelay(5);
	}
	if (vproc < uv || vsram < VSRAM_MIN_UV || vsram < vproc) {
		pr_err("%s: wanted %d uV, got %d, memory %d\n", supply->name, uv, vproc, vsram);
		return -EIO;
	}
	supply->uv = uv;
	return 0;
}

/*
 * After an error nothing watches the temperature, so go back to the speed that LK uses.
 * A lower clock is safe at every voltage; the voltage stays as it is.
 */
static void slow_down(void)
{
	static const u8 lk_index[PLLS] = { 7, 12, 7 };
	unsigned int i;

	for (i = 0; i < PLLS; i++)
		if (pll_khz(&plls[i]) > plls[i].opp[lk_index[i]].mhz * 1000 &&
		    set_pll(&plls[i], lk_index[i]))
			pr_err("%s does not slow down\n", plls[i].name);
}

static int set_opps(unsigned int small, unsigned int big)
{
	unsigned int target[PLLS] = { small, big, cci_map[small][big] };
	int uv[2] = {
		max(plls[PLL_LL].opp[small].uv, plls[PLL_CCI].opp[target[PLL_CCI]].uv),
		plls[PLL_L].opp[big].uv,
	};
	unsigned int i;
	int ret = 0;

	lockdep_assert_held(&a31.lock);
	if (a31.broken)
		return -EIO;
	for (i = 0; i < 2 && !ret; i++)
		if (uv[i] > a31.supply[i].uv)
			ret = set_supply(&a31.supply[i], uv[i]);
	for (i = 0; i < PLLS && !ret; i++)
		if (plls[i].index != target[i])
			ret = set_pll(&plls[i], target[i]);
	for (i = 0; i < 2 && !ret; i++)
		if (uv[i] < a31.supply[i].uv)
			ret = set_supply(&a31.supply[i], uv[i]);
	if (ret) {
		a31.broken = true;
		slow_down();
		pr_err("stopped after an error %d: %u %u %u kHz, %d %d uV\n", ret,
		       pll_khz(&plls[PLL_LL]), pll_khz(&plls[PLL_L]), pll_khz(&plls[PLL_CCI]),
		       a31.supply[0].uv, a31.supply[1].uv);
	}
	return ret;
}

/* Counts the time of a chain of additions that takes one cycle each. */
static void measure(void *khz)
{
	unsigned long flags, x = 0, loops = 1000;
	u64 start, ticks;

	local_irq_save(flags);
	start = __arch_counter_get_cntvct();
	asm volatile("1:	.rept 128\n"
		     "	add	%0, %0, #1\n"
		     "	.endr\n"
		     "	subs	%1, %1, #1\n"
		     "	b.ne	1b\n" : "+r" (x), "+r" (loops) : : "cc");
	ticks = __arch_counter_get_cntvct() - start;
	local_irq_restore(flags);
	*(unsigned int *)khz = div64_u64((u64)x * (arch_timer_get_cntfrq() / 1000), ticks);
}

static int check_speed(const struct a31_pll *pll)
{
	unsigned int khz = 0, want = pll_khz(pll);
	int ret = smp_call_function_single(pll->cpu, measure, &khz, 1);

	if (ret)
		return ret;
	pr_info("%s: %u kHz set, %u kHz measured\n", pll->name, want, khz);
	return abs((int)(khz - want)) > want / 12 ? -ERANGE : 0;
}

static int check_steps(void)
{
	unsigned int small = plls[PLL_LL].index, big = plls[PLL_L].index;
	int i, ret = 0;

	for (i = OPPS - 1; i >= 0 && !ret; i--) {
		ret = set_opps(i, big);
		if (!ret)
			ret = check_speed(&plls[PLL_LL]);
	}
	if (!ret)
		ret = set_opps(small, big);
	for (i = OPPS - 1; i >= 0 && !ret; i--) {
		ret = set_opps(small, i);
		if (!ret)
			ret = check_speed(&plls[PLL_L]);
	}
	/* Back to the slow start step in every case; this does nothing after a failed step. */
	i = set_opps(small, big);
	return ret ?: i;
}

/* The step that is not faster than now. */
static unsigned int start_index(const struct a31_pll *pll)
{
	unsigned int i, mhz = pll_khz(pll) / 1000 + 1;

	for (i = 0; i < OPPS - 1; i++)
		if (pll->opp[i].mhz <= mhz)
			break;
	return i;
}

/* Checks everything before it gives an error, so one start of the phone shows all values. */
static int check_start(struct device *dev)
{
	unsigned int i;
	bool good = true;

	for (i = 0; i < PLLS; i++) {
		u32 ckdiv = readl(a31.regs[REG_MCUCFG] + plls[i].ckdiv);

		pr_info("%s from LK: %u kHz, con1 %08x, divider %08x\n", plls[i].name,
			pll_khz(&plls[i]), rd(plls[i].con1), ckdiv);
		if (!CKDIV_BY_ONE(ckdiv) || CKDIV_SOURCE(ckdiv) != CKDIV_FROM_PLL)
			good = false;
		if (plls[i].cpu < nr_cpu_ids && check_speed(&plls[i]))
			good = false;
	}
	pr_info("hopping from LK: %08x\n", rd(FHCTL_HP_EN));
	if (rd(FHCTL_HP_EN) & (plls[PLL_LL].fh_bit | plls[PLL_L].fh_bit | plls[PLL_CCI].fh_bit))
		good = false;
	for (i = 0; i < 2; i++) {
		struct a31_supply *supply = &a31.supply[i];
		struct regmap *pmic = regulator_get_regmap(supply->vproc);
		unsigned int on = 0, offset = 0, limits = 0;

		if (IS_ERR_OR_NULL(pmic) || regmap_read(pmic, supply->track, &on) ||
		    regmap_read(pmic, supply->track + 2, &offset) ||
		    regmap_read(pmic, supply->track + 4, &limits))
			return dev_err_probe(dev, -EIO, "cannot read the PMIC\n");
		supply->uv = regulator_get_voltage(supply->vproc);
		pr_info("%s from LK: %d uV, memory %d uV, tracking %x %x %x\n", supply->name,
			supply->uv, regulator_get_voltage(supply->vsram), on, offset, limits);
		if ((on & VSRAM_TRACK_ON) != VSRAM_TRACK_ON || offset != VSRAM_TRACK_OFFSET ||
		    limits != VSRAM_TRACK_LIMITS || supply->uv < 600000)
			good = false;
	}
	return good ? 0 : dev_err_probe(dev, -EINVAL, "unexpected start values\n");
}

static void setup_fhctl(void)
{
	unsigned int i;

	for (i = 0; i < PLLS; i++) {
		wr(rd(FHCTL_CLK_CON) | plls[i].fh_bit, FHCTL_CLK_CON);
		wr(rd(FHCTL_RST_CON) & ~plls[i].fh_bit, FHCTL_RST_CON);
		wr(rd(FHCTL_RST_CON) | plls[i].fh_bit, FHCTL_RST_CON);
		wr(0, plls[i].fh + FH_CFG);
		wr(0, plls[i].fh + FH_UPDNLMT);
		wr(0, plls[i].fh + FH_DDS);
	}
}

/* Moves every PLL to a table step. It lowers the clock or keeps it. */
static int first_step(void)
{
	unsigned int small = start_index(&plls[PLL_LL]), big = start_index(&plls[PLL_L]);
	unsigned int i;

	/* The bus step may be faster than now. set_opps() raises the voltage before it. */
	for (i = 0; i < PLLS; i++)
		plls[i].index = OPPS;
	return set_opps(small, big);
}

static struct a31_pll *policy_pll(const struct cpufreq_policy *policy)
{
	return &plls[policy->cpu >= plls[PLL_L].cpu ? PLL_L : PLL_LL];
}

static int a31_cpufreq_target(struct cpufreq_policy *policy, unsigned int index)
{
	bool big = policy_pll(policy) == &plls[PLL_L];
	int ret;

	mutex_lock(&a31.lock);
	ret = set_opps(big ? plls[PLL_LL].index : index, big ? index : plls[PLL_L].index);
	mutex_unlock(&a31.lock);
	return ret;
}

static unsigned int a31_cpufreq_get(unsigned int cpu)
{
	const struct a31_pll *pll = &plls[cpu >= plls[PLL_L].cpu ? PLL_L : PLL_LL];
	unsigned int index = READ_ONCE(pll->index);

	/* The PLL gives some kHz less than the table. Report the table value. */
	return READ_ONCE(a31.broken) ? pll_khz(pll) : pll->opp[index].mhz * 1000;
}

static int a31_cpufreq_init(struct cpufreq_policy *policy)
{
	unsigned int which = policy_pll(policy) - plls, cpu;

	for_each_possible_cpu(cpu)
		if ((cpu >= plls[PLL_L].cpu) == (which == PLL_L))
			cpumask_set_cpu(cpu, policy->cpus);
	policy->freq_table = a31.table[which];
	policy->cpuinfo.transition_latency = 300 * NSEC_PER_USEC;
	policy->transition_delay_us = 2000;
	return 0;
}

static struct cpufreq_driver a31_cpufreq_driver = {
	.name = "a31-cpufreq",
	.flags = CPUFREQ_NEED_INITIAL_FREQ_CHECK | CPUFREQ_HAVE_GOVERNOR_PER_POLICY,
	.verify = cpufreq_generic_frequency_table_verify,
	.target_index = a31_cpufreq_target,
	.get = a31_cpufreq_get,
	.init = a31_cpufreq_init,
	.attr = cpufreq_generic_attr,
};

static void set_level(unsigned int level)
{
	unsigned int i, index = min(level * LEVEL_STEP, OPPS - 1U);

	if (level == a31.level)
		return;
	pr_info("limit %u -> %u at %d millidegrees\n", a31.level, level, a31.temp);
	a31.level = level;
	for (i = 0; i < 2; i++)
		if (freq_qos_update_request(&a31.limit[i], plls[i].opp[index].mhz * 1000) < 0)
			pr_err_ratelimited("cannot set the limit of %s\n", plls[i].name);
}

static void a31_poll(struct work_struct *work)
{
	unsigned int level = a31.level;

	if (a31_cpu_temp_read(&a31.temp)) {
		if (++a31.bad >= BAD_READS)
			level = LEVELS;
	} else {
		a31.bad = 0;
		if (a31.temp >= TOO_HOT)
			level = LEVELS;
		else if (a31.temp >= HOT)
			level = min(level + 1, LEVELS + 0U);
		else if (a31.temp < COOL && level)
			level--;
	}
	set_level(level);
	if (!(a31.polls++ % LOG_POLLS))
		pr_info("%d millidegrees, limit %u, %u %u %u MHz\n", a31.temp, level,
			pll_khz(&plls[PLL_LL]) / 1000, pll_khz(&plls[PLL_L]) / 1000,
			pll_khz(&plls[PLL_CCI]) / 1000);
	queue_delayed_work(system_highpri_wq, &a31.poll, msecs_to_jiffies(POLL_MS));
}

static int zone_temp(struct thermal_zone_device *zone, int *temp)
{
	return a31_cpu_temp_read(temp);
}

/* The name that the vendor thermal service of the A31 looks for. */
static struct thermal_zone_device_ops zone_ops = { .get_temp = zone_temp };

static int add_limits(struct device *dev)
{
	unsigned int i;
	int ret;

	for (i = 0; i < 2; i++) {
		struct cpufreq_policy *policy = cpufreq_cpu_get(plls[i].cpu);

		if (!policy)
			return dev_err_probe(dev, -ENODEV, "no policy for %s\n", plls[i].name);
		ret = freq_qos_add_request(&policy->constraints, &a31.limit[i], FREQ_QOS_MAX,
					   plls[i].opp[0].mhz * 1000);
		cpufreq_cpu_put(policy);
		if (ret < 0 && i)
			freq_qos_remove_request(&a31.limit[0]);
		if (ret < 0)
			return dev_err_probe(dev, ret, "no limit for %s\n", plls[i].name);
	}
	return 0;
}

static int check_chip(struct device *dev)
{
	u32 segment, bin;

	if (a31_devinfo(30, &segment) || a31_devinfo(50, &bin))
		return dev_err_probe(dev, -ENODATA, "no chip type from LK\n");
	switch (segment) {
	case 0x80: case 0x01: case 0x40: case 0x02:
	case 0xe0: case 0x07: case 0x10: case 0x08:
		pr_info("MT6768, bin %x\n", (bin >> 4) & 0xf);
		return 0;
	}
	/* The other types have other tables. */
	return dev_err_probe(dev, -ENODEV, "unknown chip type %x\n", segment);
}

static int get_resources(struct platform_device *pdev)
{
	static const char * const vsram[] = { "vsram12", "vsram11" };
	struct device *dev = &pdev->dev;
	struct clk *therm, *auxadc;
	unsigned int i;

	for (i = 0; i < REGS; i++) {
		struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, i);

		/* The clock drivers map some of these blocks too, so do not request them. */
		if (!res)
			return -EINVAL;
		a31.regs[i] = devm_ioremap(dev, res->start, resource_size(res));
		if (!a31.regs[i])
			return -ENOMEM;
	}
	for (i = 0; i < 2; i++) {
		a31.supply[i].vproc = devm_regulator_get_optional(dev, a31.supply[i].name);
		a31.supply[i].vsram = devm_regulator_get_optional(dev, vsram[i]);
		if (IS_ERR(a31.supply[i].vproc) || IS_ERR(a31.supply[i].vsram))
			return dev_err_probe(dev, -EPROBE_DEFER, "no regulators yet\n");
	}
	therm = devm_clk_get_enabled(dev, "therm");
	auxadc = devm_clk_get_enabled(dev, "auxadc");
	if (IS_ERR(therm) || IS_ERR(auxadc))
		return dev_err_probe(dev, -EPROBE_DEFER, "no clocks yet\n");
	return 0;
}

static void fill_tables(void)
{
	unsigned int i, j;

	for (i = 0; i < 2; i++) {
		for (j = 0; j < OPPS; j++)
			a31.table[i][j].frequency = plls[i].opp[j].mhz * 1000;
		a31.table[i][OPPS].frequency = CPUFREQ_TABLE_END;
	}
}

static int a31_cpufreq_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct thermal_zone_device *zone;
	int ret, temp_ret;

	mutex_init(&a31.lock);
	ret = get_resources(pdev);
	if (!ret)
		ret = check_chip(dev);
	if (ret)
		return ret;
	ret = check_start(dev);
	temp_ret = a31_cpu_temp_init(dev, a31.regs[REG_THERM], a31.regs[REG_AUXADC],
				     a31.regs[REG_INFRA], a31.regs[REG_APMIXED]);
	if (ret || temp_ret)
		return ret ?: temp_ret;
	setup_fhctl();
	mutex_lock(&a31.lock);
	ret = first_step();
	if (!ret)
		ret = check_steps();
	mutex_unlock(&a31.lock);
	if (ret)
		return dev_err_probe(dev, ret, "the steps do not work\n");
	fill_tables();
	ret = cpufreq_register_driver(&a31_cpufreq_driver);
	if (ret)
		return ret;
	ret = add_limits(dev);
	if (ret) {
		cpufreq_unregister_driver(&a31_cpufreq_driver);
		return ret;
	}
	INIT_DELAYED_WORK(&a31.poll, a31_poll);
	queue_delayed_work(system_highpri_wq, &a31.poll, 0);
	zone = thermal_zone_device_register_with_trips("mtktscpu", NULL, 0, 0, NULL, &zone_ops,
						       NULL, 0, 0);
	if (IS_ERR(zone))
		dev_warn(dev, "no thermal zone: %ld\n", PTR_ERR(zone));
	return 0;
}

/* LK expects a middle speed and voltage after a restart. */
static void a31_cpufreq_shutdown(struct platform_device *pdev)
{
	if (!a31.table[0][0].frequency)
		return;
	mutex_lock(&a31.lock);
	set_opps(7, 11);
	a31.broken = true;
	mutex_unlock(&a31.lock);
}

static const struct of_device_id a31_cpufreq_match[] = {
	{ .compatible = "luxury,a31-cpufreq" },
	{ }
};

static struct platform_driver a31_cpufreq_platform = {
	.probe = a31_cpufreq_probe,
	.shutdown = a31_cpufreq_shutdown,
	.driver = {
		.name = "a31-cpufreq",
		.of_match_table = a31_cpufreq_match,
		.suppress_bind_attrs = true,
	},
};
builtin_platform_driver(a31_cpufreq_platform);

MODULE_LICENSE("GPL");
