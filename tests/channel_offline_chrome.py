"""Loss of the local HTTPS input service. No bot, real accounts or host-wide network changes."""

import json
import secrets
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlencode

from isolated_chrome import browser, server
from original_engine.channels import Channels
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.task import Task, Identity
from original_engine.telegram_private import verify
from private_chrome import local_tls
from private_outcome_chrome import Site
from private_window import wait
from test_private_identity import PrivateIdentity


def run(runtime):
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        pem = root / 'temporary.pem'
        python = Distribution(runtime).python()
        auth = PrivateIdentity()
        auth.setUp()
        results = []
        samples = []
        with (
            local_tls(export=pem) as (tls, pin),
            browser(local_cert_pin=pin) as lab,
            server(Site, tls=tls) as origin,
            ThreadPoolExecutor(1) as worker,
            patch(
                'original_engine.telegram_private.verify',
                side_effect=lambda s, b, n: verify(s, b, n, public_key=auth.public),
            ),
        ):
            for case in ('delivery_failed', 'delivery_error', 'status_error', 'shutdown', 'cancel'):
                notices = Queue()
                marker = secrets.token_urlsafe(24)
                samples.append(marker)

                def post(message):
                    notices.put(message)
                    if case in ('delivery_error', 'status_error'):
                        raise OSError(marker)
                    return SimpleNamespace(ok=case != 'delivery_failed')

                with socket.socket() as temp:
                    temp.bind(('127.0.0.1', 0))
                    port = temp.getsockname()[1]
                surface = f'https://127.0.0.1:{port}'
                config = dict(
                    bot_id='123456',
                    bot_username='test_bot',
                    owner_id='42',
                    origin=surface,
                    listen='127.0.0.1',
                    certificate=str(pem),
                    private_key=str(pem),
                )
                channel = Channels(lambda: config, post)
                with lab.task() as relay:
                    task = Task(Identity(root, '42', case, 'local', 'Default'), python, relay)
                    target = task.perform('open', url=origin + '/idle')['target']
                    form = dict(
                        origin=origin, account='Example', purpose='login', kind='password', field='Primary'
                    )
                    proof = dict(origin=origin, account='Example', expect='Dashboard', seconds=7)

                    def request():
                        try:
                            answer = channel.run(
                                task,
                                proof if case == 'status_error' else form,
                                platform='telegram',
                                actor='42',
                                chat_id='42',
                                chat_type='dm',
                                observe=case == 'status_error',
                            )
                            assert marker not in str(answer)
                            return answer['status']
                        except EngineError as err:
                            return str(err)
                        except Exception:
                            return 'raw_exception'

                    try:
                        call = worker.submit(request)
                        notice = notices.get(timeout=6)
                        assert marker not in notice
                        auth.start = notice.partition('?startapp=')[2]
                        assert auth.start and notices.empty()
                        app = channel._app
                        if case in ('shutdown', 'cancel'):
                            auth.now = int(time.time())
                            link = surface + '/#' + urlencode(dict(tgWebAppData=auth.launch()))
                            tab = lab.control.call(
                                'Target.createTarget', dict(url='about:blank', newWindow=True)
                            )['targetId']

                            def js(identifier, source):
                                wire = lab.control.call
                                sid = wire('Target.attachToTarget', dict(targetId=identifier, flatten=True))[
                                    'sessionId'
                                ]
                                try:
                                    return wire(
                                        'Runtime.evaluate', dict(expression=source, returnByValue=True), sid
                                    )['result'].get('value')
                                finally:
                                    wire('Target.detachFromTarget', dict(sessionId=sid))

                            js(tab, 'location.href=' + json.dumps(link) + ';void 0')
                            wait(lambda: js(tab, "document.querySelector('form')?.hidden===false"))
                            assert tab not in relay.owned_pages
                            js(tab, "document.querySelector('input').value=" + json.dumps(marker) + ';void 0')
                            if case == 'shutdown':
                                channel.close()
                                wait(
                                    lambda: js(
                                        tab,
                                        "document.querySelector('form').hidden && document.querySelector('input').value===''",
                                    )
                                )
                                assert js(tab, "document.body.innerText.includes('Koneksi terputus')")
                            else:
                                js(tab, "document.querySelector('[value=cancel]').click()")
                                wait(lambda: js(tab, "document.body.innerText.includes('Dibatalkan')"))
                            assert js(tab, '!location.hash && !localStorage.length && !sessionStorage.length')
                            assert js(
                                target, "document.querySelector('input[type=password]').value.length===0"
                            )
                            lab.control.call('Target.closeTarget', dict(targetId=tab))
                        status = call.result(timeout=8)
                        assert marker not in status
                        results.append(status)
                        assert not app.launches.pending and task.pending is None and task.panel is None
                        assert task.engine.target == target and notices.empty()
                    finally:
                        channel.close()
                        task.stop()
        auth.doCleanups()
        assert not Site.submissions
        for path in root.rglob('*'):
            if path.is_file():
                assert all(marker.encode() not in path.read_bytes() for marker in samples)
        print(
            json.dumps(dict(states=results, submits=Site.submissions, markers=len(samples), workspace_hits=0))
        )
        assert results == ['channel_offline'] * 4 + ['cancelled']


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
