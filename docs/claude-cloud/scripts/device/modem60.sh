# Load the modem by hand after the boot. $1 = output file
export MSYS_NO_PATHCONV=1; O=$1
a(){ timeout "$1" adb shell "$2" 2>&1 | tr -d '\r'; }
# Night: no sounds. Every setting is repeated until Android accepts it.
quiet() { a 20 'settings put global charging_sounds_enabled 0; settings put secure charging_sounds_enabled 0; settings put system sound_effects_enabled 0; settings put system lockscreen_sounds_enabled 0; cmd audio set-ringer-mode SILENT; for s in 1 2 3 4 5 8 9 10 11; do cmd media_session volume --stream $s --set 0; done' > /dev/null; }
t=$SECONDS; while [ $((SECONDS-t)) -lt 420 ]; do [ "$(a 8 'getprop sys.boot_completed')" = 1 ] && break; quiet; sleep 4; done; quiet; quiet
L() { a 10 'setprop debug.a31.wifi 3'; sleep 3; a 20 'cat /data/local/tmp/a31_dmesg.txt' > "$1"; wc -l "$1"; }
M='grep -cE "^(ccci|ccmni|rps)" /proc/modules; ls /dev/ccci* /dev/ttyC* 2>/dev/null | wc -l; ls /sys/class/net | grep -c ccmni; mount | grep "tmpfs on /mnt/vendor"; getprop | grep -iE "vendor.mtk.md|md1.status|nvram|init.svc.*(ccci|mdinit|mdl|ril)"'
{ echo "boot_completed +$((SECONDS-t))s"; sleep 40
echo "== load"; a 10 'setprop debug.a31.modem 6'; sleep 10; a 15 "$M"; L "$O.step1"
echo "== start"; a 10 'setprop debug.a31.modem 2'; sleep 30; a 15 "$M"; L "$O.step2"
for n in 1 2 3; do echo "== later $n"; sleep 25; a 15 "$M"; done; a 15 "$M"; L "$O.step3"; a 10 'setprop debug.a31.modem 3'; sleep 12; a 20 'cat /data/local/tmp/a31_ccci_dump.txt' > "$O.dump"; a 20 'cat /data/local/tmp/a31_ccci_log.txt' > "$O.log"; a 30 "logcat -d -b all -v time | grep -iE ccci\|mdinit\|nvram\|modem | tail -3000" > "$O.logcat"
echo "== sound"; a 10 'setprop debug.a31.sound 1'; sleep 5; a 15 'cat /proc/asound/cards; ls /dev/snd; grep -cE "^(snd|sma1303|mt635x|mtk_|mt6768)" /proc/modules; cat /proc/asound/pcm | head -60'; L "$O.sound"; a 20 'dumpsys media.audio_flinger | head -60; dumpsys audio | grep -A3 -iE "ringer mode|STREAM_MUSIC" | head -20' > "$O.flinger"; a 30 "logcat -d -b all -v time | grep -iE audioalsa\|audio_hw\|smartpa\|audioflinger\|audiosmart | head -1500" > "$O.audio"
echo "== silent playback"; quiet; a 10 'dumpsys audio | grep -A5 -E "STREAM_(MUSIC|RING|NOTIFICATION|ALARM):" | grep -E "STREAM|streamVolume"'
a 10 'input keyevent KEYCODE_WAKEUP; am start -a android.intent.action.RINGTONE_PICKER --ei android.intent.extra.RINGTONE.TYPE 2'; sleep 6; a 15 'dumpsys media.audio_flinger | grep -iE "standby|written|underrun|tracks|name AudioOut" | head -20'
a 10 'uiautomator dump /data/local/tmp/ui.xml > /dev/null; cat /data/local/tmp/ui.xml' > "$O.ui"; timeout 15 adb exec-out screencap -p > "$O.picker.png"
a 10 'input tap 540 900'; for n in 1 2 3; do sleep 2; a 15 'dumpsys media.audio_flinger | grep -iE "standby|written|underrun|Hal stream|name AudioOut" | head -12'; done; L "$O.play"; a 20 'logcat -d -b all -v time | grep -iE "audioalsa|smartpa|audioflinger|pcm" | tail -400' > "$O.playlog"; a 5 'input keyevent KEYCODE_HOME'; } > "$1" 2>&1
