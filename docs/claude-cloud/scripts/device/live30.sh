# Reboot into the test image; save the whole log and pictures of the screen while Android runs.
export MSYS_NO_PATHCONV=1
D=$1; mkdir -p "$D"; cd "$D" || exit 1
adb reboot; T0=$SECONDS; echo "$(date +%T) rebooted"; sleep 25; l=x; on=
while [ $((SECONDS-T0)) -lt 760 ]; do
 s=$(adb devices | sed -n 2p | awk '{print $2}')
 [ "$s" != "$l" ] && { echo "$(date +%T) +$((SECONDS-T0))s state=$s"; l=$s; }
 if [ "$s" = device ]; then
  if [ -z "$on" ]; then on=1
   # Android restarts USB at the end of the boot, so connect again; every connection has its own file.
   (k=0; while [ $((SECONDS-T0)) -lt 740 ]; do k=$((k+1)); timeout 740 adb logcat -b all -v threadtime > logcat$k.txt 2>/dev/null; sleep 2; adb devices | grep -q recovery && break; done) &
   # Every button press with its time. Reconnects like logcat.
   (while [ $((SECONDS-T0)) -lt 740 ]; do timeout 740 adb shell 'getevent -lt' 2>/dev/null | grep --line-buffered -E "KEY_|add device|name:" >> keys.txt; sleep 2; adb devices | grep -q recovery && break; done) &
   # Android must not sleep: 6.6 does not wake up from suspend yet.
   (while [ $((SECONDS-T0)) -lt 740 ]; do
     r=$(timeout 15 adb shell 'settings put system screen_off_timeout 1800000; svc power stayon true; echo $(settings get system screen_off_timeout) $(settings get global stay_on_while_plugged_in)' 2>/dev/null | tail -1 | tr -d '\r')
     case "$r" in "1800000 "[1-9]*) echo "+$((SECONDS-T0))s awake settings: $r"; break;; esac; sleep 3; done) &
   (timeout 740 adb shell 'su -c "dmesg -w" 2>/dev/null || dmesg -w' > dmesg.txt 2>&1) &
  fi
  n=$((SECONDS-T0)); timeout 10 adb exec-out screencap -p > "s$n.png" 2>/dev/null
  echo "+${n}s $(timeout 8 adb shell 'echo $(getprop init.svc.surfaceflinger) $(getprop init.svc.vendor.hwcomposer-2-1) $(getprop init.svc.bootanim) boot=$(getprop sys.boot_completed)' | tr -d '\r') png=$(stat -c %s s$n.png)"
  sleep 12
 elif [ "$s" = recovery ]; then sleep 5; timeout 10 adb shell 'uname -r; uptime; ls -l /sys/fs/pstore'; adb pull -q /sys/fs/pstore/console-ramoops console.txt; adb pull -q /sys/fs/pstore/pmsg-ramoops-0 pmsg.bin; exit 0
 else sleep 2; fi
done; echo timeout; exit 1
