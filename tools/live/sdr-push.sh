#!/bin/sh
# SPDX-License-Identifier: MIT
# Host side: copy one board's build (tools/build-board.sh) and the capture
# scripts to the router. Firmware and driver go to /tmp only.
#
#   tools/live/sdr-push.sh BOARD_IP SSH_KEY OUT_DIR
set -eu
[ "$#" -eq 3 ] || { echo "usage: $0 BOARD_IP SSH_KEY OUT_DIR" >&2; exit 2; }
board=$1 key=$2 out=$3
here=$(cd "$(dirname "$0")" && pwd)

for f in mt7981_wm.sdr.bin mt7915e.vrt.ko iqd iq-sched iq-c2d; do
    [ -s "$out/$f" ] || { echo "incomplete build: $out/$f is missing" >&2; exit 1; }
done

ssh_board() { ssh -i "$key" "root@$board" "$@"; }
copy_board() { scp -O -i "$key" "$@"; }

ssh_board 'mkdir -p /tmp/sdr'
copy_board "$out/mt7981_wm.sdr.bin" "$out/mt7915e.vrt.ko" "$here/sdr-load.sh" "root@$board:/tmp/sdr/"
copy_board "$out/iqd" "$out/iq-sched" "$out/iq-c2d" "$here/../icap-device.sh" "$here/iq-radio.sh" \
    "$here/iq-udp-start.sh" "$here/iq-udp-stop.sh" "root@$board:/root/"
ssh_board 'chmod +x /tmp/sdr/sdr-load.sh /root/iqd /root/iq-sched /root/iq-c2d /root/iq-radio.sh /root/iq-udp-start.sh /root/iq-udp-stop.sh'
echo "copied; on the router run: /tmp/sdr/sdr-load.sh"
