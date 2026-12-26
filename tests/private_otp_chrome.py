"""V27: keep an explicitly named OTP account bound until delivery on a disposable site."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from channel_audit import file_scan
from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.private_session import prompt
from original_engine.task import Identity, Task


class Site(Handler):
    posts = 0

    def do_POST(self):
        Site.posts += 1
        self.send_error(405)

    def do_GET(self):
        account = 'Other' if self.path == '/wrong' else 'Example'
        who = f'<p id="who" aria-label="Akun">{account}</p>'
        user = '<input type="hidden" autocomplete="username" value="Example">' if self.path == '/both' else ''
        if self.path == '/username':
            who = ''
            user = '<input aria-label="Account" autocomplete="username" value="Example" readonly>'
        final = 'Other' if self.path == '/wrong-result' else 'Example'
        html = f"""<!doctype html>{who}
          <form method="post">{user}<input autocomplete="one-time-code" aria-label="Code"></form>
          <script>
          window.accepted=0;
          document.querySelector('form').oninput=()=>{{
            window.accepted++;
            setTimeout(()=>document.body.innerHTML='<h1>Ready</h1><p aria-label="Account">{final}</p>',60);
          }};
          </script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(html)))
        self.end_headers()
        self.wfile.write(html)


def exercise(task, origin, marker, path, change, proof_only, expected):
    relay = task.engine.relay
    target = task.perform('open', url=origin + path)['target']
    spec = dict(origin=origin, purpose='verification', kind='otp', field='Code')
    if not proof_only:
        spec['account'] = 'Example'
    proof = dict(origin=origin, account='Example', expect='Ready', seconds=2)
    seen = []

    def js(expr):
        assert relay.private_phase and relay.private_observer and not relay.clients
        reply = relay.wire.call('Runtime.evaluate', dict(expression=expr, returnByValue=True),
                                relay.private_observer)
        assert 'exceptionDetails' not in reply
        return reply['result']['value']

    def present(request):
        assert not request.allow_save and request.describe()['seconds'] <= 90
        assert request.receive('owner', 'save', marker) == 'invalid_action'
        swap = "document.getElementById('who').textContent='Other'"
        if change == 'swap':
            js(swap)
        elif change == 'duplicate':
            js("""document.body.insertAdjacentHTML('beforeend','<p aria-label="Account">Other</p>');true""")
        elif change == 'remove':
            js("document.getElementById('who').remove();true")
        elif change == 'rerender':
            js("document.getElementById('who').outerHTML=document.getElementById('who').outerHTML;true")
        if change in ('late', 'late_remove'):
            check = relay.check_device
            changed = []

            def delay():
                check()
                if task._private_binding and not changed:
                    js(swap if change == 'late' else "document.getElementById('who').remove();true")
                    changed.append(True)

            with patch.object(relay, 'check_device', delay):
                outcome = request.receive('owner', 'use', marker)
            assert changed == [True]
        else:
            outcome = request.receive('owner', 'use', marker)
        assert request.receive('owner', 'use', marker) == 'inactive'
        if outcome != 'used':
            assert js("document.querySelector('[autocomplete=one-time-code]').value.length===0")
        seen.append((outcome, js('window.accepted'), request.describe()['account_hint']))

    try:
        result = prompt(task, 'owner', spec, present, proof=proof)
    except EngineError as exc:
        assert not seen and str(exc) == 'private_field_unavailable'
        status = 'before_prompt'
    else:
        assert marker not in json.dumps(result) and result['storage'] == 'not_requested'
        status = result['status']
    assert task.engine.target == target and not relay.private_phase and not task.pending
    assert ('account' in spec) != proof_only
    count = seen[0][1] if seen else 0
    valid = status == expected and count == int(expected in ('verified', 'account_mismatch'))
    if seen:
        valid &= seen[0][2] == 'E•••e'
    if not valid:
        print(json.dumps(dict(path=path, change=change, proof_only=proof_only, status=status, inputs=count)))
    return valid, count


def run(runtime):
    python = Distribution(runtime).python()
    markers, scans, checks = set(), [], []
    cases = [('/right', 'none', 'verified'), ('/both', 'none', 'verified'), ('/username', 'none', 'verified'),
             ('/wrong-result', 'none', 'account_mismatch'), ('/wrong', 'none', 'before_prompt'),
             ('/right', 'swap', 'destination_changed'), ('/both', 'swap', 'destination_changed'),
             ('/both', 'duplicate', 'destination_changed'), ('/both', 'late', 'expired'),
             ('/both', 'remove', 'destination_changed'), ('/both', 'late_remove', 'expired'),
             ('/both', 'rerender', 'verified')]

    def closed(home):
        report = file_scan((home, Path(root)), markers)
        assert report['files_checked'] and not report['unreadable_files']
        scans.append(report['files_checked'])

    with (TemporaryDirectory() as root, local_tls() as (tls, pin),
          browser(local_cert_pin=pin, after_close=closed, graceful=True) as lab, server(Site, tls=tls) as origin):
        for proof_only in (True, False):
            for path, change, expected in cases:
                with lab.task() as relay:
                    identity = Identity(Path(root), 'owner', 'challenge' + str(len(checks)), 'local', 'Default')
                    task = Task(identity, python, relay)
                    try:
                        marker = secrets.token_urlsafe(20)
                        markers.add(marker)
                        checks.append(exercise(task, origin, marker, path, change, proof_only, expected))
                    finally:
                        task.stop()
    assert len(markers) == len(checks) == 24 and len(scans) == 1 and not Site.posts
    print(json.dumps(dict(cases=len(checks), passed=sum(ok for ok, _ in checks),
                          inputs=sum(count for _, count in checks), posts=Site.posts, files=scans[0])))
    assert all(ok for ok, _ in checks)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
