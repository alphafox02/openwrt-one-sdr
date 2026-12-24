#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Patch a *local* stock MT7981 Wi-Fi firmware blob into the SDR firmware.

This injects this project's own nds32 DMA producer (producer.bin beside this
script, pre-assembled MIT code) into a copy of the MediaTek WM firmware that
is already present on the user's own board. It performs no network access and ships no MediaTek code: the
output is derived entirely from the stock blob the caller supplies. The patched
firmware is therefore produced locally and is never redistributed by this project.

Usage:
    apply-producer.py <stock mt7981_wm.bin> <output wm-sdr.bin>

The input must be the stock OpenWrt One WM firmware (md5 e11d45ca356de61d17b1024097ef8137).
"""
import hashlib, struct, sys, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Find wm_regions.py whether run from the repo (tools/) or a flat release bundle.
sys.path[:0] = [str(HERE), str(ROOT/'tools')]
from wm_regions import parse

STOCK_MD5 = 'e11d45ca356de61d17b1024097ef8137'
# Pre-assembled nds32 DMA producer (window_dma.S, MIT), written by build.py.
PRODUCER = HERE/'producer.bin'
LOAD_VA = 0xe009b000            # where window_dma.S is linked


def patch(stock, code, pool):
    """Return the image at path `stock` with the producer `code` installed, and,
    if `pool`, the dedicated capture pool reserved. Exits on any other image."""
    b = bytearray(Path(stock).read_bytes())
    got = hashlib.md5(b).hexdigest()
    if got != STOCK_MD5:
        sys.exit(f"refusing: {stock} md5 {got} is not the stock WM firmware "
                 f"({STOCK_MD5}). Point this at the unmodified blob from your "
                 f"board's /lib/firmware/mediatek/mt7981_wm.bin.")
    regions = parse(b)
    def offset(va):
        return next(start+va-addr for _,addr,n,start,end in regions if addr<=va<addr+n)
    assert len(code) < 0x800
    start = offset(LOAD_VA)
    assert not any(b[start:start+0xc00]), "producer landing zone not clear"
    b[start:start+len(code)] = code
    off = offset(0xe006cf68)
    assert b[off:off+4] == bytes.fromhex('fc20c01c'), "unexpected branch site"
    b[off:off+4] = struct.pack('>I', 0x48000000|(((LOAD_VA-0xe006cf68)//2)&0xffffff))
    if pool:
        # Keep normal radio boot, but use the stock mode-2 pool partition path:
        # layout(PLE=1,PSE=2,ICAP=0), ICAP=256 banks, native profile 5.
        # mov55 r7,r0 -> movi55 r7,2 inside the hal UMAC init wrapper.
        off = offset(0xe00597b0)
        assert b[off:off+2] == bytes.fromhex('80e0'), "unexpected pool site"
        b[off:off+2] = bytes.fromhex('84e2')
    # Recompute the per-region PDA tail words, then the container CRC32.
    def pda(data):
        state = 0
        for word, in struct.iter_unpack('<I', data):
            state = (state>>1)^(((state&278008081).bit_count()&1)<<31)^word
        return state
    for _,addr,n,start,end in regions:
        state = pda(b[start:end])
        tail = struct.unpack_from('<I', b, end-4)[0]
        struct.pack_into('<I', b, end-4, tail^state)
        assert pda(b[start:end]) == 0
    struct.pack_into('<I', b, len(b)-4, zlib.crc32(b[:-4]))
    return b


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    inp, outp = sys.argv[1], sys.argv[2]
    code = PRODUCER.read_bytes()
    b = patch(inp, code, pool=True)
    Path(outp).write_bytes(b)
    print(f"wrote {outp}  ({len(code)} producer bytes injected)  "
          f"md5 {hashlib.md5(b).hexdigest()}")

if __name__ == '__main__':
    main()
