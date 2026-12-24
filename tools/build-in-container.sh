#!/bin/sh
# SPDX-License-Identifier: MIT
# Run tools/build-board.sh in the pinned build host (needs rootless podman).
#
#   tools/build-in-container.sh openwrt_one|glinet_gl-mt3000
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
podman build -q -t openwrt-sdr-build -f "$ROOT/tools/openwrt-build.Containerfile" "$ROOT/tools"
# Same path inside as outside, so the build tree stays usable from the host.
# In rootless podman, root inside is your own user outside, which is why OpenWrt
# is told to accept it. (--userns=keep-id would avoid that, but can spend many
# minutes rewriting image ownership while blocking all other podman commands.)
exec podman run --rm -e FORCE_UNSAFE_CONFIGURE=1 -v "$ROOT:$ROOT" -w "$ROOT" \
    openwrt-sdr-build tools/build-board.sh "$@"
