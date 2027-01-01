# CT-080 - Image 83: the energy-aware choice is not the cause

- Image 83 was written to boot (read back twice, other 17 partitions unchanged) and starts; 97 GB, 22 sensors.
- Four combinations of sched_energy_aware 0/1 and sched_util_clamp_min_rt_default 0/1024, three rounds each, order alternated: no gain. Lost time (median) quick settings 385 to 411 ms, notifications 186 to 213 ms.
- A trace with sched_energy_aware=0 shows the same: the render thread wakes on a small CPU 158 times while both large CPUs are idle (161 with 1). So the cause given as likely in CT-079 is wrong.
- a31_cpufreq registers no energy model, which explains why that setting changes nothing.
- The cpu_capacity values (420 and 1024) and the clusters (0-5, 6-7) are right in sysfs. Open: whether the scheduler's domains know about the different capacities.

Image 84 (built, not installed) `ab7ec9584527d9413190fe5aae38c9f1ccdfd565c2f912aacc6acfde19909f88` replaces the two switches by `debug.a31.cores`:
"info" reads the scheduler's domains; "draw" and "split" force the render thread to the large CPUs, to measure how much can be gained at all. Nothing changes at the start.
