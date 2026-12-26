"""V25/V42: Chrome's Google Password Manager, synthetic input and disposable profiles only."""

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

from original_engine import native_surface, password_offer
from original_engine.continuity import observe_attached
from original_engine.distribution import Distribution
from original_engine.native_surface import _reader, _frame
from original_engine.panel import Panel
from original_engine.private import LocalForm
from original_engine.private_session import private_page, prompt
from original_engine.task import Identity, Task


class Site(Handler):
    submissions = 0
    expected = None
    checks = []

    def do_GET(self):
        if self.path == '/start':
            return self.page(b'<!doctype html><title>Local account</title>')
        if self.path == '/return':
            # No script, initial values, cookies or other source of autofill.
            return self.page(b"""<!doctype html><title>Local account</title>
                <form method="post" action="/check">
                <input id="username" name="username" autocomplete="username" required>
                <input id="password" name="password" type="password" autocomplete="current-password" required>
                <button id="login">Sign in</button></form>""")
        if self.path not in ('/login', '/new', '/changed', '/late'):
            return self.send_error(404)
        # Offer generation never sends the marker. Only /return has named fields.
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
        if self.path == '/check':
            size = int(self.headers.get('Content-Length', '0'))
            # Only the isolated test site validates the one-use synthetic account.
            # No submitted value is logged, returned or retained.
            expected, Site.expected = Site.expected, None
            accepted = bool(expected and 0 < size < 128 and secrets.compare_digest(
                self.rfile.read(size), b'username=Example&password=' + expected
            ))
            Site.checks.append(accepted)
            if not accepted:
                return self.send_error(403)
            return self.page(b'<!doctype html><h1>Signed in</h1><p aria-label="Account">Example</p>')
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


def return_login(task, origin, *, expect_fill):
    """Click only the login button in the private test task, not an autofill picker."""
    assert origin.startswith('https://127.0.0.1:')
    old = len(Site.checks)
    target = task.perform('open', url=origin + '/start')['target']
    proof = dict(origin=origin, account='Example', expect='Signed in', seconds=4)
    with private_page(task) as (relay, sid, owned):
        assert owned == target and relay.private_phase and not relay.clients
        task.guard()
        wire = relay.wire.call
        url = origin + '/return'
        wire('Page.navigate', {'url': url}, sid)

        def locate():
            # Only public button geometry and the browser's autofill state. Never read field values.
            script = """(() => {
                if(location.href!==%s || document.readyState!=='complete')return;
                const b=document.getElementById('login');
                if(!b || b.form.action!==location.origin+'/check' || b.form.method!=='post')return;
                const r=b.getBoundingClientRect(), x=r.left+r.width/2,y=r.top+r.height/2;
                if(document.elementFromPoint(x,y)!==b)return;
                return {x,y,filled:document.querySelectorAll('input:autofill').length};
            })()""" % json.dumps(url)
            return wire('Runtime.evaluate', dict(expression=script, returnByValue=True), sid)['result'].get('value')

        wait(locate)
        end = time.monotonic() + 3
        while time.monotonic() < end:
            info = locate()
            assert info
            if info['filled']:
                if not expect_fill or info['filled'] == 2:
                    break
            time.sleep(0.05)
        print(json.dumps(dict(profile=task.identity.profile, autofilled=info['filled'])), flush=True)
        assert info['filled'] == (2 if expect_fill else 0)
        if not expect_fill:
            assert len(Site.checks) == old
            return
        task.guard()
        assert locate() == info and relay.private_phase and not relay.clients
        for event in ('mousePressed', 'mouseReleased'):
            wire('Input.dispatchMouseEvent', dict(type=event, x=info['x'], y=info['y'],
                                                  button='left', clickCount=1), sid)
        result = observe_attached(task, relay, sid, proof)
        assert result['site_result'] == 'verified' and Site.checks[old:] == [True]

    def unexpected(_):
        raise AssertionError('duplicate input after successful login')

    spec = dict(origin=origin, account='Example', kind='password', purpose='login', field='Primary')
    already = prompt(task, 'owner', spec, unexpected, proof=proof)
    assert already['site_result'] == 'verified' and already['input_status'] == 'not_requested'
    wrong = prompt(task, 'owner', dict(spec, account='Other'), unexpected, proof=dict(proof, account='Other'))
    assert wrong['site_result'] == 'account_mismatch' and wrong['input_status'] == 'not_requested'
    assert task.engine.target == target and len(Site.checks) == old + 1
    print(json.dumps(dict(check=old + 1, matched=True, account_verified=True, wrong_refused=True,
                          new_input=False)), flush=True)


def exercise(task, lab, client, origin, choice, markers):
    def attempt(path, manager, action, marker, expected, *, interrupt=None):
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
            calls.append(round(1000 * (time.monotonic() - Site.sent)))
            assert len(calls) == 1 and accepted and Site.submissions == old + 1
            return press(ax, button)

        blocked = native_surface._blocked
        overlaps = 0

        def observe(ax, root, pid, **kwargs):
            nonlocal overlaps
            result = blocked(ax, root, pid, **kwargs)
            if result and kwargs.get('match_alert') is not None:
                assert pid == lab.pid
                overlaps += 1
            return result

        with patch.object(password_offer, '_press', trace), patch.object(native_surface, '_blocked', observe):
            if interrupt:
                # Deliver a real panel command at a deterministic boundary: Chrome
                # has exposed the same Update controls twice, but no press has run.
                control = Panel(task, 'owner', revoke=lambda _: None).bind(1, 1)
                match = password_offer._match
                replies = []
                matches = 0

                def settled(*args):
                    nonlocal matches
                    found = match(*args)
                    if found:
                        matches += 1
                        if matches == 2:
                            replies.append(control.receive('owner', interrupt, {'revision': 0}))
                    return found

                with patch.object(password_offer, '_match', settled):
                    result = prompt(task, 'owner', spec, present)
                phase = 'paused' if interrupt == 'pause' else 'stopped'
                assert replies == [phase] and task.phase == phase and not calls
                print(json.dumps(dict(interrupt=interrupt, phase=phase, matches=matches)), flush=True)
            else:
                result = prompt(task, 'owner', spec, present, proof=proof if accepted else None)
        wait(lambda: Site.submissions == old + 1)
        assert marker not in json.dumps(result)
        print(json.dumps(dict(path=path, choice=action, storage=result['storage'], dispatch_ms=calls, links=overlaps,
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
    if choice in ('retain_save', 'retain_update'):
        assert marker not in markers and Site.expected is None
        first = choice == 'retain_save'
        operation = 'google_save' if first else 'google_update'
        attempt('/late' if first else '/new', operation, operation, marker, operation + '_unverified')
        Site.expected = marker.encode()
    elif choice.startswith('keep-'):
        assert marker not in markers and Site.expected and Site.expected != marker.encode()
        mode = choice.removeprefix('keep-')
        if mode == 'use':
            attempt('/new', 'google_update', 'use', marker, 'not_requested')
        elif mode == 'mismatch':
            attempt('/new', 'google_save', 'google_save', marker, 'offer_mismatch')
        else:
            assert mode in ('pause', 'stop')
            attempt('/new', 'google_update', 'google_update', marker, 'offer_unconfirmed', interrupt=mode)
    elif choice == 'cycle':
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
    parser.add_argument('--choice', required=True, choices=(
        'use', 'mismatch', 'changed', 'cycle', 'retention', 'restart-save', 'restart-update',
        'keep-use', 'keep-mismatch', 'keep-pause', 'keep-stop',
    ))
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

    def run_stages(current, stages):
        process = identity(current)
        views = discover(current)
        anchors = {view.anchor for view in views.values()}
        if not restart:
            for anchor in anchors:
                assert current.control.call('Target.closeTarget', {'targetId': anchor})['success']
            wait(lambda: not current.pages())
            anchors.clear()

        def check(session):
            task = Task(Identity(Path(folder).resolve(), 'owner', stage, 'local', profile), python, session)
            try:
                if stage in ('after_save', 'after_update', 'peer', 'empty'):
                    return_login(task, origin, expect_fill=stage in ('after_save', 'after_update'))
                else:
                    exercise(task, current, client, origin, stage, markers)
                audit('task_active', Path(folder), current.data, client.data)
            finally:
                task.stop()

        for stage in stages:
            profile = 'Profile 1' if stage == 'peer' else 'Default'
            relay_window(current, process, profile, anchors, probe=check)

    def reopened(fresh):
        assert fresh.data == lab.data and fresh.pid not in (client.pid, lab.pid)
        assert len(scans) == len(stages) + 2 and Site.expected
        print(json.dumps(dict(new_process=True, same_test_root=True)), flush=True)
        run_stages(fresh, ('peer', 'after_save' if args.choice == 'restart-save' else 'after_update'))
        count = len(markers)
        assert Site.submissions == count and Site.checks == [True] * count and not Site.expected

    restart = args.choice.startswith('restart-')
    lifecycle = dict(reopen_pair=reopened, graceful=True,
                     after_close=lambda root: audit('manager_closed', root)) if restart else {}
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        server(Site, tls=tls) as origin,
        browser(after_close=closed, graceful=True) as client,
        browser(paired=True, local_cert_pin=pin, visible=True, **lifecycle) as lab,
    ):
        assert client.pid != lab.pid and client.data != lab.data
        print(json.dumps(dict(browser=lab.control.call('Browser.getVersion')['product'])), flush=True)
        if restart:
            stages = ('retain_save',) if args.choice == 'restart-save' else ('retain_save', 'after_save', 'retain_update')
        elif args.choice == 'retention':
            stages = ('retain_save', 'after_save', 'retain_update', 'peer', 'after_update')
        elif args.choice.startswith('keep-'):
            stages = ('retain_save', args.choice, 'after_save')
        elif args.choice == 'cycle':
            stages = (args.choice,)
        else:
            stages = (args.choice, 'empty')
        run_stages(lab, stages)
        if args.choice == 'retention':
            assert Site.submissions == 2 and Site.checks == [True, True] and not Site.expected
        elif args.choice.startswith('keep-'):
            assert Site.submissions == 2 and Site.checks == [True] and not Site.expected
        elif 'empty' in stages:
            assert Site.submissions == 1 and not Site.checks
        # Distinguish the active session from the post-cleanup sample. Keep all
        # unreadable counts, and finish the client shutdown scan before evaluating.
        time.sleep(1)
        audit('task_closed', Path(folder), lab.data, client.data)
    assert len(scans) == len(stages) + (6 if restart else 2)
    assert all(s['files_checked'] and not s['unreadable_files'] for s in scans)


if __name__ == '__main__':
    run()
