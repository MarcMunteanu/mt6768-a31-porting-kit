/* SPDX-License-Identifier: GPL-2.0 */
/*
 * The audio clock code tells the idle and suspend drivers of the 4.14 kernel when sound plays, so that they do not
 * stop its clocks. This kernel has no such idle states and does not suspend yet: there is nobody to tell.
 * Real suspend must bring RegisterConditionEnterSuspend() back, or calls and FM would stop with the screen off.
 */
#include <mtk_idle.h>
#include <mtk_spm_resource_req.h>
#include <mtk_spm_sleep.h>

#define spm_resource_req(user, request)			do { } while (0)
#define mtk_idle_notifier_register(block)		do { (void)(block); } while (0)
#define RegisterConditionEnterSuspend(condition)	do { (void)(condition); } while (0)
