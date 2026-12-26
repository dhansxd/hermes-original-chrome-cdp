"""V45–V47: verify the agent's original HTTPS tab across a live-panel handoff."""

import json
import os
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from private_window import wait
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.harness import EngineError


class Site(Handler):
    marker = secrets.token_hex(24)

    def do_GET(self):
        label = '' if 'anonymous' in self.path else f'<p aria-label="Akun">{self.marker}</p>'
        body = (
            f'<!doctype html><main>{label}<h1>Beranda</h1><button type=button>Detail</button></main>'.encode()
        )
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires disposable host')
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
        server(Site, tls=tls) as other,
        lab.task() as relay,
    ):
        task = Task(
            Identity(Path(tmp), 'session', 'work', 'local', 'Default'), Distribution(runtime).python(), relay
        )
        wire = lab.control
        try:
            alternative = task.perform('open', url=other + '/anonymous')['target']
            target = task.perform('new_tab', url=site + '/main')['target']
            p = Panel(task, 'owner', revoke=lambda pending: None)
            ctl = p.bind(100, 100)
            actions = []

            def ask(action, **args):
                value = ctl.receive('owner', action, dict(revision=p.seq, **args))
                assert Site.marker not in value and target not in value
                actions.append(value)
                return value

            p.view()
            assert ask('select', slot=p.slots[alternative]) == 'selected'
            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']

            def js(expression):
                data = wire.call('Runtime.evaluate', dict(expression=expression, returnByValue=True), sid)
                assert 'exceptionDetails' not in data
                return data['result'].get('value')

            def navigate(url):
                doc = wire.call('Page.navigate', dict(url=url), sid)['loaderId']
                wait(
                    lambda: (
                        wire.call('Page.getFrameTree', {}, sid)['frameTree']['frame']['loaderId'] == doc
                        and js("document.readyState==='complete'")
                    )
                )

            def denied():
                assert (
                    ask('resume') == 'reconcile' and task.phase == 'paused' and task.engine.target == target
                )
                try:
                    task.perform('open', url=site + '/not-allowed')
                except EngineError as exc:
                    assert str(exc) == 'task_paused'
                else:
                    raise AssertionError('writer admitted while handoff was unresolved')

            assert ask('pause') == 'paused' and task._pause_identity
            evidence = task._pause_identity
            assert evidence[-1][0] == 'account' and Site.marker not in str(evidence)
            assert all(
                v not in ctl.receive('owner', 'status') for v in (Site.marker, evidence[2], evidence[-1][1])
            )
            js("document.querySelector('p').textContent='other'")
            denied()
            prior = ctl
            assert ctl.receive('owner', 'cancel') == 'closed'
            ctl = p.bind(101, 101)
            assert prior.receive('owner', 'resume', dict(revision=p.seq)) == 'inactive'
            denied()
            js("document.querySelector('p').textContent=" + json.dumps(Site.marker))
            js("document.body.appendChild(document.querySelector('p').cloneNode(true));void(0)")
            denied()
            js('document.body.lastElementChild.remove()')
            for html in (
                '<dialog open>Other action</dialog>',
                '<input type=password>',
                '<section role=dialog>Pending</section>',
                '<input autocomplete=one-time-code>',
            ):
                js("document.body.insertAdjacentHTML('beforeend'," + json.dumps(html) + ')')
                denied()
                js('document.body.lastElementChild.remove()')
            navigate(other + '/main')
            denied()
            navigate(site + '/anonymous')
            denied()
            navigate(site + '/new')
            assert ask('resume') == 'resumed' and task._pause_identity is None and task.phase == 'active'
            assert task.perform('inspect')['target'] == target
            navigate(site + '/anonymous')
            assert ask('pause') == 'paused' and task._pause_identity[-1][0] == 'same_document'
            assert ask('resume') == 'resumed'
            assert ask('pause') == 'paused'
            navigate(site + '/anonymous')
            denied()
            wire.call('Target.detachFromTarget', dict(sessionId=sid))
            task.stop()
            assert task._pause_identity is None and ctl.receive('owner', 'status') == 'inactive'
            assert actions.count('reconcile') == 10 and actions.count('resumed') == 2
            print(
                json.dumps(
                    dict(
                        reconciliation_holds=10,
                        blocked_writes=10,
                        accepted=2,
                        old_client_denied=True,
                        revoked=True,
                        duplicate_operations=0,
                    )
                )
            )
        finally:
            task.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
