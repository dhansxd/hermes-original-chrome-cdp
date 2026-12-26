"""Private input -> same attachment outcome, without a second tool command or submitting code."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from private_window import wait
from test_receipt import Store
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.private_session import prompt
from original_engine.vault import Vault


class Site(Handler):
    loaded = 0
    submissions = 0

    def do_POST(self):
        Site.submissions += 1
        self.send_error(405)

    def do_GET(self):
        if self.path in ('/done', '/wrong'):
            Site.loaded += 1
            who = 'Example' if self.path == '/done' else 'Someone else'
            html = f'<h1>Dashboard</h1><p aria-label="Account">{who}</p>'
        elif self.path == '/otp':
            html = ('<p aria-label="Account">Example</p><form method="post">'
                    '<input aria-label="Primary" type="text" autocomplete="one-time-code"></form>')
        elif self.path in ('/login', '/changed', '/second', '/instant', '/idle', '/signup'):
            who = (
                '<p aria-label="Account">Example</p>'
                if self.path == '/second'
                else '<input autocomplete="username" value="Example">'
            )
            html = '<form method="post">' + who
            html += '<input aria-label="Primary" type="password">'
            if self.path == '/signup':
                html += '<input aria-label="Repeat" type="password" autocomplete="new-password">'
            html += '</form>'
            if self.path != '/idle':
                action = '/wrong' if self.path == '/changed' else '/done'
                delay = 0 if self.path == '/instant' else 550
                html += f"""<script>
                  const first=document.querySelector('input[type=password]');
                  first.oninput=()=>{{
                    const fields=[...document.querySelectorAll('input[type=password]')];
                    if(fields.every(n=>n.value && n.value===first.value)){{
                      setTimeout(()=>location.replace('{action}'),{delay});
                    }}
                  }};
                </script>"""
        else:
            return self.send_error(404)
        body = ('<!doctype html>' + html).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def finish_on_site(wire, target, origin, path='/done'):
    """Independent, account-bound site transition, no private UI submission."""
    sid = wire.call('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
    try:
        wire.call('Page.navigate', {'url': origin + path}, sid)
        wait(lambda: wire.call(
            'Runtime.evaluate',
            {
                'expression': "location.pathname===" + json.dumps(path) +
                              " && document.querySelector('h1')?.innerText==='Dashboard'",
                'returnByValue': True,
            },
            sid,
        )['result'].get('value'))
    finally:
        wire.call('Target.detachFromTarget', {'sessionId': sid})


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
    ):
        root = Path(folder).resolve()
        results = []
        for path, expected in [
            ('/login', 'verified'),
            ('/second', 'verified'),
            ('/instant', 'verified'),
            ('/signup', 'verified'),
            ('/done', 'verified'),
            ('/wrong', 'account_mismatch'),
            ('/changed', 'account_mismatch'),
            ('/idle', 'expired'),
        ]:
            with lab.task() as relay:
                task = Task(
                    Identity(root, 'owner', 'attempt' + str(len(results)), 'local', 'Default'), python, relay
                )
                try:
                    target = task.perform('open', url=origin + path)['target']
                    owner = 'owner'
                    marker = secrets.token_urlsafe(21)
                    presented = []
                    alerts = []

                    def check():
                        assert relay.private_phase and not relay.clients and task.engine.target == target

                    def present(request):
                        check()
                        presented.append(1)
                        if path == '/signup':
                            request.receive(owner, 'generate')
                        else:
                            request.receive(owner, 'save' if path == '/second' else 'use', marker)
                        assert request.receive(owner, 'use', marker) == 'inactive'

                    def notify(status):
                        check()
                        assert task.pending is None
                        try:
                            task.perform('inspect')
                        except EngineError as exc:
                            assert str(exc) == 'task_observing'
                        else:
                            raise AssertionError('ordinary writer admitted')
                        alerts.append(status)

                    proof = dict(
                        origin=origin,
                        expect='Dashboard',
                        account='Example',
                        seconds=1 if path == '/idle' else 6,
                    )
                    spec = dict(
                        origin=origin, account='Example', kind='password', purpose='login', field='Primary'
                    )
                    if path == '/signup':
                        spec.update(purpose='signup', confirmation='Repeat', label='New')
                    if path == '/second':
                        spec.update(label='Existing')
                    store = Store('locked') if path == '/second' else Store()
                    vault = Vault(root, store)
                    for bad in [dict(proof, origin='https://other.example'), dict(proof, account='Wrong')]:
                        try:
                            prompt(task, owner, spec, present, proof=bad, vault=vault)
                        except EngineError as exc:
                            assert str(exc) == 'private_proof_mismatch'
                        else:
                            raise AssertionError('mismatched proof')
                    assert not presented
                    result = prompt(task, owner, spec, present, proof=proof, vault=vault, announce=notify)
                    assert result['site_result'] == expected and result['success'] == (
                        expected == 'verified'
                    ), (path, result)
                    assert result['submits'] == 0 and len(alerts) <= 1
                    assert len(presented) == int(path not in ('/done', '/wrong'))
                    if path == '/second':
                        assert result['storage'] == 'locked'
                    if path == '/signup':
                        assert result['storage'] == 'saved' and store.count == 1
                    assert marker not in json.dumps(result)
                    assert not any(marker.encode() in p.read_bytes() for p in root.rglob('*') if p.is_file())
                    assert not relay.private_phase and task.pending is None
                    if result['success']:
                        assert task.perform('inspect')['target'] == target
                    else:
                        assert task.phase == 'unconfirmed'
                    results.append(expected)
                finally:
                    task.stop()
        assert Site.submissions == 0 and Site.loaded == 7, Site.loaded
        print(
            json.dumps(
                dict(
                    scenarios=len(results),
                    site_verified=results.count('verified'),
                    wrong_account=results.count('account_mismatch'),
                    expired=results.count('expired'),
                    plugin_submissions=Site.submissions,
                    site_transitions=Site.loaded - 2,
                    second_command=False,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
