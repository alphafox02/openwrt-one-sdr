#!/usr/bin/env python3
"""A bridge and the viewer together: the viewer shows the stream, and again after the bridge restarts.
Usage: python3 tests/test_stream_viewer.py /path/to/bridge /path/to/w1700k-spectrum
"""
import base64
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import threading
import time


def free_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def feed(port, stop):
    """A steady Ci16 stream, with the context repeated for a bridge that has just started."""
    context = struct.pack('>IIIQQII', 0x40000009, 1, (1 << 27) | (1 << 21) | (1 << 15),
                          2437000000 << 20, 40000000 << 20, (1 << 29) | (15 << 6) | 15, 0)
    body = struct.pack('>hh', 400, -800) * 256
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        n = 0
        while not stop.is_set():
            if n % 100 == 0:
                sock.sendto(context, ('127.0.0.1', port))
            sock.sendto(struct.pack('>II', 0x10000000 | (n % 16) << 16 | 258, 1) + body, ('127.0.0.1', port))
            n += 1
            time.sleep(0.001)


class Page:
    """The browser's end of the WebSocket, reading the server's status messages."""

    def __init__(self, address):
        self.sock = socket.create_connection(address, timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(f'GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                          f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'.encode())
        self.buffer = b''
        while b'\r\n\r\n' not in self.buffer:
            self._more()
        self.buffer = self.buffer.split(b'\r\n\r\n', 1)[1]

    def _more(self):
        chunk = self.sock.recv(65536)
        assert chunk, 'server closed'
        self.buffer += chunk

    def _take(self, n):
        while len(self.buffer) < n:
            self._more()
        taken, self.buffer = self.buffer[:n], self.buffer[n:]
        return taken

    def _pong(self, payload):
        mask = os.urandom(4)
        masked = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        self.sock.sendall(bytes((0x8a, 0x80 | len(payload))) + mask + masked)

    def wait_for_state(self, wanted, seconds=8):
        until, seen = time.monotonic() + seconds, None
        while time.monotonic() < until:
            opcode, length = self._take(2)
            length &= 127
            if length >= 126:
                length = int.from_bytes(self._take(2 if length == 126 else 8), 'big')
            data = self._take(length)
            if opcode & 15 == 9:  # a silent client is dropped, so answer like a browser
                self._pong(data)
            if opcode & 15 == 1:
                message = json.loads(data)
                if message.get('t') == 'status' and 'state' in message:
                    seen = message['state']
                    if seen == wanted:
                        return
        raise AssertionError(f'viewer state stayed {seen!r}, not {wanted!r}')


def main(bridge, viewer):
    name, port = f'/sv-test-{os.getpid()}', free_udp_port()
    stop = threading.Event()
    feeder = threading.Thread(target=feed, args=(port, stop))
    processes = []

    def start(*command):
        process = subprocess.Popen(command, stderr=subprocess.PIPE, text=True)
        processes.append(process)
        return process, process.stderr.readline()

    try:
        first, line = start(bridge, '--port', str(port), '--stream', name, '--ring', '8')
        assert 'UDP' in line, line
        _, line = start(viewer, '--no-controller', '--listen', '127.0.0.1:0', '--stream', name)
        host, web = line.split('http://')[1].split('/')[0].rsplit(':', 1)
        feeder.start()
        page = Page((host, int(web)))
        page.wait_for_state('running')

        first.send_signal(signal.SIGKILL)
        first.wait()
        page.wait_for_state('waiting')
        # Not through start(): the page has to keep reading while the bridge starts,
        # which takes the flattening bridge about a minute on some machines.
        processes.append(subprocess.Popen([bridge, '--port', str(port), '--stream', name, '--ring', '8']))
        page.wait_for_state('running', seconds=180)
        print('PASS', bridge, 'shown by the viewer, and again after a restart')
    finally:
        stop.set()
        if feeder.is_alive():
            feeder.join()
        for process in processes:
            process.kill()
            process.wait()
        subprocess.run([sys.executable, '-c', 'import _posixshmem, sys; _posixshmem.shm_unlink(sys.argv[1])', name],
                       check=False, capture_output=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
