/* SPDX-License-Identifier: GPL-2.0 */
#ifndef A31_CPUFREQ_H
#define A31_CPUFREQ_H

#include <linux/types.h>

struct device;

/* The word of the efuse copy that LK leaves in /chosen, or an error. */
int a31_devinfo(unsigned int index, u32 *value);

int a31_cpu_temp_init(struct device *dev, void __iomem *therm, void __iomem *auxadc,
		      void __iomem *infra, void __iomem *apmixed);
/* Hottest CPU sensor in millidegrees, or an error when a sensor gives no valid value. */
int a31_cpu_temp_read(int *millidegrees);

#endif
