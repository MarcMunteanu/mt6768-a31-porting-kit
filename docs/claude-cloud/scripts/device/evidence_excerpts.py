import re,glob,os
D='A31_IMAGES/logs_prueba%s/'; O='kit/docs/claude-cloud/evidence/'
S=[('CT-040-boot-completed',28,r'SurfaceFlinger: Boot is finished|bootanim.exit = 1|kcmdlinectrl|zram'),
('CT-041-desktop',29,r'Boot is finished|bootanim.exit = 1|zram|Adding .*swap'),
('CT-042-buttons',30,r'KEY_(POWER|VOLUMEUP|VOLUMEDOWN)|a31-keypad|mtk-pmic-keys|stay_awake|Boot is finished'),
('CT-045-cpu-frequency',33,r'a31-cpufreq|a31_cpufreq|cpufreq:|Boot is finished'),
('CT-046-compressed-data',34,r'zram1|zram: |Boot is finished'),
('CT-047-no-modem-retries',36,r'Boot is finished|is not responding|a31_nm|mount.*manifest'),
('CT-048-wifi',40,r'a31-conn|a31_conn_power|wlan0: |wmt_drv.*(probe|ok)|consys.*(id|ver)|Boot is finished'),
('CT-049-modem',61,r'a31_ccci|VMODEM|vmodem|md_state|HS[12]|modem.*ready|MD_STATE'),
('CT-050-sound',60,r'a31_snd|sma1303|mt6358-sound|snd_soc|asoc|ALSA device|Boot is finished'),
('CT-051-telephony',63,r'a31_sril|\[modem en\]|HS[12]|BOOT_WAITING_FOR_HS|Boot is finished'),
('CT-052-sleep',64,r'A31 sleep test|PM: suspend (entry|exit|debug)|suspend_stats|A31 diag|pm_system_irq_wakeup'),
('CT-052-real-sleep',65,r'A31 sleep test|PM: suspend (entry|exit|debug)|suspend_stats|A31 diag|pm_system_irq_wakeup|alarmtimer.*(fail|returns)|Freezing.*completed')]
def clean(l):
    l=re.sub(r'(?i)([0-9a-f]{2}[:-]){5}[0-9a-f]{2}','<mac>',l); l=re.sub(r'(?<!\d)\d{14,16}(?!\d)','<id>',l)
    return re.sub(r'\bR[0-9A-Z]{10}\b','<serial>',l)
for name,n,p in S:
    d=D%n; out=[]; seen=set()
    for f in ['console.txt','dmesg.txt','test.txt.d4','test.txt.d3','keys.txt','test.txt']+sorted(os.path.basename(x) for x in glob.glob(d+'test.txt.d*'))+sorted(os.path.basename(x) for x in glob.glob(d+'logcat*.txt')):
        if not os.path.exists(d+f): continue
        c=0
        for l in open(d+f,errors='replace'):
            if re.search(p,l) and not re.search(r'(?i)imei|ssid|serialno|iccid|imsi|cellid|SystemUIApplication|init ?: |exec \d+|avc:|\+ |kcmdlinectrl|KEYSTRING',l):
                k=re.sub(r'[\d.:\[\] -]+','#',l)[:70]
                if k in seen and name[:6]!='CT-052': continue
                if l in seen: continue
                seen|={k,l}; out.append(clean(l.rstrip()[:200])); c+=1
                if c>=22: break
        if name[:6]=='CT-052' and out and f.startswith('test'): break
    open(O+name+'.txt','w',encoding='utf-8',newline='\n').write(f'{name[:6]} image {n}, SM-A315G, sanitized excerpt of the device logs. Boot SHA-256 and build: image-manifest.json\n\n'+'\n'.join(out[:45])+'\n')
    print('==',name,len(out)); print('\n'.join(x[:165] for x in out[:6]))
