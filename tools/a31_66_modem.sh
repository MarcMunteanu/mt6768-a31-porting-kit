#!/usr/bin/env bash
# MT6768 modem interface (gen93, CLDMA and CCIF): build the pinned donor modules. This loads nothing.
# ccci_util reads what LK left in memory, ccmni is the network interface, eccci starts and talks to the modem.
set -euo pipefail
root=$PWD
kernel=$root/source-bundle/kernel-6.6
device=$root/source-bundle/kernel-modules-6.6
drivers=$device/drivers/misc/mediatek
out=$root/reports/a31-modem-loadable
mkdir -p "$out"
grep -qx 'CONFIG_PAGE_POOL=y' "$kernel/.config"
# The donor switches the MT6768 modem with its own clock code (CONFIG_COMMON_CLK_PG_LEGACY). Here a31_conn_power is a
# generic power domain, so the driver uses runtime PM; for gen93 it returns before it enables that, and every
# pm_runtime_get_sync() would fail with -EACCES. Enable it without the extra reference that newer modems take.
platform=$drivers/eccci/fsm/md_sys1_platform.c
python3 - "$platform" <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
old = """	if (md_cd_plat_val_ptr.md_gen == 6293) {
"""
new = old + """		pm_runtime_enable(&dev_ptr->dev);
		dev_pm_syscore_device(&dev_ptr->dev, true);
"""
if new not in text:
    start = text.index("static int md_cd_get_modem_hw_info(")
    at = text.index(old, start)
    assert text.index("skip dummy clk enable for md gen93", at) - at < 200
    text = text[:at] + new + text[at + len(old):]
    open(path, "w").write(text)
PY
grep -A3 'md_gen == 6293) {' "$platform" | grep -q pm_runtime_enable
# LK of the A31 describes the loaded modem in /chosen; this newer driver looks only in the modem's own node. The fields
# are the same, LK's structure only has more entries at the end.
info=$drivers/ccci_util/ccci_util_lib_fo.c
python3 - "$info" <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
old = """	raw_ptr = (unsigned int *)of_get_property(node, "ccci,modem_info_v2",
			NULL);
"""
new = """	if (!of_find_property(node, "ccci,modem_info_v2", NULL)) {
		struct device_node *chosen = of_find_node_by_path("/chosen");
		int size = 0;

		if (of_get_property(chosen, "ccci,modem_info_v2", &size) && size >= (int)sizeof(struct _ccci_lk_info_v2))
			node = chosen;
	}
""" + old
if new not in text:
    assert text.count(old) == 1, "unexpected ccci_util_lib_fo.c"
    open(path, "w").write(text.replace(old, new))
PY
grep -q 'of_find_node_by_path("/chosen")' "$info"
# The dump buffers of 512 KB to 2 MB no longer fit in one piece when the driver loads after the boot: without them the
# registers of a modem that does not start are lost. Nothing needs them to be physically contiguous here (no mrdump).
# The firmware (ATF) of this phone only has the older call for the modem's debug registers, as the 4.14 kernel uses it.
# And the ADC driver gives millivolts only; 4.14 also tells the modem the 12 bit value (1500 mV full range).
python3 - "$drivers" <<'PY'
import sys
from pathlib import Path


def change(name, old, new):
    path = Path(sys.argv[1]) / name
    text = path.read_text()
    if new not in text:
        assert text.count(old) == 1, f"unexpected {name}"
        path.write_text(text.replace(old, new))


change("ccci_util/ccci_private_log.c", "ptr->buffer = kmalloc(node_ptr->init_size,", "ptr->buffer = kvzalloc(node_ptr->init_size,")
change("eccci/fsm/ap_md_reg_dump.c", "arm_smccc_smc(MTK_SIP_KERNEL_CCCI_CONTROL, MD_DBGSYS_REG_DUMP, reg_id,\n\t\tvalue, 0, 0, 0, 0, &res);",
       "arm_smccc_smc(MTK_SIP_KERNEL_CCCI_GET_INFO, reg_id, value,\n\t\t0, 0, 0, 0, 0, &res);")
change("eccci/ccci_auxadc.c", "\tret = iio_read_channel_raw(md_channel, &val);\n",
       "\tret = iio_read_channel_processed(md_channel, &mV);\n\tval = ret < 0 ? 0 : mV * 4096 / 1500;\n")
# Stock does not send the modem whether it runs in a phone or on a test board; the donor reads that from the ADC.
change("eccci/fsm/ccci_fsm.c", "\t\t\t\tadc_val = ccci_get_adc_mV();\n", "\t\t\t\tadc_val = 0;\n")
# The modem lowers the voltage of its core right after this message and then hangs; a31_ccci_compat puts it back.
change("eccci/fsm/ccci_fsm.c", "\t\t\t\ths1_got = 1;\n", "\t\t\t\ths1_got = 1;\n\t\t\t\ta31_modem_started();\n")
change("eccci/fsm/ccci_fsm.c", "struct md_wdt_record md_wdt_rec;\n",
       "struct md_wdt_record md_wdt_rec;\nvoid a31_modem_started(void); /* a31_ccci_compat */\n")
# Samsung's telephony service (CONFIG_MTK_SRIL_SUPPORT in the 4.14 kernel of this phone): its own channels to the modem,
# its device nodes (a31_sril.c), the hang-up when the modem stops, its network interface name, and ttyC0 is not muxd's.
change("eccci/port/port_cfg.c",
       "\t{CCCI_TCHE_TX, CCCI_TCHE_RX, DATA_TCHE_6293, DATA_TCHE_6293, 0xFF, 0xFF,\n"
       "\t\tMD1_NORMAL_HIF, PORT_F_WITH_CHAR_NODE,\n\t\t&char_port_ops, 28, \"ttyC5\",},\n"
       "\t{CCCI_DISP_TX, CCCI_DISP_RX, 1, 1, 0xFF, 0xFF,\n"
       "\t\tMD1_NORMAL_HIF, PORT_F_WITH_CHAR_NODE,\n\t\t&char_port_ops, 29, \"ttyC6\",},\n",
       "".join("\t{%s_TX, %s_RX, %s, 0xFF, 0xFF,\n\t\tMD1_NORMAL_HIF, PORT_F_WITH_CHAR_NODE,\n\t\t&char_port_ops, %d, \"%s\",},\n"
               % (channel, channel, queues, minor, name) for channel, queues, minor, name in (
                   ("CCCI_RIL_IPC0", "1, 1", 28, "ccci_umts_ipc0"), ("CCCI_RIL_IPC1", "1, 1", 29, "ccci_umts_ipc1"),
                   ("CCCI_VT_CTL", "1, 1", 30, "ttyC4"), ("CCCI_TCHE", "DATA_TCHE_6293, DATA_TCHE_6293", 31, "ttyC5"),
                   ("CCCI_DISP", "1, 1", 32, "ttyC6"))))
change("eccci/inc/ccci_core.h", "\tCCCI_MD_DIRC_RX\t\t\t= 200,\n",
       "\tCCCI_RIL_IPC0_RX = 193,\n\tCCCI_RIL_IPC0_TX = 194,\n\tCCCI_RIL_IPC1_RX = 195,\n\tCCCI_RIL_IPC1_TX = 196,\n"
       "\tCCCI_VT_CTL_RX = 197,\n\tCCCI_VT_CTL_TX = 198,\n\n\tCCCI_MD_DIRC_RX\t\t\t= 200,\n")
change("eccci/port/port_t.h", "\tspinlock_t flag_lock;\n", "\tspinlock_t flag_lock;\n\tint md_state_changed; /* a31_sril */\n")
change("eccci/port/port_char.c", "\tunsigned long flags;\n\n\tswitch (state) {\n\tcase GATED:\n",
       """\tunsigned long flags;

	if ((port->rx_ch == CCCI_RIL_IPC0_RX || port->rx_ch == CCCI_RIL_IPC1_RX) &&
	    (state == GATED || state == BOOT_WAITING_FOR_HS2 || state == READY || state == RESET || state == EXCEPTION)) {
		port->md_state_changed = 1;
		wake_up_all(&port->rx_wq);
	}

	switch (state) {
	case GATED:
""")
change("eccci/port/port_proxy.c", "\tif (rx_ch == CCCI_UART2_RX)\n\t\tproxy_set_critical_user(port_proxyp, CRIT_USR_MUXD, 1);\n",
       "\t/* A31: ttyC0 belongs to S-RIL, it does not stop a restart of the modem */\n")
change("eccci/port/port_proxy.c", "#endif\n\n\treturn 0;\n}\n\n/*\n * This API is called by ccci_fsm,\n * and used to dump all",
       "#endif\n\n\treturn a31_sril_init();\n}\n\n/*\n * This API is called by ccci_fsm,\n * and used to dump all")
change("eccci/port/port_proxy.c", "int ccci_port_init(void)\n{\n", "int a31_sril_init(void);\n\nint ccci_port_init(void)\n{\n")
change("eccci/Makefile", "ccci_md_all-$(CCCI_OBJ) += port/port_cfg.o \\\n", "ccci_md_all-$(CCCI_OBJ) += port/a31_sril.o port/port_cfg.o \\\n")
change("ccmni/ccmni.c", "\t.name = \"ccmni\",\n", "\t.name = \"rmnet\", /* S-RIL */\n")
# ccci_mdinit wants one digit for each of five modems. With only one it takes the third (CDMA) modem for present and waits
# for it for ever when the first one restarts (image 62).
change("ccci_util/ccci_util_lib_sys.c", '"[modem en]:%c\\n", md_en);', '"[modem en]:%c-0-0-0-0\\n", md_en);')
change("ccci_util/ccci_util_lib_sys.c", "\t/* Add total size to tail */\n",
       "\tcurr += scnprintf(&buf[curr], 4096 - curr, \"[MTK_SRIL_SUPPORT]:1\\n\");\n\n\t/* Add total size to tail */\n")
# Stock clears these two regions of the shared memory before the first start of a 6293 modem. The donor leaves in them
# whatever the RAM holds. The 6295 table right below in the same file is like stock.
change("eccci/fsm/ap_md_mem.c",
       "\t{SMEM_USER_CCISM_MCU,\t\t160*1024, (720+1)*1024, SMF_NCLR_FIRST, },\n"
       "\t{SMEM_USER_CCISM_MCU_EXP,\t881*1024, (120+1)*1024, SMF_NCLR_FIRST, },\n",
       "\t{SMEM_USER_CCISM_MCU,\t\t160*1024, (720+1)*1024, 0 /* as in 4.14 */, },\n"
       "\t{SMEM_USER_CCISM_MCU_EXP,\t881*1024, (120+1)*1024, 0 /* as in 4.14 */, },\n")
# Stock (ENABLE_MD_SEC_SMEM) tells the firmware about the modem's secure shared memory right before the modem runs. The
# donor dropped that call. Its number (10) is the one of the 4.14 kernel of this phone.
log = '\tCCCI_NORMAL_LOG(0, TAG, "[POWER ON]set MD boot slave\\n");\n'
change("eccci/fsm/md_sys1_platform.c", log, log + """
	if (md_cd_plat_val_ptr.md_gen == 6293) {
		arm_smccc_smc(MTK_SIP_KERNEL_CCCI_CONTROL, 10 /* UPDATE_MD_SEC_SMEM */, 0, 0, 0, 0, 0, 0, &res);
		CCCI_NORMAL_LOG(0, TAG, "[POWER ON]secure shared memory: size=0x%x\\n", (int)res.a0);
	}
""")
PY
cp kernel/a31-6.6/modem/a31_sril.c "$drivers/eccci/port/"
# The device tree has more firmware calls in its copy of this header; it must win over the copy in the kernel.
sip=$device/include/linux/soc/mediatek/mtk_sip_svc.h
grep -q 'define MTK_SIP_KERNEL_CCCI_CONTROL' "$sip"
flags="-include $sip -I$device/include -Wno-error=unused-function"
# Functions of the crash dump and display drivers that this kernel does not have.
compat=$root/reports/a31-ccci-compat
mkdir -p "$compat"
cp kernel/a31-6.6/modem/{Makefile,a31_ccci_compat.c} "$compat/"
make -C "$kernel" ARCH=arm64 LLVM=1 W=1 M="$compat" modules 2>&1 | tee "$out/a31_ccci_compat-build.log"
cp "$compat/a31_ccci_compat.ko" "$out/"
symbols=$compat/Module.symvers
failed=
# rps is the packet steering helper that ccmni calls. A part that fails does not hide the errors of the next ones.
for part in rps ccci_util ccmni eccci; do
  test -s "$drivers/$part/Makefile"
  make -C "$kernel" ARCH=arm64 LLVM=1 -j"$(nproc)" -k M="$drivers/$part" DEVICE_MODULES_PATH="$device" \
    CONFIG_MTK_CCCI_DEVICES=y CONFIG_MTK_ECCCI_DRIVER=m CONFIG_MTK_ECCCI_CLDMA=m CONFIG_MTK_ECCCI_CCIF=m \
    CONFIG_MTK_NET_CCMNI=m CONFIG_MTK_NET_RPS=m KCFLAGS="$flags" KBUILD_EXTRA_SYMBOLS="$symbols" modules 2>&1 | tee "$out/$part-build.log" || failed="$failed $part"
  [ ! -s "$drivers/$part/Module.symvers" ] || symbols="$symbols $drivers/$part/Module.symvers"
  # modpost names only ten missing symbols of each module; list them all.
  find "$drivers/$part" -name '*.mod' | while read -r mod; do
    object=${mod%.mod}.o
    [ -s "$object" ] || continue
    llvm-nm -u "$object" | awk '{print $2}' | sort -u |
      comm -23 - <(cat "$kernel/Module.symvers" $symbols 2> /dev/null | awk '{print $2}' | sort -u) | sed "s#^#$(basename "$mod" .mod): #"
  done > "$out/$part-missing.txt"
  find "$drivers/$part" -name '*.ko' -exec cp -t "$out" {} +
done
for file in "$out"/*.ko; do
  llvm-strip --strip-debug "$file"
  for field in vermagic depends license; do printf '%s: %s\n' "$field" "$(modinfo -F "$field" "$file")"; done > "$file.txt"
  grep -Fq "vermagic: $(cat "$kernel/include/config/kernel.release") " "$file.txt"
done
(cd "$out" && sha256sum ./*.ko > SHA256SUMS)
if [ -n "$failed" ]; then echo "failed:$failed"; exit 1; fi
