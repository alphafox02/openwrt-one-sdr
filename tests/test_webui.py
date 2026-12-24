#!/usr/bin/env python3
"""Snapshot viewer: which frequency the capture is centred on, and the decode."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('webui', ROOT / 'tools/webui/owrt_sdr_webui.py')
webui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webui)


def iw(channel, mhz, width, centre):
    return f'\t\tchannel {channel} ({mhz} MHz), width: {width} MHz, center1: {centre} MHz\n'


class Centre(unittest.TestCase):
    def test_40_mhz_uses_the_block_centre_not_the_primary(self):
        self.assertEqual(webui.parse_centre_hz(iw(1, 2412, 40, 2422)), 2422e6)

    def test_20_mhz(self):
        self.assertEqual(webui.parse_centre_hz(iw(6, 2437, 20, 2437)), 2437e6)

    def test_first_2g4_interface_wins_over_5g(self):
        text = iw(36, 5180, 80, 5210) + iw(11, 2462, 20, 2462)
        self.assertEqual(webui.parse_centre_hz(text), 2462e6)

    def test_no_2g4_interface(self):
        self.assertEqual(webui.parse_centre_hz(iw(36, 5180, 80, 5210)), 0.0)


class StartDaemon(unittest.TestCase):
    def test_starts_the_daemon_when_it_is_not_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            def script(name, body):
                (tmp / name).write_text('#!/bin/sh\n' + body + '\n')
                (tmp / name).chmod(0o755)
            # BusyBox `pgrep -f` also matches the shell that runs it.
            script('pgrep', 'ps -o command= -p $PPID | grep -q -- "$2"')
            script('pidof', 'exit 1')
            script('iqd', f'echo started "$@" > {tmp}/started')
            command = webui.start_iqd_command(7700, str(tmp / 'iqd'), str(tmp / 'log'))
            subprocess.run(['sh', '-c', command + '; :'], check=False, timeout=10,
                           env=dict(os.environ, PATH=f'{tmp}:{os.environ["PATH"]}'))
            self.assertEqual((tmp / 'started').read_text(), 'started --port 7700\n')


class Decode(unittest.TestCase):
    def test_two_paths_come_from_alternate_words(self):
        word = lambda i, q: (i << 16) | (q & 0x3FFF)
        # Beat = words 0,1 from bank 0 then words 2,3 from bank 1.
        bank0 = np.tile(np.array([word(1, 0), word(2, 0)], '<u4'), 4096)
        bank1 = np.tile(np.array([word(1, 0), word(2, 0)], '<u4'), 4096)
        p0, p1 = webui.decode(np.concatenate([bank0, bank1]).tobytes())
        self.assertEqual((len(p0), len(p1)), (8192, 8192))
        self.assertTrue(np.all(p0 == 1 / 8192))
        self.assertTrue(np.all(p1 == 2 / 8192))


if __name__ == '__main__':
    unittest.main()
