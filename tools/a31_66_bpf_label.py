#!/usr/bin/env python3
"""Give /sys/fs/bpf/net_shared the label of the BPF file system itself, as the installed Android expects.

  configure KERNEL | verify KERNEL

Newer kernels take a label for each path from the policy. The network module of the installed Android was made
for 4.14, which has one label; it checks only net_shared and stops system_server when it finds another label there.
All other paths keep the label of the policy: with one label for all (images 28 to 69) the policy refused
netd_shared to network_stack, and Android restarted when Wi-Fi connected.
Off by default: selinux.a31_one_bpf_label=1 turns it on. Android made for newer kernels must not get it.
"""
import re
import sys
from pathlib import Path

SOURCE = "security/selinux/hooks.c"
OPTION = "selinux.a31_one_bpf_label"
EDITS = [
    ("static int selinux_set_mnt_opts(struct super_block *sb,\n",
     "static bool a31_one_bpf_label __ro_after_init;\n"
     "module_param(a31_one_bpf_label, bool, 0444);\n\n"
     "static int selinux_set_mnt_opts(struct super_block *sb,\n"),
    ("		rc = security_genfs_sid(sb->s_type->name,\n",
     "		if (a31_one_bpf_label && !strcmp(sb->s_type->name, \"bpf\") &&\n"
     "		    (!strcmp(path, \"/net_shared\") || strstarts(path, \"/net_shared/\")))\n"
     "			path[1] = '\\0';\n"
     "		rc = security_genfs_sid(sb->s_type->name,\n"),
    ("#include <linux/init.h>\n", "#include <linux/init.h>\n#include <linux/moduleparam.h>\n"),
]


def port(text):
    if "a31_one_bpf_label" in text:
        raise ValueError("the SELinux option is already in the source")
    for old, new in EDITS:
        if text.count(old) != 1:
            raise ValueError("unexpected SELinux source: " + old.strip())
        text = text.replace(old, new)
    return text


def configure(kernel):
    path = kernel / SOURCE
    path.write_text(port(path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")


def verify(kernel):
    symbols = (kernel / "System.map").read_text()
    if len(re.findall(r" \w a31_one_bpf_label$", symbols, re.M)) != 1:
        raise ValueError("the SELinux option is not linked")
    if OPTION.encode() + b"\0" not in (kernel / "arch/arm64/boot/Image").read_bytes():
        raise ValueError("the SELinux option has another name")
    print("The option for one BPF label is in the Image")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("configure", "verify"):
        sys.exit(__doc__)
    {"configure": configure, "verify": verify}[sys.argv[1]](Path(sys.argv[2]))
