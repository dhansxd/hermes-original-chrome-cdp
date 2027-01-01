"""Interrupt the private HTTPS surface and reconnect to a fresh process at the identical origin.

No actual Telegram identity, browser profile, system keychain item or remote address.
"""

import http.client
import json
import multiprocessing
import os
import re
import secrets
import socket
import ssl
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from private_chrome import local_tls
from test_private_identity import PrivateIdentity
from original_engine.private import Destination, Request
from original_engine.telegram_private import MiniApp, verify


def _worker(pipe, config, public):
    with patch(
        'original_engine.telegram_private.verify',
        side_effect=lambda s, b, n, **kw: verify(s, b, n, public_key=public, **kw),
    ):
        server = MiniApp(config)
        target = Destination(
            '42', 'task', 'profile', 'page', 'doc', 'https://example.org', 'document', 'password'
        )

        def accept(dest, value, save):
            pipe.send('consumed')
            return not save

        try:
            request = Request(target, lambda: target, accept)
            start = server.launches.add(request)
            pipe.send(server.launches.pending[start].button if config['signed_start'] else start)
            pipe.recv()
        finally:
            server.close()


def run(*, signed_start=False):
    if os.environ.get('OC_DISPOSABLE_TEST') != 'yes' or 'HERMES_HOME' in os.environ:
        raise RuntimeError('disposable standalone home required')
    with TemporaryDirectory() as folder:
        pem = Path(folder) / 'local.pem'
        with local_tls(export=pem), socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        origin = f'https://127.0.0.1:{port}'
        config = dict(
            bot_id='123456',
            bot_username='test_bot',
            signed_start=signed_start,
            origin=origin,
            listen='127.0.0.1',
            certificate=str(pem),
            private_key=str(pem),
        )
        tls = ssl.create_default_context(cafile=str(pem))
        auth = PrivateIdentity()
        auth.setUp()
        old = []
        markers = []
        ctx = multiprocessing.get_context('spawn')

        def post(key, action, value=None):
            conn = http.client.HTTPSConnection('127.0.0.1', port, context=tls, timeout=4)
            try:
                data = {'action': action}
                if value:
                    data['value'] = value
                if signed_start:
                    data['access'] = key
                    key = 'body'
                conn.request(
                    'POST',
                    '/input',
                    json.dumps(data),
                    {'Origin': origin, 'Content-Type': 'application/json', 'X-Private-Request': key},
                )
                response = conn.getresponse()
                body = response.read().decode()
                assert not any(m in body for m in markers)
                return response.status, body
            finally:
                conn.close()

        try:
            for point in ('before_claim', 'after_claim', 'after_delivery', 'clean'):
                pipe, child = ctx.Pipe()
                worker = ctx.Process(target=_worker, args=(child, config, auth.public))
                worker.start()
                child.close()
                try:
                    assert pipe.poll(12)
                    auth.start = pipe.recv()
                    auth.now = int(time.time())
                    marker = secrets.token_urlsafe(26)
                    markers.append(marker)
                    with closing(http.client.HTTPSConnection('127.0.0.1', port, context=tls, timeout=4)) as conn:
                        route = '/private?tgWebAppStartParam=' + auth.start if signed_start else '/private'
                        conn.request('GET', route)
                        page = conn.getresponse().read().decode()
                    button = re.search(r"render\(raw,'([^']+)'\)", page)[1]
                    for raw, prior_button, session in old:
                        assert post(raw, 'describe')[0] == 403
                        assert post(raw, 'describe', prior_button)[0] == 403
                        if signed_start:
                            assert post(raw, 'describe', button)[0] == 403
                        if session:
                            assert post(session, 'use', marker)[0] == 403
                    assert not pipe.poll(0.1)
                    launch = auth.launch(inline=not signed_start, query_id=point)
                    markers.append(launch)
                    session = None
                    if point != 'before_claim':
                        status, data = post(launch, 'describe', button)
                        assert status == 200
                        session = json.loads(data)['access']
                        markers.append(session)
                    if point == 'after_delivery':
                        assert post(session, 'use', marker) == (200, 'used')
                        assert pipe.poll(1) and pipe.recv() == 'consumed'
                        assert post(session, 'use', marker) == (200, 'inactive')
                    if point == 'clean':
                        assert post(session, 'cancel') == (200, 'cancelled')
                    assert not pipe.poll(0.1)
                    old.append((launch, button, session))
                    if point == 'clean':
                        pipe.send('stop')
                    else:
                        worker.kill()
                    worker.join(5)
                    assert worker.exitcode == (0 if point == 'clean' else -9)
                finally:
                    if worker.is_alive():
                        worker.kill()
                        worker.join(5)
                    pipe.close()
            for file in Path(folder).rglob('*'):
                if file.is_file():
                    assert not any(m.encode() in file.read_bytes() for m in markers)
            print(
                json.dumps(
                    dict(kills=3, rebinds=3, delivered_once=1, stale_deliveries=0, workspace_markers=0)
                )
            )
        finally:
            auth.doCleanups()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('--signed-start', action='store_true')
    run(signed_start=parser.parse_args().signed_start)
