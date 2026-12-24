#!/usr/bin/env python3
"""producer.bin is window_dma.S pre-assembled, for users without a toolchain.
It must match the source and travel with apply-producer.py into a release."""
from pathlib import Path
import re, runpy, shutil, sys, tempfile, unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'firmware/streaming'), str(ROOT/'tools')]
from build import PRODUCER, assemble, missing_tools


class Blob(unittest.TestCase):
    @unittest.skipIf(missing_tools(), f'needs tools/{", tools/".join(missing_tools())}')
    def test_producer_bin_matches_the_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            built = assemble(Path(tmp))
        self.assertEqual(built.hex(), PRODUCER.read_bytes().hex(),
                         'stale producer.bin: run firmware/streaming/build.py --producer')

    def test_patcher_loads_from_the_release_bundle_layout(self):
        pack = (ROOT/'release/pack.sh').read_text()
        with tempfile.TemporaryDirectory() as tmp:
            for source, name in re.findall(r'^cp "\$ROOT/(\S+)"\s+"\$BUNDLE/([^/"]+)"$', pack, re.M):
                shutil.copy(ROOT/source, Path(tmp)/name)
            bundled = runpy.run_path(str(Path(tmp)/'apply-producer.py'))['PRODUCER']
            self.assertEqual(bundled.parent.resolve(), Path(tmp).resolve())
            self.assertEqual(bundled.read_bytes(), PRODUCER.read_bytes())


if __name__ == '__main__':
    unittest.main()
