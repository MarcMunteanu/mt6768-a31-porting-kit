// SPDX-License-Identifier: GPL-2.0
/*
 * Four functions that the MediaTek modem driver calls in drivers this kernel does not have:
 * - the crash dump (mrdump) and the interrupt dump only help to analyse a crash of the modem
 * - the display would move its MIPI or oscillator clock when the modem reports interference; this display driver
 *   cannot do that, so the request is only logged and the reception may suffer on some bands
 */
#include <linux/module.h>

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

MODULE_DESCRIPTION("Functions the MediaTek modem driver expects from other drivers");
MODULE_LICENSE("GPL");
