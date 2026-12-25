#!/usr/bin/env python3
"""Add an opt-in timed software restart, so a stalled 6.6 boot leaves its log.

On SM-A315G the firmware follows a watchdog reset with a full power reset, which
clears ramoops. A software restart keeps it: checked with a marker on 4.14.
Without a31_diag_restart.restart_after=SECONDS the added code does nothing.
"""
import argparse
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import check
else:
    from a31_66_rtc_dedup import check

NAME = "a31_diag_restart"
RULE = "obj-y += " + NAME + ".o\n"
SOURCE = r'''// SPDX-License-Identifier: GPL-2.0
/* Opt-in restart that preserves ramoops when an A31 boot stalls. */
#define pr_fmt(fmt) "A31 diag: " fmt

#include <linux/cpumask.h>
#include <linux/hrtimer.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/moduleparam.h>
#include <linux/of.h>
#include <linux/pid_namespace.h>
#include <linux/reboot.h>
#include <linux/rcupdate.h>
#include <linux/sched/debug.h>

static unsigned int restart_after;
module_param(restart_after, uint, 0444);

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

static int __init a31_diag_restart_init(void)
{
	if (!restart_after || !of_machine_is_compatible("samsung,a31"))
		return 0;
	if (restart_after > 17) {
		pr_warn("restart delay exceeds diagnostic watchdog window\n");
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
'''


def patch(kernel):
    makefile, target = kernel / "kernel/Makefile", kernel / "kernel" / (NAME + ".c")
    text = makefile.read_text()
    check(NAME not in text and not target.exists(), "diagnostic restart already added")
    check("reboot.o" in text and text.endswith("\n"), "unexpected kernel/Makefile")
    target.write_text(SOURCE)
    makefile.write_text(text + RULE)


def verify(kernel):
    image = (kernel / "arch/arm64/boot/Image").read_bytes()
    check(b"A31 diag: " in image and b"timed restart, system_state" in image, "restart code absent from Image")
    check((NAME + ".restart_after").encode() in image, "restart parameter absent from Image")
    symbols = {line.split()[-1] for line in (kernel / "System.map").read_text().splitlines()}
    check("a31_diag_expired" in symbols, "restart handler not linked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "verify"))
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    (patch if args.action == "configure" else verify)(args.kernel)
