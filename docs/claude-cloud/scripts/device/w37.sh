A=f7195c78b35afc8336b1272a7e32ff49885765ec560780fc8c63d3acd34ea9f2
C=e83ecd1de2b34dcf8a0efd9a6c9c0d82db5013455be89dbf4a2abe9140cdbabe
R=2e8cfa496012324f19d033781fdeb9d8cec2768a8af7407e972ac27188b29b59
B=/dev/block/by-name/boot; V=/dev/block/by-name/recovery
h(){ sha256sum $1 | cut -c1-64; }
errs(){ dmesg | grep -iE "mmcblk0|mmc0|msdc0" | grep -iE "error|timeout|crc|fail" | tail -1; }
stop(){ echo "STOP: $1"; exit 1; }
case $1 in 37) F=/tmp/37_boot_6.6_ANDROID_CHIP_WIFI.img; H=$C;; *) stop arg;; esac
[ "$(readlink -f $B)" = /dev/block/mmcblk0p35 ] || stop partition
[ "$(blockdev --getsize64 $B)" = 33554432 ] || stop size
[ "$(h $F)" = $H ] || stop image
[ "$(h $B)" = $A ] || stop "boot is not image 36"
[ "$(h $V)" = $R ] || stop recovery
e=$(errs)
dd if=$F of=$B bs=1048576 conv=fsync 2>&1 | tail -1; sync
for i in 1 2; do echo 3 > /proc/sys/vm/drop_caches; b=$(h $B); [ "$b" = $H ] || stop "read back $b"; done
[ "$(h $V)" = $R ] || stop "recovery changed"
[ "$(errs)" = "$e" ] || { dmesg | grep -iE "mmc|msdc|I/O error" | tail -5; stop "new storage errors"; }
echo "WRITE_OK_$1"
