"""V45/V47: panel and live layout must retire at the original server deadline."""

import json
import os
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode

from channel_audit import file_scan
from isolated_chrome import browser, server
from private_chrome import local_tls
from private_window import wait
from reading_chrome import Page
from telegram_visibility import mini_lab

from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.task import Identity, Task

CLEARED = """!document.querySelector('section button') &&
    !document.querySelector('dl').textContent && document.querySelector('time').hidden &&
    !document.querySelector('canvas')?.width && !document.querySelector('figcaption')?.textContent"""


def exercise(app, identity, phone, task, case, grants, signatures):
    wire = phone.control.call
    before = phone.pages()
    viewer = wire('Target.createTarget', {'url': 'about:blank', 'newWindow': True})['targetId']
    gate = threading.Event()
    release = threading.Event()
    calls, late = [], []
    try:
        sid = wire('Target.attachToTarget', {'targetId': viewer, 'flatten': True})['sessionId']
        wire('Emulation.setDeviceMetricsOverride', {
            'width': 390, 'height': 844, 'deviceScaleFactor': 1, 'mobile': True,
        }, sid)

        def js(source):
            reply = wire('Runtime.evaluate', {'expression': source, 'returnByValue': True}, sid)
            assert 'exceptionDetails' not in reply
            return reply['result'].get('value')

        live = case != 'status_only'
        panel = Panel(task, '42', ttl=2, revoke=app.launches.revoke if live else None)
        delayed = 'status' if not live else case
        deadline = panel.deadline
        identity.start = app.launches.add(panel)
        identity.now = int(time.time())
        launch = identity.launch()
        signatures.append(parse_qs(launch)['signature'][0])
        address = app.origin + '/#' + urlencode({'tgWebAppData': launch})
        assert app._server.server_address[0] == '127.0.0.1'

        class Delayed(app._server.RequestHandlerClass):
            operation = ''

            def _input(self):
                body = super()._input()
                self.operation = body['action']
                calls.append(self.operation)
                if task.clock() >= deadline:
                    late.append(self.operation)
                return body

            def _reply(self, status, body='', nonce=None):
                if self.operation == 'describe' and status == 200:
                    grants.append(json.loads(body)['access'].rsplit('.', 1)[-1])
                # Delay delivery only. The real controller already produced its response.
                count = 2 if delayed in ('status', 'preview') else 1
                if self.operation == delayed and calls.count(delayed) == count:
                    assert status == 200 and task.clock() < deadline
                    if case == 'preview':
                        assert json.loads(body)['boxes']
                    gate.set()
                    assert release.wait(4)
                return super()._reply(status, body, nonce)

        with patch.object(app._server, 'RequestHandlerClass', Delayed):
            wire('Page.navigate', {'url': address}, sid)
            if case != 'describe':
                wait(lambda: js("document.querySelectorAll('[data-action=select]').length===2"))
                if live:
                    wait(lambda: js("document.querySelector('canvas')?.width===900"))
                assert js("window.oldStop=document.querySelector('[data-action=stop]');!!oldStop")
            if case == 'resync':
                wire('Network.enable', {}, sid)
                for offline in (True, False):
                    wire('Network.emulateNetworkConditions', {
                        'offline': offline, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1,
                    }, sid)
                    if offline:
                        wait(lambda: js("document.body.innerText.includes('Koneksi terputus')"))
                        assert js(CLEARED)
            if case in ('pause', 'stop'):
                js('const wall=Date.now;Date.now=()=>wall()-60000;void 0')
                time.sleep(max(0, deadline - 0.55 - task.clock()))
                js(f"document.querySelector('[data-action={case}]').click();void 0")
            assert gate.wait(3), (case, calls)
            time.sleep(max(0, deadline + 0.15 - task.clock()))
            assert panel.status == 'inactive' and panel.deadline == deadline
            hidden = js(CLEARED)
            release.set()
            time.sleep(0.18)
            cleared = js(CLEARED)
            text = 'Tugas dihentikan.' if case == 'stop' else 'Akses panel berakhir.'
            message = js(f"document.querySelector('#scope').textContent.startsWith({json.dumps(text)})")
            js("window.oldStop?.click();void 0")
            time.sleep(0.1)
            assert task.phase == {'pause': 'paused', 'stop': 'stopped'}.get(case, 'active')
            assert calls.count('stop') == int(case == 'stop') + late.count('stop')
            assert calls.count('pause') == int(case == 'pause')
            return [hidden, cleared, message, len(late)]
    finally:
        release.set()
        wire('Target.closeTarget', {'targetId': viewer})
        wait(lambda: phone.pages() == before)


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable host required')
    python = Distribution(runtime).python()
    results, scanned = {}, {}
    grants, signatures = [], []

    def after_close(home):
        if grants and signatures:
            scanned.update(file_scan((home,), grants, spent={'telegram': signatures}))

    with (
        mini_lab(after_close=after_close, graceful=True) as (app, identity, phone),
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Page, tls=tls) as site,
        TemporaryDirectory() as root,
    ):
        before = lab.pages()
        for case in ('status', 'preview', 'describe', 'pause', 'stop', 'resync', 'status_only'):
            with lab.task() as relay:
                task = Task(Identity(Path(root), 'chat', case, 'local', 'Default'), python, relay)
                try:
                    task.perform('open', url=site + '/a')
                    task.perform('new_tab', url=site + '/b')
                    results[case] = exercise(app, identity, phone, task, case, grants, signatures)
                finally:
                    task.stop()
                    if case == 'status_only':
                        app.launches.drop(identity.start)
            assert lab.pages() == before and not app.launches.pending
    assert len(set(grants)) == len(grants) == len(set(signatures)) == len(results)
    assert scanned['files_checked'] and not scanned['unreadable_files']
    print(json.dumps(results))
    print(json.dumps({'session_grants': len(grants), **scanned}))
    assert all(r == [True, True, True, 0] for r in results.values()), 'expired panel still visible or sending'
    # Functional assertions and the V35 release decision are distinct.
    if scanned['spent_launch']['telegram']['found']:
        print('V35: GAGAL (jejak pembuka panel uji)')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
