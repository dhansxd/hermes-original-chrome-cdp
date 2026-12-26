"""V42: Chrome's Google Password Manager, synthetic input and disposable profiles only."""

import argparse
import json
import os
import secrets
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from channel_audit import file_scan
from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from private_window import edit_test_marker, wait
from profile_singleton_chrome import discover, identity, relay_window

from original_engine import password_offer
from original_engine.distribution import Distribution
from original_engine.native_surface import _reader, _frame
from original_engine.private import LocalForm
from original_engine.private_session import prompt
from original_engine.task import Identity, Task


class Site(Handler):
    submissions = 0

    def do_GET(self):
        if self.path not in ('/login', '/new', '/changed', '/late'):
            return self.send_error(404)
        # No field names: not even the synthetic marker is transmitted in the POST.
        mode = 'new-password' if self.path == '/new' else 'current-password'
        delay = 1600 if self.path == '/late' else 450
        change = "document.getElementById('username').value='Other';" if self.path == '/changed' else ''
        self.page(f"""<!doctype html><title>Local account</title>
            <form method="post" action="/done">
            <input id="username" autocomplete="username" value="Example">
            <input id="password" aria-label="Primary" type="password" autocomplete="{mode}">
            <button>Sign in</button></form>
            <script>
            const field=document.getElementById('password');
            field.oninput=()=>setTimeout(()=>{{ {change} field.form.requestSubmit(); }},{delay});
            </script>""".encode())

    def do_POST(self):
        if self.path != '/done' or self.headers.get('Content-Length') != '0':
            return self.send_error(400)
        Site.submissions += 1
        Site.sent = time.monotonic()
        self.page(b'<!doctype html><title>Local result</title><h1>Dashboard</h1><p aria-label="Account">Example</p>')

    def page(self, body):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def owner_form(client, request, action, marker):
    """The normal private page, in a different temporary process from the test site."""
    wire = client.control.call
    page = wire('Target.createTarget', dict(url='about:blank', newWindow=True))['targetId']
    try:
        sid = wire('Target.attachToTarget', dict(targetId=page, flatten=True))['sessionId']

        def js(source):
            return wire('Runtime.evaluate', dict(expression=source, returnByValue=True), sid)['result'].get('value')

        with LocalForm(request) as form:
            wire('Emulation.setDeviceMetricsOverride', dict(width=390, height=844, deviceScaleFactor=1, mobile=True), sid)
            form.open_private(lambda addr: wire('Page.navigate', dict(url=addr), sid))
            wait(lambda: js("document.querySelector('form')?.hidden===false"))
            assert js('document.documentElement.scrollWidth<=innerWidth')
            assert js("Array.from(document.querySelectorAll('form button:enabled'),n=>n.value).sort()") == sorted(
                ['use', request.manager, 'cancel']
            )
            label = 'Perbarui' if request.manager == 'google_update' else 'Simpan'
            assert js(f"document.querySelector('[value={request.manager}]').innerText.toLowerCase().includes('{label.lower()}')")
            assert js("document.querySelector('dl').innerText.includes('Google Password Manager')")
            edit_test_marker(client, sid, js, marker)
            assert js(f"document.querySelector('[value={action}]').click();true")
            wait(lambda: request.done.is_set())
            assert request.status == 'used'
            wait(lambda: js("document.querySelector('form').hidden && !document.querySelector('input').value"))
            assert js('!localStorage.length && !sessionStorage.length')
            assert request.receive('owner', action, marker) == 'inactive'
    finally:
        wire('Target.closeTarget', {'targetId': page})


def confirm_pending(task, lab, expected, account):
    target = task.engine.target
    wait(lambda: task.engine.surface.check(target) == 'native_dialog_pending')
    ax = _reader()
    try:
        ax.deadline = time.monotonic() + 1
        _, frame = _frame(task.engine.relay, target)
        assert password_offer._match(ax, lab.pid, frame, expected, account)
        assert not password_offer._match(ax, lab.pid, frame, expected, 'Mismatched')
    finally:
        ax.clear()


def exercise(task, lab, client, origin, choice, markers):
    def attempt(path, manager, action, marker, expected):
        markers.add(marker)
        old = Site.submissions
        target = task.perform('open', url=origin + path)['target']
        assert task.engine.surface.check(target) is None
        spec = dict(origin=origin, account='Example', kind='password', field='Primary',
                    purpose='signup' if path == '/new' else 'login', manager=manager)
        proof = dict(origin=origin, account='Example', expect='Dashboard', seconds=4)
        accepted = expected.endswith('_unverified')
        calls = []
        press = password_offer._press

        def present(request):
            assert task.engine.relay.private_phase and not task.engine.relay.clients
            assert request.receive('owner', 'save', marker) == 'invalid_action'
            owner_form(client, request, action, marker)

        def trace(ax, button):
            assert not calls and accepted and Site.submissions == old + 1
            calls.append(round(1000 * (time.monotonic() - Site.sent)))
            return press(ax, button)

        with patch.object(password_offer, '_press', trace):
            result = prompt(task, 'owner', spec, present, proof=proof if accepted else None)
        wait(lambda: Site.submissions == old + 1)
        assert marker not in json.dumps(result)
        print(json.dumps(dict(path=path, choice=action, storage=result['storage'], dispatch_ms=calls,
                              posts=Site.submissions, site=result['site_result'])), flush=True)
        assert result['storage'] == expected and len(calls) == int(accepted)
        assert target == task.engine.target
        if accepted:
            assert result['site_result'] == 'verified' and result['input_status'] == 'filled'
            assert task.engine.surface.check(target) is None
        else:
            assert result['site_result'] == 'not_verified'
            confirm_pending(task, lab, 'google_update' if path == '/new' else 'google_save',
                            'Other' if path == '/changed' else 'Example')
        assert Site.submissions == old + 1

    marker = secrets.token_urlsafe(21)
    if choice == 'cycle':
        attempt('/late', 'google_save', 'google_save', marker, 'google_save_unverified')
        attempt('/new', 'google_update', 'google_update', secrets.token_urlsafe(21), 'google_update_unverified')
        # The first marker now prompts Update, not Save. Never read the saved password.
        attempt('/new', 'google_update', 'use', marker, 'not_requested')
    elif choice == 'changed':
        attempt('/changed', 'google_save', 'google_save', marker, 'offer_mismatch')
    elif choice == 'mismatch':
        attempt('/login', 'google_update', 'google_update', marker, 'offer_mismatch')
    else:
        attempt('/login', 'google_save', 'use', marker, 'not_requested')


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--visible', action='store_true', required=True)
    parser.add_argument('--choice', choices=('use', 'mismatch', 'changed', 'cycle'), required=True)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'darwin' or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires a disposable Mac test home')
    python = Distribution(args.runtime.resolve()).python()
    markers = set()
    scans = []

    def audit(phase, *roots):
        report = file_scan(roots, markers)
        print(json.dumps(dict(phase=phase, markers=len(markers), **report)), flush=True)
        scans.append(report)

    def closed(root):
        if markers:
            audit('form_closed', root)

    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        server(Site, tls=tls) as origin,
        browser(after_close=closed, graceful=True) as client,
        browser(paired=True, local_cert_pin=pin, visible=True) as lab,
    ):
        assert client.pid != lab.pid and client.data != lab.data
        print(json.dumps(dict(browser=lab.control.call('Browser.getVersion')['product'])), flush=True)
        process = identity(lab)
        for view in discover(lab).values():
            assert lab.control.call('Target.closeTarget', {'targetId': view.anchor})['success']
        wait(lambda: not lab.pages())

        def check(session):
            task = Task(Identity(Path(folder).resolve(), 'owner', 'offer', 'local', 'Default'), python, session)
            try:
                exercise(task, lab, client, origin, args.choice, markers)
                audit('task_active', Path(folder), lab.data, client.data)
            finally:
                task.stop()

        relay_window(lab, process, 'Default', set(), probe=check)
        # Distinguish the active session from the post-cleanup sample. Keep all
        # unreadable counts, and finish the client shutdown scan before evaluating.
        time.sleep(1)
        audit('task_closed', Path(folder), lab.data, client.data)
    assert len(scans) == 3 and all(s['files_checked'] and not s['unreadable_files'] for s in scans)


if __name__ == '__main__':
    run()
