# chain.sh NUM OLD NEW TEST : when the phone is back in TWRP, flash (with all checks), boot and run the test script
set -e; N=$1; D=$A31_IMAGES/logs_prueba$N; mkdir -p $D; t=$SECONDS
until [ "$(timeout 8 adb shell uname -r 2>/dev/null | cut -c1-4)" = 4.14 ]; do [ $((SECONDS-t)) -lt 900 ] || { echo "no TWRP"; exit 1; }; sleep 6; done
sleep 20; bash flash.sh $N $2 $3
(bash live30.sh $D > $D/live.out 2>&1) & sleep 60; bash $4 $D/test.txt; wait; tail -3 $D/live.out
