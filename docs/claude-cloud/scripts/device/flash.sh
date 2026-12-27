# flash.sh NEW_NUM OLD_FILE NEW_FILE : checks 17 partitions, writes boot after verifying the old image, compares again
set -euo pipefail; export MSYS_NO_PATHCONV=1; P=$A31_IMAGES; N=$1; O=$2; F=$3
[ "$(adb shell uname -r | cut -c1-4)" = 4.14 ]
A=$(sha256sum $P/$O | cut -c1-64); C=$(sha256sum $P/$F | cut -c1-64)
sed -e "s/^A=.*/A=$A/" -e "s/^C=.*/C=$C/" -e "s#^case .*#case \$1 in $N) F=/tmp/$F; H=\$C;; *) stop arg;; esac#" -e "s/WRITE_OK_37/WRITE_OK_$N/" w37.sh > wN.sh; bash -n wN.sh
adb push -q parts.sh /tmp/parts.sh; adb push -q wN.sh /tmp/wN.sh; adb push -q $P/$F /tmp/$F
adb shell 'sh /tmp/parts.sh' | tr -d '\r' > nowN.txt; diff <(tr -d '\r' < before25.txt) nowN.txt; echo "PARTS_EQUAL $(wc -l < nowN.txt)"
adb shell "sh /tmp/wN.sh $N" | tr -d '\r' | tee wN.log; grep -q "^WRITE_OK_$N" wN.log
