set -euo pipefail
N=$1; B0=$2; PREV=$3
cd "$A31_WORK/kit"
P=$A31_IMAGES; C=${COMMIT:-$(git rev-parse HEAD)}; B=../dl$B0/b; W=../wifi/inv$B0
A=$P/$N"_boot_6.6_ANDROID_${NAME:-WIFI}.img"
MODEM=; if [ -n "$WITH_MODEM" ]; then (cd $W/a31-modem-loadable && sha256sum -c --quiet SHA256SUMS && [ "$(cat exit-code.txt)" = 0 ] && echo "modem sums ok") || exit 1; MODEM="--modem-modules"; for m in a31_ccci_compat rps_perf ccci_util_lib ccmni ccci_auxadc ccci_md_all ccci_ccif ccci_cldma; do MODEM="$MODEM $W/a31-modem-loadable/$m.ko"; done; fi
SOUND=; if [ -n "$WITH_SOUND" ]; then (cd $W/a31-sound-loadable && sha256sum -c --quiet SHA256SUMS && [ "$(cat exit-code.txt)" = 0 ] && echo "sound sums ok") || exit 1; SOUND="--sound-modules"; for m in a31_snd_devices mt635x-efuse mt635x-auxadc mtk-afe-external snd-soc-mtk-common mtk-sp-spk-amp snd-soc-mt6358-a31 sma1303 snd-soc-mt6768-afe mt6768-mt6358; do SOUND="$SOUND $W/a31-sound-loadable/$m.ko"; done; fi
(cd $B && sha256sum -c --quiet SHA256SUMS && echo "bundle sums ok")
(cd $W/a31-wifi-loadable && sha256sum -c --quiet SHA256SUMS && [ "$(cat exit-code.txt)" = 0 ] && echo "wifi sums ok")
cmp $W/a31-wmt-loadable/kernel.symvers $B/Module.symvers && echo "modules and kernel are from the same build"
python tools/a31_66_android_ramdisk.py ../andr/gold/boot.img ../andr/donor$N.img --wifi-modules $W/a31-wmt-loadable/{connadp,btif_drv,mtk_disp_notify,wmt_drv}.ko $W/a31-wifi-loadable/{a31_conn_power,wmt_chrdev_wifi,wlan_drv_gen4m_6768}.ko $MODEM $SOUND
python tools/a31_66_donor_boot.py --kind boot --restart-after 600 --donor ../andr/donor$N.img --bundle $B --commit $C --out $A --report ../r$N.json | grep -E "cmdline|output"
python -I - $A $P/$PREV $B/Image tools <<'P'
import sys,struct,gzip
sys.path.insert(0,sys.argv[4]);from a31_66_android_ramdisk import entries,unsafe_lines
def parts(f):
    b=open(f,'rb').read();ks,_,rs=struct.unpack_from('<3I',b,8);u=lambda n:(n+2047)//2048*2048;r=2048+u(ks);t=r+u(rs)
    ds=struct.unpack_from('<I',b,1648)[0];return dict(cmd=b[64:576].rstrip(b'\0')+b[608:1632].rstrip(b'\0'),k=gzip.decompress(b[2048:2048+ks]),rd=gzip.decompress(b[r:r+rs]),dt=b[t:t+ds],os=struct.unpack_from('<I',b,44)[0],ln=len(b))
n,o=map(parts,sys.argv[1:3]);img=open(sys.argv[3],'rb').read()
print('kernel is bundle',n['k']==img,'| vs 36: cmdline',set(n['cmd'].split())^set(o['cmd'].split()),'dtb',n['dt']==o['dt'],'os',n['os']==o['os'],'len',n['ln'])
N={a:(f[1:4],c) for f,a,c in entries(n['rd'])};O={a:(f[1:4],c) for f,a,c in entries(o['rd'])}
print('ramdisk differences',[k for k in N if N.get(k)!=O.get(k)],[k for k in O if k not in N],'unsafe',unsafe_lines(n['rd']))
print('modules',[(k.decode(),len(v[1])) for k,v in N.items() if k.endswith(b'.ko')]);open('../kNEW.dtb','wb').write(n['dt']);open('../kOLD.dtb','wb').write(o['dt'])
print('options',all(x in n['cmd'].split() for x in (b'mmc_block.a31_readonly=1',b'a31_diag_restart.to_recovery=1',b'a31_diag_restart.restart_after=600',b'panic=3',b'zram.num_devices=2',b'a31_disp_mgr.enable=1',b'selinux.a31_one_bpf_label=1',b'a31_diag_restart.stay_awake=1')))
P
grep -E " (mobicore_probe|tee_scheduler|a31_restart_target|a31_diag_expired|mmc_a31_readonly|a31_display_probe|a31_touch_probe|a31_battery_probe|a31_keypad_probe|a31_cpufreq_probe|a31_cpufreq_target|a31_cpu_temp_read|mtk_pmic_keys_probe|a31_stay_awake_init|a31_gpu_power_probe|kbase_platform_device_probe|a31_one_bpf_label|a31_ion_ioctl|a31_ged_ioctl|a31_mgr_ioctl|a31_fb_ioctl|mtk_musb_probe|cfg80211_init|rfkill_init)$" $B/System.map
(cd $P && grep -v " \*${N}_" SHA256SUMS.txt > s.tmp; sha256sum -b ${N}_*.img >> s.tmp; sort -k2 s.tmp > SHA256SUMS.txt; rm s.tmp; sha256sum -c --quiet SHA256SUMS.txt && echo "folder sums ok"; sha256sum ${N}_*.img)
cd ..; python -I - <<'P'
for n in 'OLD','NEW':
    d=open('k%s.dtb'%n,'rb').read();open('kk%s.dtb'%n,'wb').write(d[d.index(bytes.fromhex('d00dfeed')):])
P
python dtall.py kkOLD.dtb kkNEW.dtb 2>&1 | cut -c1-260
