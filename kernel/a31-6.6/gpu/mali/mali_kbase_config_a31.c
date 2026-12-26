// SPDX-License-Identifier: GPL-2.0
/* Connects kbase to the GPU supply driver of the Galaxy A31. */
#include <mali_kbase.h>
#include <mali_kbase_defs.h>
#include <mali_kbase_config.h>
#include "mali_kbase_config_platform.h"
#include "platform/mtk_platform_common.h"
#include "../a31_gpu.h"

static int a31_power_on(struct kbase_device *kbdev)
{
	int ret = a31_gpu_power_on();

	/*
	 * kbase cannot handle a failure here: it would read the registers of a GPU without
	 * power, which hangs the bus and loses the log.
	 */
	if (ret < 0)
		panic("A31 GPU: no power (%d)", ret);
	return ret;
}

static void a31_power_off(struct kbase_device *kbdev)
{
	a31_gpu_power_off();
}

/*
 * No suspend and resume callbacks: kbase then uses the two above, which also tell it when
 * the GPU lost its state.
 */
struct kbase_pm_callback_conf a31_pm_callbacks = {
	.power_on_callback = a31_power_on,
	.power_off_callback = a31_power_off,
};

static struct kbase_platform_config a31_platform_config;

struct kbase_platform_config *kbase_get_platform_config(void)
{
	return &a31_platform_config;
}

int kbase_platform_early_init(void)
{
	return 0;
}

/* Test the supplies once while the probe can still fail in a clean way. */
int a31_mali_power_check(struct platform_device *pdev)
{
	int ret = a31_gpu_power_get(&pdev->dev);

	if (ret)
		return ret;
	ret = a31_gpu_power_on();
	if (ret < 0)
		return dev_err_probe(&pdev->dev, ret, "the GPU has no power\n");
	a31_gpu_power_off();
	return 0;
}
