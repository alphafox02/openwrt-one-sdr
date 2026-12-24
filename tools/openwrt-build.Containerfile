# SPDX-License-Identifier: MIT
# Build host for the pinned OpenWrt (v24.10). Newer distributions do not build
# it: GCC 15 rejects the bundled m4, and OpenWrt requires GNU coreutils.
FROM docker.io/library/ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates clang file flex bison g++ gawk gettext git \
    libncurses-dev libssl-dev python3 python3-setuptools rsync swig unzip wget zlib1g-dev
