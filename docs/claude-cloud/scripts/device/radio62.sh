# Load the modem by hand after the boot. $1 = output file
export MSYS_NO_PATHCONV=1; O=$1
a(){ timeout "$1" adb shell "$2" 2>&1 | tr -d '\r'; }
# Night: no sounds. Every setting is repeated until Android accepts it.
quiet() { a 20 'settings put global charging_sounds_enabled 0; settings put secure charging_sounds_enabled 0; settings put system sound_effects_enabled 0; settings put system lockscreen_sounds_enabled 0; cmd audio set-ringer-mode SILENT; for s in 1 2 3 4 5 8 9 10 11; do cmd media_session volume --stream $s --set 0; done' > /dev/null; }
t=$SECONDS; while [ $((SECONDS-t)) -lt 420 ]; do [ "$(a 8 'getprop sys.boot_completed')" = 1 ] && break; quiet; sleep 4; done; quiet; quiet
L() { a 10 'setprop debug.a31.wifi 3'; sleep 3; a 20 'cat /data/local/tmp/a31_dmesg.txt' > "$1"; wc -l "$1"; }
M='grep -cE "^(ccci|ccmni|rps)" /proc/modules; ls /dev/ccci* /dev/ttyC* 2>/dev/null | wc -l; ls /sys/class/net | grep -c ccmni; mount | grep "tmpfs on /mnt/vendor"; getprop | grep -iE "vendor.mtk.md|md1.status|nvram|init.svc.*(ccci|mdinit|mdl|ril)"'
{ echo "boot_completed +$((SECONDS-t))s"; sleep 40
echo "== radio"
for n in 1 2 3 4 5; do echo "-- $n"; a 15 'cat /proc/uptime; ls -lZ /dev/umts* 2>&1; cat /proc/simslot_count; ls /sys/class/net | grep -c rmnet; getprop | grep -E "gsm\.(sim|operator\.(isroaming|iso)|network|version.baseband|current)|init.svc.*(ccci|muxd|rild?|cass|SMD|mdinit|nvram)|vendor.mtk.md|md1.status"; dumpsys telephony.registry | grep -oE "mServiceState=\{mVoiceRegState=[^,]*, mDataRegState=[^,]*|mSimState=[^ ]*|mSignalStrength=.{0,60}" | head -8'; L "$O.r$n" ; sleep 25; done
a 10 'setprop debug.a31.modem 3'; sleep 12; a 20 'cat /data/local/tmp/a31_ccci_dump.txt' > "$O.dump"; a 20 'cat /data/local/tmp/a31_ccci_log.txt' > "$O.log"
a 40 "logcat -d -b all -v time | grep -iE 'ccci|mdinit|nvram|modem|ril|radio|muxd' | tail -6000" > "$O.logcat"; a 25 'dumpsys phone | head -300' > "$O.phone"; timeout 15 adb exec-out screencap -p > "$O.end.png"; L "$O.last"; } > "$1" 2>&1
