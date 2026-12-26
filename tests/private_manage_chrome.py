"""V32/V35: exercise the exact private storage controls in two disposable Chrome surfaces."""

import base64
import json
import secrets
import socket
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlencode

from isolated_chrome import browser, server
from original_engine.private import LocalForm
from original_engine.private_session import prompt
from original_engine.task import Task, Identity
from original_engine.telegram_private import MiniApp, verify
from original_engine.distribution import Distribution
from original_engine.vault import Vault
from private_chrome import local_tls
from private_outcome_chrome import Site
from private_storage_chrome import Memory
from private_window import covered, edit_test_marker, no_old_edits, wait
from test_private_identity import PrivateIdentity


def run(runtime, output=None):
    with TemporaryDirectory() as folder, ExitStack() as stack:
        root = Path(folder)
        pem = root / 'temp.pem'
        tls, pin = stack.enter_context(local_tls(export=pem))
        lab = stack.enter_context(browser(local_cert_pin=pin))
        origin = stack.enter_context(server(Site, tls=tls))
        relay = stack.enter_context(lab.task())
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            surface = 'https://127.0.0.1:' + str(s.getsockname()[1])
        app = MiniApp(
            dict(
                bot_id='123456',
                bot_username='test_bot',
                origin=surface,
                listen='127.0.0.1',
                certificate=str(pem),
                private_key=str(pem),
            )
        )
        stack.callback(app.close)
        auth = PrivateIdentity()
        auth.setUp()
        stack.callback(auth.doCleanups)
        stack.enter_context(
            patch(
                'original_engine.telegram_private.verify',
                side_effect=lambda raw, b, n: verify(raw, b, n, public_key=auth.public),
            )
        )
        memory = Memory()
        vault = Vault(root, memory)
        task = Task(Identity(root, '42', 'manage', 'local', 'Default'), Distribution(runtime).python(), relay)
        stack.callback(task.stop)
        spec = dict(
            origin=origin,
            account='Example',
            purpose='login',
            kind='password',
            field='Primary',
            label='Portal uji',
        )
        proof = dict(origin=origin, expect='Dashboard', account='Example', seconds=4)
        target = task.perform('open', url=origin + '/idle')['target']
        wire = lab.control
        events = []
        markers = []
        ref = other = None
        for channel, action, expected in (
            ('local', 'update', 'updated'),
            ('mini', 'delete', 'locked'),
            ('mini', 'update', 'updated'),
            ('local', 'delete', 'deleted'),
            ('mini', 'delete', 'not_found'),
        ):
            marker = secrets.token_urlsafe(21)
            markers.append(marker)
            memory.locked = expected == 'locked'

            def control(request):
                nonlocal ref, other
                assert relay.private_phase and not relay.clients and task.pending is request
                assert request.describe()['manage']
                current = vault.reference(request.destination, 'local', spec['label'])
                if ref is None:
                    ref = current
                    other = vault.reference(request.destination, 'local', 'Other')
                    assert vault.save(ref, 'test-only') == 'saved'
                    assert vault.save(other, 'separate') == 'saved'
                assert current == ref
                before = dict(memory.values)
                with ExitStack() as ui:
                    if channel == 'local':
                        form = ui.enter_context(LocalForm(request))
                        links = []
                        form.open_private(links.append)
                        address = links.pop()
                    else:
                        auth.start = app.launches.add(request)
                        ui.callback(app.launches.drop, auth.start)
                        auth.now = int(time.time())
                        address = surface + '/#' + urlencode({'tgWebAppData': auth.launch()})
                    pane = wire.call('Target.createTarget', dict(url='about:blank', newWindow=True))[
                        'targetId'
                    ]
                    ui.callback(wire.call, 'Target.closeTarget', dict(targetId=pane))
                    sid = wire.call('Target.attachToTarget', dict(targetId=pane, flatten=True))['sessionId']

                    def js(expr):
                        return wire.call('Runtime.evaluate', dict(expression=expr, returnByValue=True), sid)[
                            'result'
                        ].get('value')

                    def click(control):
                        wait(
                            lambda: js(f"!!document.querySelector('[value={control}]:not([hidden]):enabled')")
                        )
                        js(f"document.querySelector('[value={control}]').click()")

                    wire.call(
                        'Emulation.setDeviceMetricsOverride',
                        dict(width=360, height=740, deviceScaleFactor=1, mobile=True),
                        sid,
                    )
                    wire.call('Page.navigate', dict(url=address), sid)
                    wait(lambda: js("document.querySelector('form')?.hidden===false"))
                    assert pane not in relay.owned_pages
                    assert js(
                        "document.body.innerText.includes('Keychain Mac') && document.body.innerText.includes('Mac ini') && !location.hash"
                    )
                    click('manage')
                    click('prepare_delete')
                    wait(lambda: js("!document.querySelector('[value=delete]').hidden"))
                    click('back')
                    click('manage')
                    click('prepare_' + action)
                    wait(lambda: js(f"!document.querySelector('[value={action}]').hidden"))
                    assert request._approval
                    if action == 'update':
                        abandoned = secrets.token_urlsafe(21)
                        markers.append(abandoned)
                        edit_test_marker(lab, sid, js, abandoned)
                    with covered(lab, pane, sid, js):
                        assert request.status == 'waiting'
                    wait(lambda: js("!document.querySelector('form').hidden"))
                    assert request._approval is None
                    if action == 'update':
                        no_old_edits(js)
                    assert js(f"""!document.querySelector('input').value &&
                        document.querySelector('[value={action}]').disabled""")
                    click('manage')
                    click('prepare_' + action)
                    wait(lambda: js(f"!document.querySelector('[value={action}]').hidden"))
                    assert memory.values == before and request.status == 'waiting'
                    assert js('document.documentElement.scrollWidth<=innerWidth')
                    if action == 'update':
                        no_old_edits(js)
                        edit_test_marker(lab, sid, js, marker)
                        assert js("document.querySelector('input').type==='password'")
                    else:
                        assert js("document.querySelector('input').disabled")
                    assert marker not in js('document.documentElement.outerHTML')
                    assert marker not in js('document.body.innerText')
                    if output and channel == 'local':
                        png = base64.b64decode(
                            wire.call('Page.captureScreenshot', dict(format='png'), sid)['data']
                        )
                        (output / (action + '.png')).write_bytes(png)
                    click(action)
                    wait(lambda: request.done.is_set())
                    wait(
                        lambda: js(
                            "document.querySelector('form').hidden && !document.querySelector('input').value && !document.querySelector('dl').innerText.trim()"
                        )
                    )
                    wait(
                        lambda: js(
                            "document.querySelector('#scope').innerText.includes('Situs tidak diubah')"
                        )
                    )
                    assert js('!localStorage.length && !sessionStorage.length')
                    assert request.receive('42', 'delete', {}) == 'inactive'
                    return request.status

            response = prompt(task, '42', spec, control, vault=vault, proof=proof)
            assert response == dict(
                success=False,
                executor='independent',
                storage=expected,
                status='storage_only',
                input_status='not_requested',
                site_result='not_attempted',
                submits=0,
            ), (channel, action, response.get('status'))
            assert marker not in json.dumps(response) and memory.values[other] == 'separate'
            if expected == 'updated':
                assert memory.values[ref] == marker
            if expected in ('deleted', 'not_found'):
                assert ref not in memory.values
            assert task.phase == 'active' and task.engine.target == target
            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
            try:
                assert wire.call(
                    'Runtime.evaluate',
                    dict(
                        expression="document.querySelector('[type=password]').value===''", returnByValue=True
                    ),
                    sid,
                )['result']['value']
            finally:
                wire.call('Target.detachFromTarget', dict(sessionId=sid))
            events.append(expected)
        assert memory.ops == ['add', 'add', 'update', 'delete', 'update', 'delete', 'delete']
        assert Site.submissions == 0 and Site.loaded == 0
        assert not any(m.encode() in p.read_bytes() for m in markers for p in root.rglob('*') if p.is_file())
        print(
            json.dumps(
                dict(
                    choices=events,
                    back=5,
                    other_preserved=True,
                    site_changes=0,
                    workspace_markers=0,
                    backend='memory',
                    revoked_on_return=len(events),
                    local=2,
                    mini=3,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
