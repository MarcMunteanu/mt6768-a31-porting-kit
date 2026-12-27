# CT-053 - Android restarted when Wi-Fi connected

Status: cause found; the first fix (image 69) did not load. The second one is in the kernel (image 70): the refusals are gone at start, **joining Wi-Fi is still to be tested**.

## Test by the owner, image 68, SM-A315G
- The owner joined a Wi-Fi network in the setup wizard. The connection came up and received traffic: first association on 6.6.
- Android restarted right after that and again at each automatic connection. The kernel did not restart.

## Cause
`com.android.networkstack.process` opens `map_netd_configuration_map` when a network is validated. SELinux refused it (EACCES), the process
stopped, and system_server stops when it loses the network stack. Excerpt: `../evidence/CT-053-wifi-network-stack.txt`.

This comes from our own option `selinux.a31_one_bpf_label=1` (CT-039). It gives all BPF files the label `fs_bpf`. The policy of the ROM lets
`network_stack` read and write `fs_bpf_net_shared`, `fs_bpf_netd_shared`, `fs_bpf_netd_readonly`, `fs_bpf_net_private` and `fs_bpf_tethering`,
but not `fs_bpf`.

## Fix
`tools/a31_66_android_ramdisk.py` adds one rule in memory at `post-fs-data`:

    allow network_stack fs_bpf file { read write getattr }

Effect on security: `network_stack` can now also use the BPF files that belong to other programs, because they all share one label. It is the
only domain that changes, nothing becomes permissive, and the policy files on the phone stay as they are.

## Image 69 (script 49f5295, kernel 6eca83a)
9b20cc341759fc3d0cbbf5da48b058ff3a18b67cfe1dd3a45f480ebae087f875. Only the script in the ramdisk differs from image 68. 17 partitions equal.

## Seen after the restart of Android, not fixed
The audio service stops with a null pointer in `adev_set_parameters`, and the thermal service with SIGABRT, when system_server dies.

## Image 69: the rule was not loaded
`magiskpolicy: inaccessible or not found`: Magisk keeps this tool in `/data/adb`, and the test `/data` is empty at every start. The refusals
were the same as before. Android starts normally, but Wi-Fi would restart it again. The rule is removed.

## Second fix (f78c25a), in the kernel
`libservice-connectivity.so` checks only paths in `/sys/fs/bpf/net_shared`. `selinux.a31_one_bpf_label=1` now changes the label only there.
`netd_shared` (with the configuration map), `tethering` and the others keep the label of the policy, which already gives them to
`network_stack`. This opens less than before.

## Image 70 (f78c25a, run 52144923111, 589e7f32f9cf35565da798a84d3488363482b0001840cbfa0a6b70468f7c33c1)
17 partitions equal. Android reached the setup wizard. In the log of the first 5 minutes no program was refused a BPF file (image 69: 8
refusals for `network_stack`), and system_server started once. Wi-Fi was off; the owner joins the network next.
