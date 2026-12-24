#!/usr/bin/env python3
"""Build the MT7981 DMA producer from window_dma.S.

    build.py [OUT_DIR] [--pool]   patch vendor/mt7981_wm.bin with it, into
                                  OUT_DIR/wm-window-dma.bin
    build.py --producer           write producer.bin, which apply-producer.py
                                  installs on machines without a toolchain.
                                  Run after any change to window_dma.S.

Needs the nds32 binutils in tools/ (nds32-as, nds32-ld, nds32-objcopy and
ldscripts/); see docs/reproduce.md.
"""
from pathlib import Path
import argparse, hashlib, runpy, subprocess, sys, tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRODUCER = HERE/'producer.bin'
TOOLS = ['nds32-as', 'nds32-ld', 'nds32-objcopy']
# The firmware layout and the patch itself are shared with the release patcher.
PATCHER = runpy.run_path(str(HERE/'apply-producer.py'))


def missing_tools():
    return [name for name in [*TOOLS, 'ldscripts'] if not (ROOT/'tools'/name).exists()]


def assemble(out):
    """Build dma.o, dma.elf and dma.bin in `out`; return the code bytes."""
    if missing_tools():
        sys.exit(f'missing in tools/: {", ".join(missing_tools())} (docs/reproduce.md)')

    def run(tool, *args):
        subprocess.run([str(ROOT/'tools'/('nds32-'+tool)), *map(str, args)], check=True)
    run('as', '-EL', '-o', out/'dma.o', HERE/'window_dma.S')
    run('ld', '-L', ROOT/'tools/ldscripts', '--no-relax', f'-Ttext={PATCHER["LOAD_VA"]:#x}',
        '--defsym=command_resume=0xe006cf6c', '--defsym=command_null=0xe006cfa2',
        '--defsym=packet_alloc=0xe003d500', '--defsym=packet_free=0xe003d57a',
        '--defsym=reclaim=0x0081b5b2', '-e', 'command', '-o', out/'dma.elf', out/'dma.o')
    run('objcopy', '-O', 'binary', out/'dma.elf', out/'dma.bin')
    return (out/'dma.bin').read_bytes()


def main():
    args = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument('out', nargs='?', type=Path, default=Path('/tmp/owrt-window-dma'))
    args.add_argument('--pool', action='store_true', help='reserve the dedicated capture pool')
    args.add_argument('--producer', action='store_true', help='only write producer.bin')
    args = args.parse_args()

    if args.producer:
        with tempfile.TemporaryDirectory() as tmp:
            code = assemble(Path(tmp))
        PRODUCER.write_bytes(code)
        print(f'wrote {PRODUCER.relative_to(ROOT)} ({len(code)} bytes)')
        return

    args.out.mkdir(parents=True, exist_ok=True)
    code = assemble(args.out)
    image = PATCHER['patch'](ROOT/'vendor/mt7981_wm.bin', code, args.pool)
    (args.out/'wm-window-dma.bin').write_bytes(image)
    print('code bytes', len(code), 'image md5', hashlib.md5(image).hexdigest())


if __name__ == '__main__':
    main()
