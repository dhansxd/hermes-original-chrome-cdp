"""V26. Real disposable Chrome, synthetic identities and a two-step loopback application."""

import json
import secrets
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import Handler, browser, server
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.private_session import prompt
from original_engine.vault import Vault
from private_chrome import local_tls
from private_storage_chrome import Memory


class Registration(Handler):
    events = []

    def do_POST(self):
        # The test site posts the non-secret verdict only. No credential crosses origins.
        data = self.rfile.read(int(self.headers.get('Content-Length', '0')))
        valid = self.path in ('/login', '/register') and data == b'accepted'
        self.events.append(self.path if valid else 'wrong_input')
        self.send_response(204 if valid else 400)
        self.end_headers()

    def do_GET(self):
        case = self.path[1:]
        if case == 'complete':
            return self.html('<h1>Home</h1><p aria-label="Account">Demo</p>')
        login = """<form id="old" method="post" action="/login">
          <input type="text" value="Demo" autocomplete="section-old username">
          <input type="password" aria-label="Password" autocomplete="section-old current-password"></form>"""
        # These fields deliberately have no name: communication with the server is status only.
        user = '<input autocomplete="section-create username" value="Demo">'
        if case == 'second':
            user = '<p aria-label="Account">Demo</p>'
        if case == 'wrong':
            user = user.replace('Demo', 'Different')
        constraint = 'minlength="12" maxlength="20"'
        if case == 'policy':
            constraint = 'pattern="[0-9]{6}" maxlength="6"'
        signup = f"""<form method="post" action="/register" id="new">{user}
        <input type="password" aria-label="Password" autocomplete="section-create new-password" {constraint}>"""
        if case not in ('single', 'second', 'policy'):
            signup += '<input type="password" aria-label="Repeat" autocomplete="section-create new-password" maxlength="18">'
        signup += '</form>'
        if case == 'external':
            signup += '<input form="new" autocomplete="username" value="Different">'
        if case == 'no_hint':
            signup = signup.replace('section-create new-password', 'off')
        if case == 'duplicate':
            signup += signup.replace('id="new"', 'id="copy"')
        html = (
            login
            + signup
            + """<script>
        window.events=[];
        for (const f of document.forms) {
            f.addEventListener('submit',async event=>{
                event.preventDefault();
                window.events.push('submit');
                const values=[...f.querySelectorAll('[type=password]')].map(n=>n.value);
                const others=[...document.querySelectorAll('[type=password]')].filter(n=>n.form!==f);
                const correct=values.every(v=>v&&v===values[0])&&others.every(n=>!n.value);
                if (location.pathname==='/error') {
                    const n=f.querySelector('[type=password]');
                    n.setAttribute('aria-invalid','true');
                    const e=document.createElement('p');
                    e.role='alert';e.textContent='Registration rejected';f.appendChild(e);
                    return;
                }
                const result=await fetch(f.action,{method:'POST',body:correct?'accepted':'rejected'});
                if (result.ok) setTimeout(()=>location.replace('/complete'),150);
            });
            f.addEventListener('input',event=>{
                if(event.target.type==='password') f.requestSubmit();
            });
        }
        </script>"""
        )
        self.html(html)

    def html(self, text):
        body = ('<!doctype html>' + text).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as space,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Registration, tls=tls) as origin,
    ):
        root = Path(space).resolve()
        proof = dict(origin=origin, account='Demo', expect='Home', seconds=4)
        valid = blocked = rejected = 0
        for name in (
            'paired',
            'login',
            'single',
            'second',
            'generate',
            'wrong',
            'duplicate',
            'external',
            'no_hint',
            'missing_confirmation',
            'replace',
            'action',
            'policy',
            'error',
        ):
            with lab.task() as relay:
                task = Task(Identity(root, 'test', name, 'local', 'Default'), python, relay)
                marker = 'Qa1!' + secrets.token_hex(6)
                memory = Memory()
                vault = Vault(root, memory)
                registration = name != 'login'
                spec = dict(
                    origin=origin,
                    kind='password',
                    purpose='signup' if registration else 'login',
                    account='Demo',
                    field='Password',
                    label='Sample',
                )
                if name not in ('login', 'single', 'second', 'missing_confirmation', 'policy'):
                    spec['confirmation'] = 'Repeat'
                presented = []

                def script(expression):
                    sid = lab.control.call(
                        'Target.attachToTarget', dict(targetId=task.engine.target, flatten=True)
                    )['sessionId']
                    try:
                        return lab.control.call(
                            'Runtime.evaluate', dict(expression=expression, returnByValue=True), sid
                        )['result'].get('value')
                    finally:
                        lab.control.call('Target.detachFromTarget', dict(sessionId=sid))

                def present(request):
                    assert relay.private_phase and not relay.clients
                    presented.append(1)
                    if name == 'replace':
                        script(
                            "const n=document.querySelector('#new input[type=password]');n.replaceWith(n.cloneNode());void 0"
                        )
                    if name == 'action':
                        script("document.querySelector('#new').action='/other';void 0")
                    choice = (
                        'generate'
                        if name in ('generate', 'policy')
                        else 'save'
                        if name == 'second'
                        else 'use'
                    )
                    request.receive('test', choice, marker if choice != 'generate' else '')
                    assert request.receive('test', 'use', marker) == 'inactive'

                try:
                    Registration.events.clear()
                    task.perform('open', url=origin + '/' + name)
                    try:
                        result = prompt(task, 'test', spec, present, proof=proof, vault=vault)
                    except EngineError as exc:
                        if (
                            name not in ('wrong', 'duplicate', 'external', 'no_hint', 'missing_confirmation')
                            or str(exc) != 'private_field_unavailable'
                        ):
                            raise AssertionError((name, str(exc))) from None
                        assert not presented and not Registration.events and not memory.ops
                        blocked += 1
                        continue
                    assert marker not in json.dumps(result)
                    assert len(presented) == 1
                    if name in ('replace', 'action', 'policy'):
                        assert not result['success'] and not Registration.events and not memory.ops, name
                        assert script("![...document.querySelectorAll('[type=password]')].some(n=>n.value)")
                        if name == 'policy':
                            assert (
                                result['storage'] == 'policy_unavailable'
                                and result['retry'] == 'new_private_request'
                            )
                        blocked += 1
                        continue
                    if name == 'error':
                        assert not result['success'] and result['site_result'] == 'site_rejected', (
                            name,
                            result['status'],
                        )
                        assert (
                            not memory.ops and not Registration.events and script('window.events.length') == 1
                        )
                        assert task.phase == 'unconfirmed'
                        rejected += 1
                        continue
                    assert (
                        result['success'] and result['site_result'] == 'verified' and result['submits'] == 0
                    ), (name, result['status'])
                    time.sleep(0.15)
                    assert Registration.events == ['/register' if registration else '/login'], (
                        name,
                        len(Registration.events),
                    )
                    save = name in ('generate', 'second')
                    assert len(memory.values) == int(save)
                    assert result['storage'] == ('saved' if save else 'not_requested')
                    if name == 'generate':
                        value = next(iter(memory.values.values()))
                        assert 12 <= len(value) <= 18 and value != marker
                        assert value not in json.dumps(result)
                    valid += 1
                finally:
                    task.stop()
                assert not any(marker.encode() in f.read_bytes() for f in root.rglob('*') if f.is_file())
        assert (valid, blocked, rejected) == (5, 8, 1)
        print(
            json.dumps(
                dict(
                    verified=valid,
                    site_posts=valid,
                    plugin_submits=0,
                    blocked=blocked,
                    rejected=rejected,
                    confirmed_saves=2,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
