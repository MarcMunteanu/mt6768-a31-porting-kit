# Sleep in three steps, look at the phone after each. $1 = output file
export MSYS_NO_PATHCONV=1; O=$1
a(){ timeout "$1" adb shell "$2" 2>&1 | tr -d '\r'; }
quiet() { a 20 'settings put global charging_sounds_enabled 0; settings put secure charging_sounds_enabled 0; settings put system sound_effects_enabled 0; settings put system lockscreen_sounds_enabled 0; cmd audio set-ringer-mode SILENT; for s in 1 2 3 4 5 8 9 10 11; do cmd media_session volume --stream $s --set 0; done' > /dev/null; }
t=$SECONDS; while [ $((SECONDS-t)) -lt 420 ]; do [ "$(a 8 'getprop sys.boot_completed')" = 1 ] && break; quiet; sleep 4; done; quiet; quiet
L() { a 10 'setprop debug.a31.wifi 3'; sleep 3; a 20 'cat /data/local/tmp/a31_dmesg.txt' > "$1"; wc -l "$1"; }
H='cat /proc/uptime; getprop vendor.mtk.md1.status; cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/status; dumpsys power | grep -E "mWakefulness=|Display Power"; dumpsys wifi | grep -m1 "Wi-Fi is"; grep -E "ist40|mt6358-irq|s2mu106|11230000|mmc" /proc/interrupts'
{ echo "boot_completed +$((SECONDS-t))s"; sleep 25; echo "== before"; a 25 "$H"; L "$O.d0"
a 10 'cat /sys/class/rtc/rtc0/time /sys/class/rtc/rtc0/name; ls /sys/devices/system/cpu/cpu0/cpuidle; cat /sys/devices/system/cpu/cpu0/cpuidle/state*/name'
for n in 5 5; do i=$((i+1)); echo "== run $i, step $n"; a 10 "setprop debug.a31.sleep $n"; sleep 40
 k=0; until [ "$(a 6 'getprop debug.a31.sleep')" = 0 ] || [ $k -ge 45 ]; do k=$((k+1)); sleep 3; done; echo "back after about $((40+3*k)) s"
 L "$O.d$i"; grep -E "A31 sleep test|A31 diag|suspend |Timekeeping|suspend_stats|rtc|wakeup" "$O.d$i" | grep -vE "init: | [EWI]/" | cut -c1-180 | tail -22; a 25 "$H" | head -6
 [ "$(a 6 'getprop debug.a31.sleep')" = 0 ] || { echo "STOP: run $i did not end"; break; }
done
timeout 15 adb exec-out screencap -p > "$O.end.png"; ls -l "$O.end.png"; } > "$1" 2>&1
