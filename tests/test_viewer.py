#!/usr/bin/env python3
"""The viewer's web server: files, WebSocket upgrade, many clients, partial writes, shutdown.
Usage: python3 tests/test_viewer.py /path/to/w1700k-spectrum
"""
import base64
import hashlib
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

WEB = Path(__file__).resolve().parents[1] / 'host/spectrum/web'


def read_until(sock, buffer, marker):
    while marker not in buffer:
        chunk = sock.recv(65536)
        assert chunk, 'server closed early'
        buffer += chunk
    return buffer


def read_response(sock, buffer):
    """-> (status line, body, bytes left over)"""
    buffer = read_until(sock, buffer, b'\r\n\r\n')
    head, buffer = buffer.split(b'\r\n\r\n', 1)
    lines = head.decode().split('\r\n')
    headers = dict(line.split(': ', 1) for line in lines[1:])
    length = int(headers.get('Content-Length', 0))
    while len(buffer) < length:
        chunk = sock.recv(65536)
        assert chunk, 'body cut short'
        buffer += chunk
    return lines[0], buffer[:length], buffer[length:]


def get(address, path):
    with socket.create_connection(address, timeout=5) as sock:
        sock.sendall(f'GET {path} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n'.encode())
        status, body, _ = read_response(sock, b'')
    return status, body


def main(binary):
    proc = subprocess.Popen([binary, '--no-controller', '--listen', '127.0.0.1:0',
                             '--stream', f'/viewer-test-{os.getpid()}'], stderr=subprocess.PIPE)
    try:
        line = proc.stderr.readline().decode()
        assert 'serving on http://' in line, line
        host, port = line.split('http://')[1].split('/')[0].rsplit(':', 1)
        address = (host, int(port))

        status, body = get(address, '/')
        assert status == 'HTTP/1.1 200 OK', status
        assert body == (WEB / 'index.html').read_bytes()
        assert get(address, '/nope')[0] == 'HTTP/1.1 404 Not Found'

        with socket.create_connection(address, timeout=5) as sock:
            key = base64.b64encode(os.urandom(16)).decode()
            sock.sendall((f'GET /ws HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n'
                          f'Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n'
                          'Sec-WebSocket-Version: 13\r\n\r\n').encode())
            reply = read_until(sock, b'', b'\r\n\r\n').decode('latin-1')
            accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode())
                                      .digest()).decode()
            assert reply.startswith('HTTP/1.1 101'), reply
            assert f'Sec-WebSocket-Accept: {accept}' in reply, reply

        for _ in range(50):
            socket.create_connection(address, timeout=5).close()
        assert get(address, '/')[0] == 'HTTP/1.1 200 OK'

        # Far more than the socket buffers hold, and nobody reading yet: the
        # server must keep the rest and send it as the socket drains.
        script = (WEB / 'app.js').read_bytes()
        count = 200
        with socket.create_connection(address, timeout=5) as sock:
            sock.sendall(b'GET /app.js HTTP/1.1\r\nHost: x\r\n\r\n' * count)
            time.sleep(0.5)
            left = b''
            for i in range(count):
                status, body, left = read_response(sock, left)
                assert body == script, f'response {i} differs'

        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=5) == 0
        print('PASS', binary, 'files, upgrade, 50 clients, partial writes, SIGINT')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


if __name__ == '__main__':
    main(sys.argv[1])
