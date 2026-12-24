#!/usr/bin/env python3
"""build-board.sh refuses an unknown or missing board before doing anything."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/build-board.sh'


class BoardArgument(unittest.TestCase):
    def test_bad_board_is_refused_without_building(self):
        for args in ([], ['nope'], ['openwrt_one', 'extra']):
            with self.subTest(args=args), tempfile.TemporaryDirectory() as tmp:
                copy = Path(tmp) / 'tools/build-board.sh'
                copy.parent.mkdir(parents=True)
                shutil.copy(SCRIPT, copy)
                run = subprocess.run(['sh', str(copy), *args], capture_output=True, text=True, timeout=10)
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertIn('openwrt_one', run.stderr)
                self.assertIn('glinet_gl-mt3000', run.stderr)
                self.assertFalse((Path(tmp) / 'build').exists())


if __name__ == '__main__':
    unittest.main()
