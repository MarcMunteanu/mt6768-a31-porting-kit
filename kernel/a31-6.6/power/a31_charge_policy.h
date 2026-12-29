/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Decides if the Galaxy A31 battery may charge. No kernel calls, so the tests can compile it.
 *
 * Every limit is equal to or stricter than the stock SM-A315 device tree: float voltage 4380 mV,
 * charge current 1050 mA from 5 to 15 C, reduced charging above 42 C, restart at 98 %.
 */
#ifndef A31_CHARGE_POLICY_H
#define A31_CHARGE_POLICY_H

#define A31_TEMP_MIN		50	/* 0.1 C */
#define A31_TEMP_MAX		420
#define A31_TEMP_MARGIN		20	/* needed before a stopped charge starts again */
#define A31_FLOAT_MAX_MV	4380
#define A31_BATTERY_MIN_MV	3000
#define A31_CURRENT_MAX_MA	1000
#define A31_RESTART_LEVEL	97
#define A31_LEVEL_MARGIN	2	/* a chosen level limit allows charging again below this */

struct a31_charge_state {
	int charging;		/* the charger is in charge mode now */
	int watchdog;		/* the charger stops by itself if the kernel stops */
	int present;
	int fault;		/* a fault other than the watchdog, kept until the cable is removed */
	int done;
	int level;		/* % */
	int max_level;		/* chosen limit in %, 100 is no limit */
	int temp;		/* 0.1 C */
	int battery_mv;
	int float_mv;		/* limits that are set in the charger */
	int current_ma;
};

/* Returns NULL if charging is allowed, or the reason to stop. */
static inline const char *a31_charge_blocked(const struct a31_charge_state *s)
{
	int margin = s->charging ? 0 : A31_TEMP_MARGIN;

	if (!s->watchdog)
		return "watchdog off";
	if (!s->present)
		return "no battery";
	if (s->fault)
		return "charger fault";
	if (s->float_mv > A31_FLOAT_MAX_MV)
		return "voltage limit too high";
	if (s->current_ma > A31_CURRENT_MAX_MA)
		return "current limit too high";
	if (s->battery_mv < A31_BATTERY_MIN_MV || s->battery_mv > A31_FLOAT_MAX_MV)
		return "battery voltage";
	if (s->temp < A31_TEMP_MIN + margin)
		return "too cold";
	if (s->temp > A31_TEMP_MAX - margin)
		return "too hot";
	if (s->done || (!s->charging && s->level > A31_RESTART_LEVEL))
		return "full";
	if (s->max_level < 100 && s->level >= s->max_level - (s->charging ? 0 : A31_LEVEL_MARGIN))
		return "level limit";
	return NULL;
}

#endif
