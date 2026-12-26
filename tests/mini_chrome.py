"""Private surfaces on real disposable Chrome, local TLS + synthetic launch authority only."""

import http.client
import json
import ssl
import secrets
import socket
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.parse import urlencode
from unittest.mock import patch

from isolated_chrome import browser, server
from private_chrome import local_tls
from private_window import wait
from private_outcome_chrome import Site, finish_on_site
from original_engine.private_session import prompt
from test_private_identity import PrivateIdentity
from original_engine.private import Request
from original_engine.distribution import Distribution
from original_engine.task import Identity, Task
from original_engine.panel import Panel
from original_engine.telegram_private import MiniApp, verify


def check_late_launch(surface, case, task, tls, wire, sid, js):
    """The account became active before the user ever tapped the Telegram notice."""
    notices = []

    def post(message):
        notices.append(message)
        finish_on_site(wire, target, origin)
        return SimpleNamespace(ok=True)

    def present(request):
        request.deadline = min(request.deadline, time.monotonic() + 8)
        return surface.present(request, post)

    with server(Site, tls=tls) as origin:
        target = task.perform('open', url=origin + '/idle')['target']
        result = prompt(
            task, '42', {'origin': origin, 'purpose': 'login', 'kind': 'password',
                         'field': 'Primary', 'account': 'Example'}, present,
            proof={'origin': origin, 'expect': 'Dashboard', 'account': 'Example', 'seconds': 3},
        )
        assert result['success'] and result['site_result'] == 'verified' and result['submits'] == 0
        assert result['input_status'] == 'not_used' and result['storage'] == 'not_requested'
        assert len(notices) == 1 and not surface.launches.pending and task.pending is None
        case.start = notices[0].partition('?startapp=')[2].strip()
        case.now = int(time.time())
        signed = case.launch()
        assert verify(signed, '123456', case.now, public_key=case.public)[1] == case.start
        link = surface.origin + '/#' + urlencode({'tgWebAppData': signed})
        wire.call('Page.navigate', {'url': link}, sid)
        wait(lambda: js("document.querySelector('#scope')?.textContent.startsWith('Permintaan tidak tersedia.')"))
        assert js("!location.hash && document.querySelector('form').hidden && !document.querySelector('input').value")
        assert task.phase == 'active' and task.engine.target == target and Site.submissions == 0
        wire.call('Page.navigate', {'url': 'about:blank'}, sid)
        wait(lambda: js("location.href==='about:blank'"))


def run(runtime):
    with TemporaryDirectory() as folder:
        pem = Path(folder) / 'lab.pem'
        with (
            local_tls(export=pem) as (tls, pin),
            browser(local_cert_pin=pin) as lab,
            lab.task() as relay,
            server() as url,
        ):
            with socket.socket() as s:
                s.bind(('127.0.0.1', 0))
                port = s.getsockname()[1]
            origin = f'https://127.0.0.1:{port}'
            surface = MiniApp(
                dict(
                    bot_id='123456',
                    bot_username='test_bot',
                    origin=origin,
                    listen='127.0.0.1',
                    certificate=str(pem),
                    private_key=str(pem),
                )
            )
            case = PrivateIdentity()
            case.setUp()
            task = Task(
                Identity(Path(folder), '42', 'view', 'local', 'Default'),
                Distribution(runtime).python(),
                relay,
            )
            markers = []
            try:
                task.perform('open', url=url)
                task.perform('new_tab', url=url)
                target = task.engine.target
                tab = lab.control.call('Target.createTarget', dict(url='about:blank', newWindow=True))[
                    'targetId'
                ]
                sid = lab.control.call('Target.attachToTarget', dict(targetId=tab, flatten=True))['sessionId']

                def js(source):
                    response = lab.control.call(
                        'Runtime.evaluate', dict(expression=source, returnByValue=True), sid
                    )
                    return response.get('result', {}).get('value')

                def launch(req):
                    case.start = surface.launches.add(req)
                    case.now = int(time.time())
                    link = origin + '/#' + urlencode({'tgWebAppData': case.launch()})
                    lab.control.call('Page.navigate', dict(url=link), sid)
                    return case.start

                with patch(
                    'original_engine.telegram_private.verify',
                    side_effect=lambda s, b, n: verify(s, b, n, public_key=case.public),
                ):
                    with lab.task() as other:
                        check = Task(Identity(Path(folder), '42', 'late', 'local', 'Default'),
                                     Distribution(runtime).python(), other)
                        try:
                            check_late_launch(surface, case, check, tls, lab.control, sid, js)
                        finally:
                            check.stop()
                    for action in ['use', 'cancel', 'save', 'refresh', 'expired', 'other'] * 5:
                        marker = secrets.token_urlsafe(27)
                        markers.append(marker.encode())
                        accepted = []

                        def sink(dest, value, save):
                            assert value == marker and save == (action == 'save')
                            accepted.append(1)
                            return True

                        req = Request(case.d, lambda: case.d, sink, allow_save=True)
                        start = launch(req)
                        try:
                            wait(lambda: js("document.querySelector('form')?.hidden===false"))
                        except AssertionError:
                            print(
                                dict(
                                    round=len(markers),
                                    hasHash=js('!!location.hash'),
                                    state=req.status,
                                    unavailable=js(
                                        "document.querySelector('p')?.textContent==='Request unavailable'"
                                    ),
                                )
                            )
                            raise
                        assert js('!location.hash && !localStorage.length && !sessionStorage.length')
                        assert tab not in relay.owned_pages
                        js("document.querySelector('input').value=" + json.dumps(marker) + ';void(0)')
                        if action == 'refresh':
                            lab.control.call('Page.reload', {}, sid)
                            wait(lambda: req.status == 'cancelled')
                        else:
                            if action == 'expired':
                                req.deadline = time.monotonic() - 1
                            if action == 'other':
                                assert req.receive('unrelated', 'use', marker) == 'not_authorized'
                            submit = (
                                'cancel' if action == 'other' else 'use' if action == 'expired' else action
                            )
                            js("document.querySelector('[value=" + submit + "]').click()")
                            wait(lambda: req.done.is_set())
                            assert js(
                                "document.querySelector('input').value==='' && !localStorage.length && !sessionStorage.length"
                            )
                        assert len(accepted) == int(action in ('use', 'save'))
                        assert req.receive('42', 'use', marker) == 'inactive'
                        surface.launches.drop(start)
                    panel = Panel(task, '42')
                    start = launch(panel)
                    wait(lambda: js("document.querySelectorAll('section button').length===4"))
                    assert js("document.querySelector('form').hidden")
                    js("""Array.from(document.querySelectorAll('section button[data-action=select]'))
                        .find(button=>!button.textContent.includes('sasaran tugas')).click()""")
                    wait(lambda: panel.selected != 0)
                    assert task.engine.target == target
                    wait(lambda: js("document.querySelectorAll('section button').length===4"))
                    assert js(
                        "document.querySelector('button.selected').getAttribute('aria-pressed')==='true'"
                    )
                    assert js("document.querySelector('dl').textContent.includes('Pilihan')")
                    js("document.querySelectorAll('section button')[2].click()")
                    wait(lambda: task.phase == 'paused')
                    lab.control.call('Target.closeTarget', dict(targetId=tab))
                    wait(lambda: panel.controller.released)
                    assert task.phase == 'paused'
                    prior = panel.controller
                    wait(lambda: int(time.time()) > case.now)
                    case.now = int(time.time())
                    link = origin + '/#' + urlencode({'tgWebAppData': case.launch()})
                    tab = lab.control.call('Target.createTarget', dict(url='about:blank', newWindow=True))[
                        'targetId'
                    ]
                    sid = lab.control.call('Target.attachToTarget', dict(targetId=tab, flatten=True))[
                        'sessionId'
                    ]
                    lab.control.call('Page.navigate', dict(url=link), sid)
                    wait(lambda: js("document.querySelectorAll('section button').length===4"))
                    assert task.phase == 'paused' and task.engine.target == target
                    assert prior.receive('42', 'stop', dict(revision=panel.seq)) == 'inactive'
                    assert js("document.querySelectorAll('section button')[2].dataset.action==='resume'")
                    js("document.querySelectorAll('section button')[2].click()")
                    wait(lambda: task.phase == 'active')
                    assert task.engine.target == target
                    # A selected sibling closes. Do not silently choose a replacement.
                    (sibling,) = relay.owned_pages - {target}
                    lab.control.call('Target.closeTarget', dict(targetId=sibling))
                    wait(lambda: js("document.body.innerText.includes('Tab pilihan ditutup')"))
                    assert js("document.querySelectorAll('button.selected').length===0")
                    assert task.engine.target == target
                    js("document.querySelector('[data-action=pause]').click()")
                    wait(lambda: task.phase == 'paused')
                    wait(lambda: js("!!document.querySelector('[data-action=resume]')"))
                    prior = panel.controller

                    # Enter a genuine hidden state in another operator tab. A paused
                    # task and its target must survive, but no stale buttons or profile.
                    prior_pages = lab.pages()
                    lab.control.call('Target.activateTarget', dict(targetId=tab))
                    lab.control.call(
                        'Runtime.evaluate',
                        dict(
                            expression="window.open('about:blank#oc-other-tab','_blank','noopener');void 0",
                            userGesture=True,
                        ),
                        sid,
                    )
                    wait(lambda: len(lab.pages() - prior_pages) == 1)
                    (cover,) = lab.pages() - prior_pages
                    lab.control.call('Target.activateTarget', dict(targetId=cover))
                    wait(
                        lambda: js(
                            "document.hidden && document.querySelector('dl').hidden && !document.querySelector('section button')"
                        )
                    )
                    assert not js("document.querySelector('dl').textContent")
                    assert js("document.querySelector('time').hidden")
                    assert task.phase == 'paused' and task.engine.target == target
                    lab.control.call('Target.closeTarget', dict(targetId=cover))
                    lab.control.call('Target.activateTarget', dict(targetId=tab))
                    wait(lambda: js("!document.hidden && !!document.querySelector('[data-action=resume]')"))
                    assert panel.controller is prior and task.phase == 'paused'

                    # Preserve only this test panel's old callback capability in memory.
                    # Replay it over its real local HTTPS route after missing all heartbeats.
                    prior_access = start + '.' + surface.launches.pending[start].session
                    prior_revision = panel.seq

                    def delayed(action):
                        conn = http.client.HTTPSConnection(
                            '127.0.0.1', port, context=ssl.create_default_context(cafile=str(pem)), timeout=3
                        )
                        try:
                            conn.request(
                                'POST',
                                '/input',
                                json.dumps(dict(action=action, value=dict(revision=prior_revision))),
                                {
                                    'X-Private-Request': prior_access,
                                    'Origin': origin,
                                    'Content-Type': 'application/json',
                                },
                            )
                            response = conn.getresponse()
                            return response.status, response.read()
                        finally:
                            conn.close()

                    def network(offline):
                        lab.control.call(
                            'Network.emulateNetworkConditions',
                            dict(offline=offline, latency=0, downloadThroughput=-1, uploadThroughput=-1),
                            sid,
                        )

                    # Interrupt only the separate local UI target, never the machine network.
                    lab.control.call('Network.enable', {}, sid)
                    network(True)
                    wait(lambda: js("document.body.innerText.includes('Koneksi terputus')"))
                    assert js(
                        "!document.querySelector('section button') && document.querySelector('dl').hidden"
                    )
                    network(False)
                    assert task.phase == 'paused' and not prior.released
                    time.sleep(15.1)
                    for action in ('status', 'resume', 'stop'):
                        assert delayed(action) == (200, b'inactive')
                    assert panel.seq == prior_revision and task.phase == 'paused' and not prior.released
                    case.now = int(time.time())
                    link = origin + '/#' + urlencode({'tgWebAppData': case.launch()})
                    lab.control.call('Page.navigate', dict(url=link), sid)
                    wait(lambda: js("!!document.querySelector('[data-action=resume]')"))
                    assert panel.controller is not prior
                    assert delayed('resume')[0] == 403
                    assert prior.receive('42', 'resume', dict(revision=panel.seq)) == 'inactive'
                    lab.control.call('Target.closeTarget', dict(targetId=target))
                    wait(lambda: js("document.body.innerText.includes('Sasaran terputus')"))
                    assert js("document.querySelectorAll('section button').length===1")
                    assert task.phase == 'paused'
                    js("document.querySelector('[data-action=stop]').click()")
                    wait(lambda: task.phase == 'stopped')
                    assert panel.receive('42', 'resume', dict(revision=panel.seq)) == 'inactive'
                    surface.launches.drop(start)
                    assert panel.closed and task.panel is None
                findings = 0
                inspected = 0
                for f in list(lab.data.rglob('*')) + list(Path(folder).rglob('*')):
                    if not f.is_file() or f.is_symlink() or f.stat().st_size > 16000000:
                        continue
                    try:
                        data = f.read_bytes()
                    except OSError:
                        continue
                    inspected += 1
                    findings += int(any(m in data for m in markers))
                print(
                    json.dumps(
                        dict(
                            markers=len(markers),
                            interruptions=20,
                            unopened_launch_retired=True,
                            checked_files=inspected,
                            raw_marker_files=findings,
                            panel=True,
                            disconnected_paused=True,
                            reconnected=True,
                            ui_network_loss=True,
                            hidden_view_cleared=True,
                            expired_callbacks_rejected=3,
                            superseded_token_denied=True,
                            closed_selection=True,
                            closed_target=True,
                            final_stop=True,
                        )
                    )
                )
                assert not findings
            finally:
                surface.close()
                case.doCleanups()
                task.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
