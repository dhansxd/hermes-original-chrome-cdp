"""V29: check the actual Mini App HTTPS listener without issuing any private grants."""

import argparse
import http.client
import ipaddress
import json
import os
import signal
import socket
import ssl
import sys
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.telegram_private import MiniApp


def check(app, address):
    parsed = urlsplit(app.origin)
    trust = ssl.create_default_context()

    def request(method, path, body=None):
        connection = http.client.HTTPSConnection(parsed.hostname, parsed.port, timeout=5, context=trust)
        try:
            connection.connect()
            assert connection.sock.getpeername()[0] == address
            protocol = connection.sock.version()
            headers = {}
            if body is not None:
                headers = {
                    'Origin': app.origin,
                    'Content-Type': 'application/json',
                    'X-Private-Request': '',
                }
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            data = response.read()
            assert response.getheader('Cache-Control') == 'no-store'
            assert response.getheader('Referrer-Policy') == 'no-referrer'
            return response.status, data, protocol
        finally:
            connection.close()

    status, data, tls = request('GET', '/')
    assert status == 200 and b'<form hidden' in data and b'Permintaan tidak tersedia.' in data
    assert request('POST', '/input', b'{"action":"describe"}')[:2] == (403, b'')
    assert not app.launches.pending
    return {'tls': tls, 'page': status, 'unsigned': 403, 'grants': 0}


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('settings', type=Path)
    parser.add_argument('--seconds', type=int, default=0)
    args = parser.parse_args()
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes' or not 0 <= args.seconds <= 900:
        parser.error('use the isolated test environment, 0–900 seconds')
    config = json.loads(args.settings.read_text())
    if set(config) != {'origin', 'listen', 'bot_id', 'bot_username', 'certificate', 'private_key'}:
        parser.error('only the HTTPS listener settings and public bot identifiers belong here')
    address = config['listen']
    parsed = urlsplit(config['origin'])
    assert ipaddress.IPv4Address(address) in ipaddress.IPv4Network('100.64.0.0/10')
    assert parsed.hostname and parsed.hostname.endswith('.ts.net') and parsed.port
    assert {
        a[4][0]
        for a in socket.getaddrinfo(parsed.hostname, parsed.port, socket.AF_INET, socket.SOCK_STREAM)
    } == {address}
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    app = MiniApp(config)
    try:
        assert app._server.server_address == (address, parsed.port)
        print(json.dumps(check(app, address)), flush=True)
        stop.wait(args.seconds)
        assert not app.launches.pending
    finally:
        app.close()
    print('HTTPS check closed')


if __name__ == '__main__':
    run()
