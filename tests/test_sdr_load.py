#!/usr/bin/env python3
"""Hand loading of SDR mode, and the boot installers refusing other boards.
Router commands are stubbed on PATH and logged; no router is touched.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LOAD = ROOT / 'tools/live/sdr-load.sh'
PUSH = ROOT / 'tools/live/sdr-push.sh'
OUT_FILES = ('mt7981_wm.sdr.bin', 'mt7915e.vrt.ko', 'iqd', 'iq-sched', 'iq-c2d')


class Stubbed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.log = self.tmp / 'calls'
        self.bin = self.tmp / 'bin'
        self.bin.mkdir()

    def stub(self, *names, body=''):
        for name in names:
            path = self.bin / name
            path.write_text(f'#!/bin/sh\necho "{name} $*" >>"{self.log}"\n{body}\n')
            path.chmod(0o755)

    def run_script(self, script, *args, **env):
        return subprocess.run(['sh', str(script), *map(str, args)], capture_output=True, text=True, timeout=30,
                              env=dict(os.environ, PATH=f'{self.bin}:{os.environ["PATH"]}', **env))

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []


class Load(Stubbed):
    def setUp(self):
        super().setUp()
        self.stub('mount', 'rmmod', 'insmod', 'wifi')
        self.fw = self.tmp / 'stock.bin'
        self.fw.write_bytes(b'stock')
        self.sdr = self.tmp / 'sdr'
        self.sdr.mkdir()
        (self.sdr / 'mt7981_wm.sdr.bin').write_bytes(b'patched')
        (self.sdr / 'mt7915e.vrt.ko').write_bytes(b'driver')

    def load(self, md5=None):
        return self.run_script(LOAD, SDR_DIR=str(self.sdr), FW=str(self.fw),
                               STOCK_MD5=md5 or hashlib.md5(b'stock').hexdigest())

    def test_loads_in_order(self):
        run = self.load()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.calls(), [
            'wifi down', f'mount -o bind {self.sdr}/mt7981_wm.sdr.bin {self.fw}',
            'rmmod mt7915e', f'insmod {self.sdr}/mt7915e.vrt.ko', 'wifi up'])

    def test_other_firmware_changes_nothing(self):
        run = self.load(md5='0' * 32)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('md5', run.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_piece_changes_nothing(self):
        for name in ('mt7981_wm.sdr.bin', 'mt7915e.vrt.ko'):
            with self.subTest(name):
                data = (self.sdr / name).read_bytes()
                (self.sdr / name).unlink()
                run = self.load()
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(name, run.stderr)
                self.assertEqual(self.calls(), [])
                (self.sdr / name).write_bytes(data)


class Push(Stubbed):
    def setUp(self):
        super().setUp()
        self.stub('ssh', 'scp')
        self.out = self.tmp / 'out'
        self.out.mkdir()
        for name in OUT_FILES:
            (self.out / name).write_bytes(name.encode())

    def test_incomplete_build_touches_nothing(self):
        (self.out / 'iqd').unlink()
        run = self.run_script(PUSH, '192.0.2.1', '/key', self.out)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('iqd', run.stderr)
        self.assertEqual(self.calls(), [])

    def test_puts_volatile_pieces_in_tmp_and_tools_in_root(self):
        run = self.run_script(PUSH, '192.0.2.1', '/key', self.out)
        self.assertEqual(run.returncode, 0, run.stderr)
        copies = [c for c in self.calls() if c.startswith('scp ')]
        volatile = next(c for c in copies if c.endswith(':/tmp/sdr/'))
        for name in ('mt7981_wm.sdr.bin', 'mt7915e.vrt.ko', 'sdr-load.sh'):
            self.assertIn(name, volatile)
        tools = next(c for c in copies if c.endswith(':/root/'))
        for name in ('iqd', 'iq-sched', 'iq-c2d', 'icap-device.sh', 'iq-radio.sh',
                     'iq-udp-start.sh', 'iq-udp-stop.sh'):
            self.assertIn(name, tools)
        self.assertNotIn('mt7981_wm', tools)


class OtherBoard(Stubbed):
    def test_boot_installers_refuse_it_before_copying(self):
        self.stub('scp', 'python3')
        self.stub('ssh', body='echo glinet,gl-mt3000')
        for script in ('init/setup.sh', 'init/deploy.sh'):
            with self.subTest(script):
                self.log.unlink(missing_ok=True)
                run = self.run_script(ROOT / script, '192.0.2.1', '/key')
                self.assertNotEqual(run.returncode, 0)
                self.assertIn('OpenWrt One', run.stderr)
                self.assertEqual(len(self.calls()), 1, self.calls())
                self.assertIn('board_name', self.calls()[0])


if __name__ == '__main__':
    unittest.main()
