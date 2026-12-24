#!/bin/sh
# SPDX-License-Identifier: MIT
# Router side: switch a running board into SDR mode by hand. The patched
# firmware is mounted over the stock file and both pieces live in /tmp, so a
# reboot (or power cycle) is the way back. SDR_DIR, FW and STOCK_MD5 exist for
# the offline test.
set -eu
SDR_DIR=${SDR_DIR:-/tmp/sdr}
FW=${FW:-/lib/firmware/mediatek/mt7981_wm.bin}
STOCK_MD5=${STOCK_MD5:-e11d45ca356de61d17b1024097ef8137}
patched=$SDR_DIR/mt7981_wm.sdr.bin
driver=$SDR_DIR/mt7915e.vrt.ko

for f in "$patched" "$driver"; do
    [ -s "$f" ] || { echo "missing $f; run sdr-push.sh first" >&2; exit 1; }
done
got=$(md5sum "$FW" | cut -d' ' -f1)
[ "$got" = "$STOCK_MD5" ] || {
    echo "$FW has md5 $got, not the stock $STOCK_MD5 (already loaded? reboot first)" >&2; exit 1;
}

wifi down
mount -o bind "$patched" "$FW"
rmmod mt7915e
insmod "$driver"
wifi up
echo 'SDR mode loaded. Let the radio settle 25 s before capturing. Reboot to undo.'
