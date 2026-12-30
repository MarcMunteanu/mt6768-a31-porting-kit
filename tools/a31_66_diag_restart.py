#!/usr/bin/env python3
"""Add an opt-in timed software restart, so a stalled 6.6 boot leaves its log.

On SM-A315G the firmware follows a watchdog reset with a full power reset, which
clears ramoops. A software restart keeps it: checked with a marker on 4.14.
Without a31_diag_restart.restart_after=SECONDS no timer runs.

It also makes "reboot recovery" work on 6.6. LK reads the target from a small SRAM record that it
describes in /chosen/ram_console. The record layout and the values come from Samsung's 4.14
sec_reboot.c and sec_debug.h; the offset was checked in the 4.14 boot image of the phone.
a31_diag_restart.to_recovery=1 sends every restart to recovery, also a panic or a timed one.
a31_diag_restart.stay_awake=1 keeps the phone out of suspend, from which 6.6 did not come back.
a31_diag_restart.sleep_guard=SECONDS (off by default, at most 25) guards a sleep test: the phone restarts with a report if it is
not awake again in time, and the hardware watchdog stays on during the sleep for a hang that stops the timer too.
The clock also ends each guarded sleep 5 s before the guard, so a quiet phone does not reach the watchdog. stay_awake can be
released and set again at run time.
a31_diag_restart.heartbeat=SECONDS (60 to 600) restarts the phone unless something writes the parameter again in time. Each write
starts the time again; it cannot be turned off. Android writes it only while its services answer (a31_beat.sh), so a phone that
is half alive, as in CT-054, also restarts. The hardware watchdog is the second way out: Android cannot stop it any more, the
kernel feeds it, and it is not fed when the heartbeat is lost and the timer did not restart the phone.
When the phone charges switched off (androidboot.mode=charger from LK) the heartbeat does not start: Magisk loads no overlay there,
so nothing could write it (CT-061). The watchdog, the panic restart and the buttons stay.
"""
import argparse
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import check
else:
    from a31_66_rtc_dedup import check

NAME = "a31_diag_restart"
WATCHDOG = "drivers/watchdog/mtk_wdt.c"
# Pairs of old and new text. Without a stop operation the watchdog core feeds the timer itself after Android closes the device.
WATCHDOG_EDITS = (("""	if (watchdog_active(&mtk_wdt->wdt_dev))
		mtk_wdt_stop(&mtk_wdt->wdt_dev);

	return 0;
""", """	extern unsigned int a31_sleep_guard;

	if (a31_sleep_guard)
		mtk_wdt_ping(&mtk_wdt->wdt_dev);
	else if (watchdog_active(&mtk_wdt->wdt_dev) || watchdog_hw_running(&mtk_wdt->wdt_dev))
		mtk_wdt_stop(&mtk_wdt->wdt_dev);

	return 0;
"""), ("""	if (watchdog_active(&mtk_wdt->wdt_dev)) {
		mtk_wdt_start(&mtk_wdt->wdt_dev);
""", """	if (watchdog_active(&mtk_wdt->wdt_dev) || watchdog_hw_running(&mtk_wdt->wdt_dev)) {
		mtk_wdt_start(&mtk_wdt->wdt_dev);
"""), ("""	.stop		= mtk_wdt_stop,
""", ""), ("""	void __iomem *wdt_base = mtk_wdt->wdt_base;

	iowrite32(WDT_RST_RELOAD, wdt_base + WDT_RST);
""", """	void __iomem *wdt_base = mtk_wdt->wdt_base;
	extern bool a31_beat_lost(void);

	if (a31_beat_lost())
		return 0;
	iowrite32(WDT_RST_RELOAD, wdt_base + WDT_RST);
"""))
RULE = "obj-y += " + NAME + ".o\n"
SOURCE = r'''// SPDX-License-Identifier: GPL-2.0
/* Restart into recovery, and an opt-in timed restart that preserves ramoops. */
#define pr_fmt(fmt) "A31 diag: " fmt

#include <linux/alarmtimer.h>
#include <linux/cpumask.h>
#include <linux/device.h>
#include <linux/hrtimer.h>
#include <linux/init.h>
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/moduleparam.h>
#include <linux/of.h>
#include <linux/pid_namespace.h>
#include <linux/notifier.h>
#include <linux/reboot.h>
#include <linux/rcupdate.h>
#include <linux/sched/debug.h>
#include <linux/string.h>
#include <linux/suspend.h>

static unsigned int restart_after;
module_param(restart_after, uint, 0444);

static bool to_recovery;
module_param(to_recovery, bool, 0444);

static bool stay_awake;
static struct wakeup_source *awake_source;

static int a31_stay_awake_set(const char *val, const struct kernel_param *kp)
{
	int ret = param_set_bool(val, kp);

	/* No source yet while the command line is read. */
	if (ret || !awake_source)
		return ret;
	if (stay_awake)
		__pm_stay_awake(awake_source);
	else
		__pm_relax(awake_source);
	return 0;
}

static const struct kernel_param_ops a31_stay_awake_ops = {
	.set = a31_stay_awake_set,
	.get = param_get_bool,
};
module_param_cb(stay_awake, &a31_stay_awake_ops, &stay_awake, 0644);

/* Also read by mtk_wdt.c. The watchdog resets the phone after 31 s, so the report must come first. */
#define SLEEP_GUARD_MAX		25
/* The clock ends the sleep this long before the guard. */
#define SLEEP_ALARM_MARGIN	5
unsigned int a31_sleep_guard;
module_param_named(sleep_guard, a31_sleep_guard, uint, 0644);

/* Header of the SRAM record shared with LK, in 32-bit words. */
enum { RR_SIG, RR_OFF_LK = 4, RR_OFF_LAST_LK, RR_SIZE_LK, RR_OFF_LINUX = 11 };
#define RR_MAGIC		0x43474244
#define RR_DEFAULT_LINUX	512
/* Offsets in the Linux part. */
#define RR_IS_UPLOAD		0x3ec
#define RR_IS_POWER_RESET	0x3f4
#define RR_RESET_REASON		0x3f8
#define SEC_POWER_RESET		0x12345678
#define SEC_RESET_RECOVERY	0x12345674

static void __iomem *rr_header, *rr_linux;
static u32 linux_off = RR_DEFAULT_LINUX;

static int a31_restart_target(struct notifier_block *nb, unsigned long mode, void *cmd)
{
	if (!rr_linux || !(to_recovery || (cmd && !strcmp(cmd, "recovery"))))
		return NOTIFY_DONE;
	writel(linux_off, rr_header + RR_OFF_LINUX * 4);
	writel(0, rr_linux + RR_IS_UPLOAD);
	writel(SEC_POWER_RESET, rr_linux + RR_IS_POWER_RESET);
	writel(SEC_RESET_RECOVERY, rr_linux + RR_RESET_REASON);
	pr_emerg("next boot is recovery (%#x)\n", readl(rr_linux + RR_RESET_REASON));
	return NOTIFY_DONE;
}

/* Must run before the handlers that reset the phone (PSCI uses 129). */
static struct notifier_block a31_restart_nb = {
	.notifier_call = a31_restart_target,
	.priority = 200,
};

static void __init a31_find_restart_record(void)
{
	/* LK writes these four words in CPU byte order. */
	struct { u32 start, size, type, offset; } sram;
	u32 head[RR_OFF_LINUX + 1], lk_size;
	void __iomem *base;
	const void *prop;
	int len, i;

	prop = of_get_property(of_chosen, "ram_console", &len);
	if (!prop || len != sizeof(sram)) {
		pr_warn("no restart record from LK\n");
		return;
	}
	memcpy(&sram, prop, sizeof(sram));
	/* Type 1 is SRAM. Accept only the record seen on this phone. */
	if (sram.type != 1 || sram.start != 0x10dc00 || sram.size != 0x800) {
		pr_warn("unknown restart record %#x@%#x\n", sram.size, sram.start);
		return;
	}
	base = ioremap(sram.start, sram.size);
	if (!base)
		return;
	for (i = 0; i < ARRAY_SIZE(head); i++)
		head[i] = readl(base + i * 4);
	/* Same rule as Samsung's ram_console_init(). */
	lk_size = head[RR_SIZE_LK];
	if (lk_size && lk_size < sram.size && head[RR_OFF_LK] < sram.size &&
	    head[RR_OFF_LK] + ALIGN(lk_size, 64) == head[RR_OFF_LAST_LK])
		linux_off = head[RR_OFF_LAST_LK] + ALIGN(lk_size, 64);
	pr_info("restart record sig %#x, linux part at %#x (header %#x)\n",
		head[RR_SIG], linux_off, head[RR_OFF_LINUX]);
	if (head[RR_SIG] != RR_MAGIC || linux_off + RR_RESET_REASON + 4 > sram.size) {
		pr_warn("restart record not usable\n");
		iounmap(base);
		return;
	}
	rr_header = base;
	rr_linux = base + linux_off;
	if (register_restart_handler(&a31_restart_nb))
		pr_warn("no restart handler\n");
}

static struct hrtimer restart_timer;

static enum hrtimer_restart a31_diag_expired(struct hrtimer *timer)
{
	pr_emerg("timed restart, system_state=%d, online=%*pbl\n",
		 system_state, cpumask_pr_args(cpu_online_mask));
	/* Show where boot stopped: PID 1 first, then every blocked task. */
	rcu_read_lock();
	if (READ_ONCE(init_pid_ns.child_reaper)) {
		struct task_struct *reaper = READ_ONCE(init_pid_ns.child_reaper);

		if (reaper)
			sched_show_task(reaper);
	}
	rcu_read_unlock();
	show_state_filter(TASK_UNINTERRUPTIBLE);
	pr_emerg("end of report\n");
	emergency_restart();
	return HRTIMER_NORESTART;
}

#define BEAT_MIN	60
#define BEAT_MAX	600
/* The watchdog gets no more food this long after the timer should have restarted the phone. */
#define BEAT_GRACE	30
static unsigned int heartbeat;
static struct hrtimer beat_timer;
static ktime_t beat_deadline;
static bool beat_ready;

static void a31_beat(unsigned int seconds)
{
	WRITE_ONCE(beat_deadline, ktime_add(ktime_get(), ktime_set(seconds, 0)));
	hrtimer_start(&beat_timer, ktime_set(seconds, 0), HRTIMER_MODE_REL_HARD);
}

/* Called by mtk_wdt.c before each feed. */
bool a31_beat_lost(void);
bool a31_beat_lost(void)
{
	ktime_t deadline = READ_ONCE(beat_deadline);

	return deadline && ktime_after(ktime_get(), ktime_add(deadline, ktime_set(BEAT_GRACE, 0)));
}

static enum hrtimer_restart a31_beat_expired(struct hrtimer *timer)
{
	pr_emerg("no heartbeat for %u s\n", heartbeat);
	return a31_diag_expired(timer);
}

static int a31_heartbeat_set(const char *val, const struct kernel_param *kp)
{
	unsigned int seconds;
	int ret = kstrtouint(val, 0, &seconds);

	if (ret)
		return ret;
	if (seconds < BEAT_MIN || seconds > BEAT_MAX)
		return -EINVAL;
	WRITE_ONCE(heartbeat, seconds);
	/* No timer yet while the command line is read. */
	if (READ_ONCE(beat_ready))
		a31_beat(seconds);
	return 0;
}

static const struct kernel_param_ops a31_heartbeat_ops = {
	.set = a31_heartbeat_set,
	.get = param_get_uint,
};
module_param_cb(heartbeat, &a31_heartbeat_ops, &heartbeat, 0644);

/* LK adds this option when the phone starts only to charge. */
static bool __init a31_charger_mode(const char *line)
{
	static const char mode[] = "androidboot.mode=charger";
	const char *at = line;

	while ((at = strstr(at, mode))) {
		const char *end = at + sizeof(mode) - 1;

		if ((at == line || at[-1] == ' ') && (!*end || *end == ' '))
			return true;
		at = end;
	}
	return false;
}

static int __init a31_diag_restart_init(void)
{
	if (!of_machine_is_compatible("samsung,a31"))
		return 0;
	a31_find_restart_record();
	hrtimer_init(&beat_timer, CLOCK_MONOTONIC, HRTIMER_MODE_REL_HARD);
	beat_timer.function = a31_beat_expired;
	WRITE_ONCE(beat_ready, true);
	if (heartbeat && a31_charger_mode(saved_command_line)) {
		pr_info("charger mode, no heartbeat needed\n");
	} else if (heartbeat) {
		a31_beat(heartbeat);
		pr_info("heartbeat needed every %u s\n", heartbeat);
	}
	if (!restart_after)
		return 0;
	if (restart_after > 600) {
		pr_warn("restart delay is too long\n");
		return 0;
	}
	/* Hard interrupt context still runs while an initcall is stuck. */
	hrtimer_init(&restart_timer, CLOCK_MONOTONIC, HRTIMER_MODE_REL_HARD);
	restart_timer.function = a31_diag_expired;
	hrtimer_start(&restart_timer, ktime_set(restart_after, 0),
		      HRTIMER_MODE_REL_HARD);
	pr_info("restart armed for %u s\n", restart_after);
	return 0;
}
early_initcall(a31_diag_restart_init);

static struct hrtimer sleep_timer;
static struct alarm sleep_alarm;

static enum alarmtimer_restart a31_sleep_alarm(struct alarm *alarm, ktime_t now)
{
	return ALARMTIMER_NORESTART;
}

static int a31_sleep_event(struct notifier_block *nb, unsigned long event, void *data)
{
	unsigned int limit = min_t(unsigned int, READ_ONCE(a31_sleep_guard), SLEEP_GUARD_MAX);

	if (event == PM_SUSPEND_PREPARE && limit) {
		pr_info("sleep test, restart in %u s\n", limit);
		hrtimer_start(&sleep_timer, ktime_set(limit, 0), HRTIMER_MODE_REL_HARD);
		/* alarmtimer programs the RTC with the first alarm when the devices stop. */
		if (limit > SLEEP_ALARM_MARGIN)
			alarm_start_relative(&sleep_alarm, ktime_set(limit - SLEEP_ALARM_MARGIN, 0));
	} else if (event == PM_POST_SUSPEND) {
		hrtimer_cancel(&sleep_timer);
		alarm_cancel(&sleep_alarm);
	}
	return NOTIFY_DONE;
}

static struct notifier_block a31_sleep_nb = { .notifier_call = a31_sleep_event };

static int __init a31_sleep_guard_init(void)
{
	if (!of_machine_is_compatible("samsung,a31"))
		return 0;
	hrtimer_init(&sleep_timer, CLOCK_MONOTONIC, HRTIMER_MODE_REL_HARD);
	sleep_timer.function = a31_diag_expired;
	alarm_init(&sleep_alarm, ALARM_BOOTTIME, a31_sleep_alarm);
	return register_pm_notifier(&a31_sleep_nb);
}
late_initcall(a31_sleep_guard_init);

/* The restart timer does not run in suspend either, so the phone would need its buttons. */
static int __init a31_stay_awake_init(void)
{
	struct wakeup_source *source;

	if (!stay_awake || !of_machine_is_compatible("samsung,a31"))
		return 0;
	source = wakeup_source_register(NULL, "a31_stay_awake");
	if (!source) {
		pr_warn("cannot block suspend\n");
		return 0;
	}
	__pm_stay_awake(source);
	awake_source = source;
	pr_info("suspend is blocked\n");
	return 0;
}
late_initcall(a31_stay_awake_init);
'''


def patch(kernel):
    makefile, target = kernel / "kernel/Makefile", kernel / "kernel" / (NAME + ".c")
    text = makefile.read_text()
    check(NAME not in text and not target.exists(), "diagnostic restart already added")
    check("reboot.o" in text and text.endswith("\n"), "unexpected kernel/Makefile")
    watchdog = kernel / WATCHDOG
    code = watchdog.read_text()
    for old, new in WATCHDOG_EDITS:
        check(code.count(old) == 1, "unexpected " + WATCHDOG)
        code = code.replace(old, new)
    watchdog.write_text(code)
    target.write_text(SOURCE)
    makefile.write_text(text + RULE)


def verify(kernel):
    image = (kernel / "arch/arm64/boot/Image").read_bytes()
    check(b"A31 diag: " in image and b"timed restart, system_state" in image, "restart code absent from Image")
    check((NAME + ".restart_after").encode() in image, "restart parameter absent from Image")
    check((NAME + ".stay_awake").encode() in image, "stay awake parameter absent from Image")
    check((NAME + ".sleep_guard").encode() in image, "sleep guard parameter absent from Image")
    check((NAME + ".heartbeat").encode() in image, "heartbeat parameter absent from Image")
    check(b"charger mode, no heartbeat" in image, "charger mode check absent from Image")
    symbols = {line.split()[-1] for line in (kernel / "System.map").read_text().splitlines()}
    check({"a31_diag_expired", "a31_restart_target", "a31_stay_awake_init", "a31_sleep_event",
           "a31_beat_expired", "a31_beat_lost"} <= symbols, "restart handler not linked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "verify"))
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    (patch if args.action == "configure" else verify)(args.kernel)
