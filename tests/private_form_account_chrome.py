"""V25/V26/V30: a stale username must not overrule the recipient shown on the form."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from channel_audit import file_scan
from isolated_chrome import browser, server
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.private_session import prompt
from original_engine.task import Identity, Task
from private_chrome import local_tls
from signup_chrome import Registration


CASES = {
    'none': 'used',
    'username': 'used',
    'label': 'used',
    'hidden': 'used',
    'rerender': 'used',
    'wrong': 'unavailable',
    'swap': 'destination_changed',
    'external': 'destination_changed',
    'lost': 'destination_changed',
    'added_key': 'destination_changed',
    'late': 'unconfirmed',
}


class Forms(Registration):
    def do_GET(self):
        parts = self.path.split('/')
        if len(parts) != 3 or parts[1] not in ('login', 'signup') or parts[2] not in CASES:
            return self.send_error(404)
        signup, change = parts[1] == 'signup', parts[2]
        hint = 'new-password' if signup else 'current-password'
        repeat = '<input aria-label="Repeat" type="password" autocomplete="new-password">' if signup else ''
        name = 'Other' if change == 'wrong' else 'Demo'
        display = f'<p aria-label="Akun" id="who">{name}</p>'
        user = '<input type="hidden" value="Demo" autocomplete="username">'
        if change == 'username':
            user = '<input aria-label="Account" value="Demo" autocomplete="username" readonly>'
            display = ''
        if change == 'label':
            user = '<input id="user" value="Demo" autocomplete="username">'
            display = '<label aria-label="Account" for="user">Username</label>'
        if change == 'hidden':
            display = '<p aria-label="Account" hidden>Other</p>'
        self.html(f"""
          {display if change == 'external' else ''}
          <form method="post" id="target">
            {user}{display if change != 'external' else ''}
            <input aria-label="Password" type="password" autocomplete="{hint}">{repeat}
          </form>
          <form method="post"><p aria-label="Account">Other</p>
            <input type="password" aria-label="Unrelated"></form>
          <script>
            window.events=0;
            document.oninput=()=>events++;
            document.onsubmit=e=>{{e.preventDefault();events+=100}};
          </script>""")


def exercise(task, origin, purpose, change, marker):
    relay = task.engine.relay
    target = task.perform('open', url=origin + '/' + purpose + '/' + change)['target']
    spec = dict(origin=origin, purpose=purpose, kind='password', account='Demo', field='Password')
    if purpose == 'signup':
        spec['confirmation'] = 'Repeat'
    received = []

    def js(expr):
        assert relay.private_phase and relay.private_observer and not relay.clients
        reply = relay.wire.call('Runtime.evaluate', dict(expression=expr, returnByValue=True),
                                relay.private_observer)
        assert 'exceptionDetails' not in reply
        return reply['result']['value']

    def present(request):
        swap = "document.querySelector('#who').textContent='Other';true"
        if change == 'late':
            check = relay.check_device
            changed = []

            def delay():
                check()
                if task._private_binding and not changed:
                    changed.append(js(swap))

            with patch.object(relay, 'check_device', delay):
                status = request.receive('test', 'use', marker)
            assert changed == [True]
        else:
            if change in ('swap', 'external'):
                assert js(swap)
            elif change == 'lost':
                assert js("document.querySelector('#who').remove();true")
            elif change == 'added_key':
                assert js("document.querySelector('#target input:last-child').name='otherEntry';true")
            elif change == 'rerender':
                assert js("const label=document.querySelector('#who');label.replaceWith(label.cloneNode(true));true")
            status = request.receive('test', 'use', marker)
        assert request.receive('test', 'use', marker) == 'inactive'
        assert js("!document.querySelector('[aria-label=Unrelated]').value")
        count = js("Array.from(document.querySelectorAll('#target [type=password]')).filter(n=>n.value).length")
        assert js('window.events') == count
        received.append((status, count))

    try:
        result = prompt(task, 'test', spec, present)
    except EngineError as exc:
        assert not received and str(exc) == 'private_field_unavailable'
    else:
        assert marker not in json.dumps(result) and result['storage'] == 'not_requested'
    assert task.engine.target == target and not relay.private_phase and not task.pending
    status, count = received[0] if received else ('unavailable', 0)
    good = CASES[change] == 'used'
    valid = status == CASES[change]
    valid &= count == ((2 if purpose == 'signup' else 1) if good else 0)
    print(json.dumps(dict(purpose=purpose, change=change, status=status, fields=count, passed=valid)))
    return valid


def run(runtime):
    python = Distribution(runtime).python()
    markers, scans, checks = set(), [], []

    def closed(home):
        report = file_scan((home, Path(root)), markers)
        assert report['files_checked'] and not report['unreadable_files']
        scans.append(report['files_checked'])

    with (TemporaryDirectory() as root, local_tls() as (tls, pin),
          browser(local_cert_pin=pin, after_close=closed, graceful=True) as lab, server(Forms, tls=tls) as origin):
        for purpose in ('login', 'signup'):
            for change in CASES:
                with lab.task() as relay:
                    task = Task(Identity(Path(root), 'test', purpose + change, 'local', 'Default'), python, relay)
                    try:
                        marker = secrets.token_urlsafe(21)
                        markers.add(marker)
                        checks.append(exercise(task, origin, purpose, change, marker))
                    finally:
                        task.stop()
    assert len(markers) == len(checks) == 2 * len(CASES) and len(scans) == 1 and not Forms.events
    print(json.dumps(dict(cases=len(checks), passed=sum(checks), posts=len(Forms.events), files=scans[0])))
    assert all(checks)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
