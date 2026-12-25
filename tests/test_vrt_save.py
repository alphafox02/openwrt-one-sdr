#!/usr/bin/env python3
"""vrt-save records what iq-vita49 sends, in both formats, and gives up on a dead stream."""
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dir = Path(cls.tmp.name)
        for name in ('vrt-save', 'iq-vita49'):
            subprocess.run(['cc', '-O2', '-o', str(cls.dir / name), str(ROOT / f'host/stream/{name}.c')], check=True)

    def record(self, fmt, payload, want, send=None):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
        probe.close()
        out = self.dir / 'out.ci16'
        saver = subprocess.Popen([str(self.dir / 'vrt-save'), str(port), str(out), str(want)],
                                 stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(0.3)  # vrt-save prints nothing until data arrives; give it time to bind
            if send:
                send(port, saver)
            else:
                subprocess.run([str(self.dir / 'iq-vita49'), '--dst', f'127.0.0.1:{port}', '--format', fmt],
                               input=payload, check=True, timeout=10, capture_output=True)
            _, errors = saver.communicate(timeout=5)
        finally:
            saver.kill()
        return saver.returncode, out.read_bytes(), errors

    def test_ci8_is_scaled_to_int16(self):
        code, data, errors = self.record('ci8', struct.pack('bb', 10, -20) * 2048, 2048)
        self.assertEqual(code, 0, errors)
        self.assertEqual(data, struct.pack('=hh', 2560, -5120) * 2048)

    def test_ci16_is_unchanged(self):
        sent = [(i - 1024, 1024 - i) for i in range(2048)]
        code, data, errors = self.record('ci16', b''.join(struct.pack('=hh', *s) for s in sent), 2048)
        self.assertEqual(code, 0, errors)
        self.assertEqual(data, b''.join(struct.pack('=hh', *s) for s in sent))

    def test_packed14_is_scaled_to_int16(self):
        def send(port, saver):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            fmt = (1 << 31) | (1 << 29) | (13 << 6) | 13
            sock.sendto(struct.pack('>IIIQQII', 0x40000009, 1, (1 << 27) | (1 << 21) | (1 << 15),
                                    2437000000 << 20, 40000000 << 20, fmt, 0), ('127.0.0.1', port))
            bits = ''.join(format(v & 0x3FFF, '014b') for v in (100, -200) * 8)
            body = int(bits, 2).to_bytes(28, 'big')
            sock.sendto(struct.pack('>II', 0x10000000 | 9, 1) + body, ('127.0.0.1', port))
            sock.close()
        code, data, errors = self.record(None, None, 8, send)
        self.assertEqual(code, 0, errors)
        self.assertEqual(data, struct.pack('=hh', 400, -800) * 8)

    def test_records_faster_than_a_40_msps_radio(self):
        # Queued in batches while the recorder is stopped, so the CPU time is the
        # work per packet and not wakeups. A batch fits Linux's default buffer.
        batches, batch, per_packet = 30, 150, 512
        packets = batches * batch
        def send(port, saver):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            fmt = (1 << 29) | (7 << 6) | 7
            sock.sendto(struct.pack('>IIIQQII', 0x40000009, 1, (1 << 27) | (1 << 21) | (1 << 15),
                                    2437000000 << 20, 40000000 << 20, fmt, 0), ('127.0.0.1', port))
            body = bytes(2 * per_packet)
            for n in range(packets):
                if n % batch == 0:
                    os.kill(saver.pid, signal.SIGSTOP)
                head = 0x10000000 | (n % 16) << 16 | (2 + len(body) // 4)
                sock.sendto(struct.pack('>II', head, 1) + body, ('127.0.0.1', port))
                if n % batch == batch - 1:
                    os.kill(saver.pid, signal.SIGCONT)
                    time.sleep(0.01)
            sock.close()
        before = os.times()
        code, data, errors = self.record(None, None, packets * per_packet, send)
        after = os.times()
        self.assertEqual(code, 0, errors)
        cpu = (after.children_user + after.children_system
               - before.children_user - before.children_system)
        self.assertLess(cpu, packets * per_packet / 40e6, 'slower than the radio delivers')

    def test_recording_survives_being_suspended(self):
        def send(port, saver):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            fmt = (1 << 29) | (7 << 6) | 7
            sock.sendto(struct.pack('>IIIQQII', 0x40000009, 1, (1 << 27) | (1 << 21) | (1 << 15),
                                    2437000000 << 20, 40000000 << 20, fmt, 0), ('127.0.0.1', port))
            packet = lambda n: struct.pack('>II', 0x10000000 | n << 16 | 3, 1) + bytes(4)
            sock.sendto(packet(0), ('127.0.0.1', port))
            time.sleep(0.3)  # waiting for the next packet, with the idle timeout set
            os.kill(saver.pid, signal.SIGSTOP)
            time.sleep(0.1)
            os.kill(saver.pid, signal.SIGCONT)
            time.sleep(0.1)
            sock.sendto(packet(1), ('127.0.0.1', port))
            sock.close()
        code, data, errors = self.record(None, None, 4, send)
        self.assertEqual(code, 0, errors)
        self.assertEqual(len(data), 4 * 4)

    def test_short_stream_ends_and_reports(self):
        code, data, errors = self.record('ci16', bytes(4 * 1024), 1_000_000)
        self.assertEqual(code, 1, errors)
        self.assertEqual(len(data), 4 * 1024)
        self.assertIn('1024', errors)


if __name__ == '__main__':
    unittest.main()
