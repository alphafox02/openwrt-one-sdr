#!/bin/sh
# SPDX-License-Identifier: MIT
# Build everything one board needs, from source, on a Linux host:
# a stock OpenWrt image, the SDR driver, the locally patched Wi-Fi firmware
# and the on-device tools. Output: build/out/BOARD/.
#
#   tools/build-board.sh openwrt_one|glinet_gl-mt3000
#
# The patched firmware stays on your machine: never commit or publish it.
set -eu

BOARD=${1:-}
case "$#:$BOARD" in
    1:openwrt_one|1:glinet_gl-mt3000) ;;
    *) echo "usage: $0 openwrt_one|glinet_gl-mt3000" >&2; exit 2;;
esac

PIN=66e76aa94f0508d63a75fac2739a5bc0edb021ec
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OPENWRT=$ROOT/build/openwrt
OUT=$ROOT/build/out/$BOARD
BUILD=$OPENWRT/build_dir/target-aarch64_cortex-a53_musl
MT76=$BUILD/linux-mediatek_filogic/mt76-2024.10.28~c246fa54
PATCH=$ROOT/kernel/mt7915-icap/complete-local.patch
TOOLCHAIN=$OPENWRT/staging_dir/toolchain-aarch64_cortex-a53_gcc-13.3.0_musl/bin/aarch64-openwrt-linux-musl
CC=$TOOLCHAIN-gcc

if [ ! -d "$OPENWRT/.git" ]; then
    mkdir -p "$ROOT/build"
    git clone https://github.com/openwrt/openwrt.git "$OPENWRT"
fi
cd "$OPENWRT"
git checkout -q "$PIN"
./scripts/feeds update -a
./scripts/feeds install -a

# The capture knobs live in mt76's testmode.c, which is built only with testmode.
# The option changes mac80211's layout, so image and driver must both have it.
cat > .config <<CONFIG
CONFIG_TARGET_mediatek=y
CONFIG_TARGET_mediatek_filogic=y
CONFIG_TARGET_mediatek_filogic_DEVICE_$BOARD=y
CONFIG_PACKAGE_CFG80211_TESTMODE=y
CONFIG
make defconfig
for option in "TARGET_mediatek_filogic_DEVICE_$BOARD" PACKAGE_CFG80211_TESTMODE; do
    grep -qx "CONFIG_$option=y" .config || { echo "OpenWrt at $PIN did not accept CONFIG_$option" >&2; exit 1; }
done

# The image must carry the stock driver, so drop a driver patched by an earlier run.
if [ -d "$MT76" ] && patch -d "$MT76" -p1 -R --dry-run -s -f < "$PATCH" >/dev/null 2>&1; then
    make package/kernel/mt76/clean
fi
make -j"$(nproc)"

rm -rf "$OUT"; mkdir -p "$OUT"
image=$(ls bin/targets/mediatek/filogic/openwrt-mediatek-filogic-"$BOARD"-squashfs-sysupgrade.*)
cp "$image" "$OUT/sysupgrade.${image##*.}"

patch -d "$MT76" -p1 < "$PATCH"
python3 "$ROOT/kernel/mt7915-icap/rebuild.py"
# rebuild.py links without OpenWrt's symbol check, so a function left out of the
# module would only show up when the router refuses to load it.
if "$TOOLCHAIN-nm" -u "$MT76/mt7915/mt7915e.ko" | grep ' mt7915_'; then
    echo 'mt7915e.ko is missing its own functions (listed above)' >&2; exit 1
fi
cp "$MT76/mt7915/mt7915e.ko" "$OUT/mt7915e.vrt.ko"

# apply-producer.py refuses any firmware but the pinned one.
PYTHONPATH="$ROOT/tools" python3 "$ROOT/firmware/streaming/apply-producer.py" \
    "$BUILD/root-mediatek/lib/firmware/mediatek/mt7981_wm.bin" "$OUT/mt7981_wm.sdr.bin"

export STAGING_DIR="$OPENWRT/staging_dir"
"$CC" -O2 -static -o "$OUT/iqd" "$ROOT/tools/live/iqd.c"
"$CC" -O2 -o "$OUT/iq-sched" "$ROOT/tools/live/iq-sched.c"
"$CC" -O2 -o "$OUT/iq-c2d" "$ROOT/tools/live/iq-c2d.c"

echo "built $OUT"
ls -l "$OUT"
