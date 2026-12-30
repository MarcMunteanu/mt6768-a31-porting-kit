/* SPDX-License-Identifier: GPL-2.0 */
/* Platform settings that kbase reads. The clock is fixed in a31_gpu_power.c. */
#ifndef _KBASE_CONFIG_A31_H_
#define _KBASE_CONFIG_A31_H_

#define GPU_FREQ_KHZ_MAX 716000
#define GPU_FREQ_KHZ_MIN 716000
#define CPU_SPEED_FUNC (NULL)
#define GPU_SPEED_FUNC (NULL)
#define POWER_MANAGEMENT_CALLBACKS (&a31_pm_callbacks)
#define PLATFORM_FUNCS (NULL)

extern struct kbase_pm_callback_conf a31_pm_callbacks;

#endif
