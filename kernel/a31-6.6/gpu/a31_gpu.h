/* SPDX-License-Identifier: GPL-2.0 */
/* Power supply of the Mali-G52 of the Galaxy A31. */
#ifndef _A31_GPU_H_
#define _A31_GPU_H_

struct device;

int a31_gpu_power_get(struct device *user);
int a31_gpu_power_on(void);
void a31_gpu_power_off(void);

#endif
