/* SPDX-License-Identifier: GPL-2.0 */
/* Replaces the MediaTek hooks of the stock tree. */
#ifndef _A31_PLATFORM_COMMON_H_
#define _A31_PLATFORM_COMMON_H_

struct platform_device;

int a31_mali_power_check(struct platform_device *pdev);

#endif
