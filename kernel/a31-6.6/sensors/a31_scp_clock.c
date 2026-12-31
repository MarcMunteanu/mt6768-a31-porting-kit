// SPDX-License-Identifier: GPL-2.0
/*
 * Clock of the A31's sensor processor (SCP), in place of MediaTek's scp_dvfs.c.
 *
 * That file also changes voltages: vcore and vsram in the PMIC, and requests to the SPM and the firmware. Voltages of
 * this port are not reviewed, and the sensors do not need them: Samsung's sensor hub never asks for a faster SCP. This
 * file only keeps the clock of the SCP running on the 26 MHz crystal, as 4.14 does while the SCP starts. The SCP then
 * runs from its own oscillator at the speed of its firmware, and nobody here asks it to change that speed.
 */
#include <linux/clk.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_clk.h>
#include "scp_ipi.h"
#include "scp_helper.h"
#include "scp_dvfs.h"

static struct clk *a31_scp_mux;
static struct clk *a31_scp_26m;

/* The mux stays on from scp_dvfs_init(), so there is nothing to turn off. Speeds above 26 MHz would need a voltage. */
int scp_pll_ctrl_set(unsigned int pll_ctrl_flag, unsigned int pll_sel)
{
	if (pll_ctrl_flag != PLL_ENABLE)
		return 0;
	if (pll_sel != CLK_26M) {
		pr_warn_once("[SCP] A31: clock request %u refused\n", pll_sel);
		return -EPERM;
	}
	return clk_set_parent(a31_scp_mux, a31_scp_26m);
}

static void a31_scp_pll_request(int id, void *data, unsigned int len)
{
	unsigned int *request = data;

	if (len >= 2 * sizeof(*request))
		scp_pll_ctrl_set(request[0], request[1]);
}

/* The speed that the SCP has is always the wanted one. The callers hold the SCP awake. */
uint32_t scp_get_freq(void)
{
	return readl(CURRENT_FREQ_REG);
}

int scp_request_freq(void)
{
	return 0;
}

/* Sleep of the whole chip is off in this port, so 26 MHz and the bus stay on without a request to the SPM. */
void scp_resource_req_ext(unsigned int req_type)
{
}

void scp_register_print_ipi_id_cb(void (*scp_callback)(void))
{
}

void wait_scp_dvfs_init_done(void)
{
}

/* Without this clock a read of the SCP's memory stops the bus, so the caller must not go on after an error. */
int __init scp_dvfs_init(void)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "mediatek,scp_dvfs");
	int ret;

	if (!node)
		return -ENODEV;
	a31_scp_mux = of_clk_get_by_name(node, "clk_mux");
	a31_scp_26m = of_clk_get_by_name(node, "clk_pll_0");
	of_node_put(node);
	if (IS_ERR(a31_scp_mux) || IS_ERR(a31_scp_26m)) {
		ret = IS_ERR(a31_scp_mux) ? PTR_ERR(a31_scp_mux) : PTR_ERR(a31_scp_26m);
		goto put;
	}
	ret = clk_prepare_enable(a31_scp_mux);
	if (ret)
		goto put;
	ret = scp_pll_ctrl_set(PLL_ENABLE, CLK_26M);
	if (ret) {
		clk_disable_unprepare(a31_scp_mux);
		goto put;
	}
	scp_ipi_registration(IPI_SCP_PLL_CTRL, a31_scp_pll_request, "IPI_SCP_PLL_CTRL");
	pr_info("[SCP] A31: clock on, %lu Hz\n", clk_get_rate(a31_scp_mux));
	return 0;
put:
	if (!IS_ERR(a31_scp_mux))
		clk_put(a31_scp_mux);
	if (!IS_ERR(a31_scp_26m))
		clk_put(a31_scp_26m);
	return ret;
}

void __exit scp_dvfs_exit(void)
{
	scp_ipi_unregistration(IPI_SCP_PLL_CTRL);
	clk_disable_unprepare(a31_scp_mux);
	clk_put(a31_scp_26m);
	clk_put(a31_scp_mux);
}
