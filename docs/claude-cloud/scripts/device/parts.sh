# Hash the partitions through the whole disk: TWRP may hold a mounted one changed in its cache only.
echo 3 > /proc/sys/vm/drop_caches
for p in efs sec_efs nvram nvdata nvcfg persist protect1 protect2 proinfo keydata keyrefuge md_udc cache misc dtbo vbmeta vbmeta_samsung; do
 d=/sys/class/block/$(basename $(readlink -f /dev/block/by-name/$p))
 echo "$(dd if=/dev/block/mmcblk0 bs=512 skip=$(cat $d/start) count=$(cat $d/size) 2>/dev/null | sha256sum | cut -c1-64) $p"; done
