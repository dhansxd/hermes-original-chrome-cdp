"""V25/V35. An unresolved private delivery must not restore the ordinary engine or web socket."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from isolated_chrome import browser, server, Handler
from private_chrome import local_tls
from original_engine.continuity import wait_for
from original_engine.private_session import prompt
from original_engine.distribution import Distribution
from original_engine.task import Identity, Task
from original_engine.harness import EngineError


class Step(Handler):
    def do_GET(self):
        page = '<h1>Ready</h1><p aria-label="Account">Example</p>'
        if self.path != '/public':
            page += '<form method="post"><input aria-label="Primary" type="password"></form>'
        if self.path == '/residual':
            page += """<script>document.querySelector('input').oninput=e=>e.target.hidden=true;</script>"""
        if self.path == '/revealed':
            page += """<script>document.querySelector('input').oninput=e=>e.target.type='text';</script>"""
        if self.path == '/otp':
            page = """<h1>Ready</h1><p aria-label="Account">Example</p>
                <form method="post"><input aria-label="Code" autocomplete="section-task one-time-code"></form>"""
        body = ('<!doctype html>' + page).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as space,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Step, tls=tls) as origin,
    ):
        root = Path(space).resolve()
        marker = secrets.token_urlsafe(17)
        denied = 0

        def reject(code, fn):
            nonlocal denied
            try:
                fn()
            except EngineError as exc:
                assert str(exc) == code, str(exc)
            else:
                raise AssertionError('unprotected operation')
            denied += 1

        for mode in ('fresh', 'proof', 'expired', 'residual', 'otp', 'revealed'):
            with lab.task() as relay:
                task = Task(Identity(root, 'chat', mode, 'local', 'Default'), python, relay)
                try:
                    target = task.perform('open', url=origin + '/' + mode)['target']
                    proof = dict(origin=origin, account='Example', expect='Ready', seconds=1)
                    spec = dict(
                        origin=origin, account='Example', field='Primary', purpose='login', kind='password'
                    )
                    if mode == 'otp':
                        spec.update(field='Code', purpose='verification', kind='otp')

                    def present(request):
                        assert not relay.clients and relay.private_phase
                        assert request.receive('owner', 'use', marker) == 'used'

                    slow = mode in ('expired', 'residual', 'otp', 'revealed')
                    outcome = prompt(task, 'owner', spec, present, proof=proof if slow else None)
                    assert outcome['site_result'] == ('expired' if slow else 'not_verified'), mode
                    assert not relay.clients and task.engine.proc is None
                    try:
                        with connect(relay.url, proxy=None) as ws:
                            # No CDP command or access to the document; only verify handshake closure.
                            ws.recv(timeout=0.5)
                    except ConnectionClosed:
                        pass
                    except TimeoutError:
                        raise AssertionError('public client still connected after ' + mode) from None
                    else:
                        raise AssertionError('unexpected event on a held target')
                    summary = task.perform('inspect')
                    assert summary['state'] == dict(interruption='private_pending')
                    assert not relay.clients and task.engine.proc is None
                    assert marker not in json.dumps([summary, outcome])
                    reject('private_pending', lambda: task.perform('capabilities'))
                    reject('private_pending', lambda: task.perform('inspect', target='substitute'))
                    reject('private_pending', lambda: task.perform('new_tab', url=origin + '/public'))
                    reject('private_pending', lambda: task.engine.__enter__())
                    reject(
                        'private_destination_changed', lambda: wait_for(task, dict(proof, account='Other'))
                    )
                    assert relay.owned_pages == {target}
                    if mode == 'fresh':
                        reject(
                            'invalid_navigation', lambda: task.perform('open', url='data:text/html,changed')
                        )
                        assert task.perform('open', url=origin + '/public')['target'] == target
                    else:
                        # The separate user navigates their own tab. Only fresh evidence can release it.
                        sid = lab.control.call('Target.attachToTarget', dict(targetId=target, flatten=True))[
                            'sessionId'
                        ]
                        lab.control.call('Page.navigate', dict(url=origin + '/public'), sid)
                        lab.control.call('Target.detachFromTarget', dict(sessionId=sid))
                        result = wait_for(task, dict(proof, seconds=4), interval=0.12)
                        assert result['success'] and not result['submits']
                    assert task.phase == 'active' and not relay.private_residue
                    assert task.perform('inspect')['state']['elements'] == 0
                    assert task.engine.target == target
                finally:
                    task.stop()
        assert not any(marker.encode() in p.read_bytes() for p in root.rglob('*') if p.is_file())
        print(
            json.dumps(
                dict(
                    cases=6,
                    websocket_denials=6,
                    blocked_operations=denied,
                    fresh_navigations=1,
                    evidence_only_resumes=5,
                    marker_files=0,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
