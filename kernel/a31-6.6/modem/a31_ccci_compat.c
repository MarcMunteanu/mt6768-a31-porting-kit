// SPDX-License-Identifier: GPL-2.0
/*
 * What the MediaTek modem driver needs from drivers this kernel does not have.
 * Four functions:
 * - the crash dump (mrdump) and the interrupt dump only help to analyse a crash of the modem
 * - the display would move its MIPI or oscillator clock when the modem reports interference; this display driver
 *   cannot do that, so the request is only logged and the reception may suffer on some bands
 * And who may switch the modem's supplies in the MT6358, only for tests: by default they stay as LK leaves them. The 4.14
 * kernel also gives the radio supplies to the clock request SRCLKEN1 at boot (PMIC_LP_INIT_SETTING). Whether the modem
 * needs that is not known yet: it started twice without it (image 47), but fails without it in other boots too.
 * And the voltage of the modem's core, see hold_vmodem.
 * And the program of the SPM, the power management controller. It gives the modem its clock and its memory when the
 * modem asks for them, so without it the modem cannot wake up after its first sleep. The boot loader and the ATF load
 * the program, the 4.14 kernel starts it at boot (mtk_spm_init() and mtk_spmfw_init()). Here it is started the way
 * that kernel does with DVFSRC off: it must not change the voltage of the chip nor the speed of the memory.
 */
#include <linux/arm-smccc.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/kthread.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>
#include <linux/sched.h>
#include <linux/wait.h>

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

/* Calls to the ATF: mtk_secure_api.h and mtk_spm_internal.h of the 4.14 kernel. */
#define A31_SMC_SPM_FIRMWARE_STATUS	0xc2000221
#define A31_SMC_SPM_VCOREFS		0xc2000226
#define A31_SMC_SPM_ARGS		0xc200022a
#define A31_SPM_ARGS_FIRMWARE		0
#define A31_SPM_VCOREFS_LOAD		0
#define A31_SPM_VCOREFS_START		1
/* sleep_def.h: the common scenario, without changes of the core voltage and of the memory speed. */
#define A31_SPM_FLAGS			(BIT(10) | BIT(3) | BIT(4))
#define A31_SPM_PCM_REG15		0x13c	/* not 0 while the program runs */

/* The 4.14 users of the modem's supplies, see above. */
static bool radio_users;
module_param(radio_users, bool, 0444);

static bool start_spm = true;
module_param(start_spm, bool, 0444);

/* Write the PMIC registers to the log, to compare with the 4.14 kernel. */
static bool dump_pmic;
module_param(dump_pmic, bool, 0444);

/*
 * Keep the voltage of the modem's core. 3 ms after its first message the modem writes 0 (0.5 V) to the register, and
 * most starts then hang (images 47 to 59: 7 of 38 starts reached READY and these died 40 s later; with the voltage
 * put back all five lived). The modem takes its voltages from a table in the SPM (SPM_DVFS_CMD16 to 23) whose
 * first five entries are 0 here. Who fills them under 4.14 is not known yet. 0 switches this off, only for tests.
 */
static bool hold_vmodem = true;
module_param(hold_vmodem, bool, 0444);

/* Which program: 1 is for LPDDR4X at 3600, what the 4.14 kernel finds in this phone (/sys/power/spm/spmfw_version). */
static int spm_program = 1;
module_param(spm_program, int, 0444);

/* Read only: requests and answers of the modem (REG13 and REG7), its power domain and the state of the program. */
static const u16 a31_spm_shown[] = {
	0x000, 0x004, 0x008, 0x00c, 0x018, 0x01c, 0x020, 0x024, 0x0b8, 0x0bc, 0x0c0, 0x0e0, 0x11c, 0x130, 0x134, 0x13c,
	0x158, 0x178, 0x17c, 0x194, 0x1c8, 0x320, 0x430, 0x43c, 0x600, 0x658,
};

static void __iomem *a31_spm;
static void __iomem *a31_spm_md;
static struct regmap *a31_pmic;
/* SPM_DVFS_CMD16 to 23 and eight spare words, which only the modem writes. */
#define A31_SPM_MD_WORDS	16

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

static int a31_spm_get(char *buffer, const struct kernel_param *kp)
{
	int i, len = 0;

	if (!a31_spm)
		return -ENODEV;
	for (i = 0; i < ARRAY_SIZE(a31_spm_shown); i++)
		len += sysfs_emit_at(buffer, len, "%x=%x ", a31_spm_shown[i], readl(a31_spm + a31_spm_shown[i]));
	for (i = 0; a31_spm_md && i < A31_SPM_MD_WORDS; i++)
		len += sysfs_emit_at(buffer, len, "md%x=%x ", 4 * i, readl(a31_spm_md + 4 * i));
	return len + sysfs_emit_at(buffer, len, "\n");
}

static const struct kernel_param_ops a31_spm_ops = { .get = a31_spm_get };
module_param_cb(spm, &a31_spm_ops, NULL, 0444);

/* Read only: every register of the PMIC before the modem starts, to compare with the 4.14 kernel. */
/* The blocks that hold something under 4.14. The PMIC bridge refuses a read above 0x5e0 (access violation, image 51). */
static const u16 a31_pmic_blocks[][2] = {
	{ 0x0, 0x5e0 }, { 0x780, 0x7e0 }, { 0x900, 0x920 }, { 0x980, 0x9a0 }, { 0xa00, 0xac0 },
	{ 0xc00, 0xca0 }, { 0xd00, 0xda0 }, { 0xe00, 0xe20 }, { 0xe80, 0xea0 }, { 0xf00, 0xfc0 },
	{ 0x1000, 0x1020 }, { 0x1080, 0x1120 }, { 0x1180, 0x1280 }, { 0x1300, 0x13c0 }, { 0x1400, 0x1440 },
	{ 0x1480, 0x14c0 }, { 0x1500, 0x1540 }, { 0x1580, 0x15c0 }, { 0x1600, 0x1640 }, { 0x1680, 0x16c0 },
	{ 0x1700, 0x1740 }, { 0x1780, 0x17c0 }, { 0x1800, 0x18e0 }, { 0x1a00, 0x1a20 }, { 0x1a60, 0x1ce0 },
	{ 0x1d00, 0x1dc0 }, { 0x1e00, 0x1ee0 }, { 0x1f00, 0x1f20 }, { 0x2200, 0x22e0 }, { 0x2300, 0x23a0 },
	{ 0x2400, 0x2440 }, { 0x2480, 0x24a0 }, { 0x2500, 0x2560 },
};

static void a31_pmic_dump_block(unsigned int reg, unsigned int end)
{
	u32 value[16];
	int i;

	for (; reg < end; reg += 2 * ARRAY_SIZE(value)) {
		char line[ARRAY_SIZE(value) * 5 + 1];
		int len = 0;

		for (i = 0; i < ARRAY_SIZE(value); i++) {
			if (regmap_read(a31_pmic, reg + 2 * i, &value[i])) {
				pr_warn("A31 PMIC %04x: no read\n", reg + 2 * i);
				return;
			}
			len += scnprintf(line + len, sizeof(line) - len, " %04x", value[i]);
		}
		pr_info("A31 PMIC %04x:%s\n", reg, line);
	}
}

static void a31_pmic_dump(void)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(a31_pmic_blocks); i++)
		a31_pmic_dump_block(a31_pmic_blocks[i][0], a31_pmic_blocks[i][1]);
}

#define A31_VMODEM_VOSEL	0x15a6
#define A31_VMODEM_MASK		0x7f
/* The voltage LK leaves, 0.75 V. Nothing else is ever written. */
#define A31_VMODEM_LK		0x28
#define A31_LOGGED_CHANGES	200
/* Fast while the modem starts; after that only a slow look, which also shows whether it ever happens later. */
#define A31_START_MS		10000
#define A31_SLOW_MS		1000

static DECLARE_WAIT_QUEUE_HEAD(a31_modem_wait);
static atomic_t a31_modem_starts = ATOMIC_INIT(0);

static void a31_vmodem_show_table(void)
{
	u32 word[A31_SPM_MD_WORDS];
	int i;

	if (!a31_spm_md)
		return;
	for (i = 0; i < A31_SPM_MD_WORDS; i++)
		word[i] = readl(a31_spm_md + 4 * i);
	pr_info("A31 VMODEM table: %*ph\n", 32, word);
	pr_info("A31 VMODEM spare: %*ph\n", 32, word + 8);
}

/* One look at the voltage. Only a 0 is corrected: another value would be a choice of the modem. */
static int a31_vmodem_check(u32 *last)
{
	static int logged;
	u32 value;
	int ret = regmap_read(a31_pmic, A31_VMODEM_VOSEL, &value);

	if (ret)
		return ret;
	value &= A31_VMODEM_MASK;
	/* First the voltage, then the log: the modem hangs within a few milliseconds. */
	if (!value)
		ret = regmap_update_bits(a31_pmic, A31_VMODEM_VOSEL, A31_VMODEM_MASK, A31_VMODEM_LK);
	if (value != *last && logged < A31_LOGGED_CHANGES) {
		logged++;
		pr_info("A31 VMODEM: %#x -> %#x%s\n", *last, value, value ? "" : ", put back");
		a31_vmodem_show_table();
	}
	*last = value ?: A31_VMODEM_LK;
	return ret;
}

static int a31_vmodem_thread(void *unused)
{
	u32 last = A31_VMODEM_LK;
	int starts, ret = 0;

	wait_event_idle(a31_modem_wait, atomic_read(&a31_modem_starts));
	while (!ret) {
		ktime_t end = ktime_add_ms(ktime_get(), A31_START_MS);

		starts = atomic_read(&a31_modem_starts);
		while (!ret && ktime_before(ktime_get(), end)) {
			ret = a31_vmodem_check(&last);
			usleep_range(100, 200);
		}
		while (!ret && !wait_event_idle_timeout(a31_modem_wait, atomic_read(&a31_modem_starts) != starts,
							msecs_to_jiffies(A31_SLOW_MS)))
			ret = a31_vmodem_check(&last);
	}
	pr_err("A31 VMODEM: the PMIC does not answer: %d\n", ret);
	return ret;
}

/* The modem driver calls this at the first message of the modem, before it answers. */
void a31_modem_started(void);
void a31_modem_started(void)
{
	atomic_inc(&a31_modem_starts);
	wake_up(&a31_modem_wait);
}
EXPORT_SYMBOL_GPL(a31_modem_started);

static int a31_vmodem_hold(void)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "mediatek,sleep_reg_md");
	struct task_struct *task;
	u32 value;
	int ret;

	a31_spm_md = node ? of_iomap(node, 0) : NULL;
	of_node_put(node);
	ret = regmap_read(a31_pmic, A31_VMODEM_VOSEL, &value);
	if (ret)
		return ret;
	if ((value & A31_VMODEM_MASK) != A31_VMODEM_LK) {
		pr_err("A31 VMODEM: unexpected voltage %#x, not held\n", value);
		return 0;
	}
	task = kthread_run(a31_vmodem_thread, NULL, "a31_vmodem");
	if (IS_ERR(task))
		return PTR_ERR(task);
	sched_set_fifo_low(task);
	return 0;
}

static long a31_smc(unsigned long function, unsigned long a, unsigned long b)
{
	struct arm_smccc_res res;

	arm_smccc_smc(function, a, b, 0, 0, 0, 0, 0, &res);
	return res.a0;
}

static void a31_spm_start(void)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "mediatek,sleep");
	long status;
	u32 running;

	a31_spm = node ? of_iomap(node, 0) : NULL;
	of_node_put(node);
	if (!a31_spm) {
		pr_err("A31 CCCI: no SPM, the modem will not wake up\n");
		return;
	}
	running = readl(a31_spm + A31_SPM_PCM_REG15);
	/* -1 not initialised, 0 not loaded, 1 loaded, 2 loaded and started */
	status = a31_smc(A31_SMC_SPM_FIRMWARE_STATUS, 0, 0);
	pr_info("A31 CCCI: SPM program status %ld, state %#x\n", status, running);
	if (running || status <= 0)
		return;
	a31_smc(A31_SMC_SPM_ARGS, A31_SPM_ARGS_FIRMWARE, spm_program);
	a31_smc(A31_SMC_SPM_VCOREFS, A31_SPM_VCOREFS_LOAD, 0);
	a31_smc(A31_SMC_SPM_VCOREFS, A31_SPM_VCOREFS_START, A31_SPM_FLAGS);
	msleep(20);
	pr_info("A31 CCCI: SPM program %d started, state %#x\n", spm_program, readl(a31_spm + A31_SPM_PCM_REG15));
}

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
	for (i = 0; radio_users && i < ARRAY_SIZE(a31_rails) && !ret; i++) {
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
	if (dump_pmic)
		a31_pmic_dump();
	if (start_spm)
		a31_spm_start();
	return hold_vmodem ? a31_vmodem_hold() : 0;
}
module_init(a31_ccci_compat_init);

/* There is no exit on purpose: the settings must stay while the modem can run. */
MODULE_DESCRIPTION("Functions the MediaTek modem driver expects from other drivers");
MODULE_LICENSE("GPL");
