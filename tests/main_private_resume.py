"""V44: cancel an unanswered form, verify its original page and explicitly resume once."""

import json
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from isolated_chrome import Handler, server
from main_channels import Task, call, wait
from main_monitor import run
from overlays_chrome import evaluate


class Document(Handler):
    marker = secrets.token_hex(16)

    def do_GET(self):
        account = '' if 'anonymous' in self.path else f'<p aria-label="Akun">{self.marker}</p>'
        if 'ambiguous' in self.path:
            account += '<p aria-label="Akun">Other</p>'
        form = (
            ''
            if 'done' in self.path
            else '<form method=post><input type=password aria-label="Document passphrase"></form>'
        )
        body = f'<!doctype html><main><h1>Beranda</h1>{account}{form}</main>'.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def exercise(home, provider, lab, post, identity, notices, *, site_tls):
    owner = {'platform': 'telegram', 'chat_id': '42', 'user_id': '42', 'chat_type': 'dm'}
    before = lab.pages()
    outcomes = {}

    def claim():
        identity.start = notices.get(timeout=4).split('=')[-1]
        identity.now = int(time.time())
        code, body = post(identity.launch(), 'describe')
        assert code == 200
        return json.loads(body)['access']

    def check(case, origin, worker):
        client = Task(home)

        def ask(action, **fields):
            return call(client, owner, {'action': action, **fields})

        try:
            assert ask('inspect')['success']
            (task,) = provider.independent.values()
            relay = task.engine.relay
            target = task.perform('open', url=origin + '/' + case)['target']
            assert ask('monitor')['status'] == 'monitor_sent'
            panel = claim()
            spec = {
                'origin': origin,
                'purpose': 'document',
                'kind': 'passphrase',
                'field': 'Document passphrase',
            }
            future = worker.submit(ask, 'private_input', private=spec)
            try:
                form = claim()
                assert relay.private_phase and task.pending.status == 'waiting'
                assert post(panel, 'preview', {'revision': 0}) == (200, 'hidden')
                assert post(panel, 'pause', {'revision': 0}) == (200, 'paused')
                assert post(panel, 'pause', {'revision': 0}) == (200, 'stale')
                result = future.result(timeout=5)
            finally:
                if not future.done():
                    task.stop()
                    future.result(timeout=5)
            assert result['status'] == 'cancelled' and not result['success']
            assert not relay.private_phase and task.pending is None and task.phase == 'paused'
            for _ in range(2):
                assert post(form, 'use', 'late-test')[0] == 403
            assert task.phase == 'paused' and task.engine.target == target
            assert bool(task._pause_identity) == (case != 'ambiguous')
            assert Document.marker not in str(task._pause_identity)
            assert Document.marker not in post(panel, 'status')[1]
            assert post(panel, 'resume', {'revision': 1}) == (200, 'reconcile')
            assert task.phase == 'paused'
            assert evaluate(lab, task, "document.querySelector('input').value === ''")
            if case == 'new_document':
                assert evaluate(lab, task, "location.replace('/done');true")
                wait(
                    lambda: evaluate(
                        lab, task, "location.pathname==='/done' && document.readyState==='complete'"
                    )
                )
            else:
                # The test site retires its empty form in place. The plugin must not submit it.
                assert evaluate(lab, task, "document.querySelector('form').remove();true")
            if case == 'ambiguous':
                # A label appearing unique only on return cannot stand in for missing evidence.
                assert evaluate(lab, task, "document.querySelector('p:last-of-type').remove();true")
            rev = 2
            if case == 'account':
                assert evaluate(lab, task, "document.querySelector('p').textContent='other';true")
                assert post(panel, 'resume', {'revision': rev}) == (200, 'reconcile')
                assert task.phase == 'paused'
                rev += 1
                assert evaluate(
                    lab,
                    task,
                    "document.querySelector('p').textContent=" + json.dumps(Document.marker) + ';true',
                )
            code, result = post(panel, 'resume', {'revision': rev})
            assert code == 200 and result in ('resumed', 'reconcile')
            outcomes[case] = result
            assert post(panel, 'resume', {'revision': rev}) == (200, 'stale')
            assert task.phase == ('active' if result == 'resumed' else 'paused')
            assert task.engine.target == target and notices.empty()
            assert post(panel, 'stop', {'revision': rev + 1}) == (200, 'stopped')
            assert post(panel, 'resume', {'revision': rev + 2})[0] == 403
            assert task.phase == 'stopped' and relay.cleanup_complete and lab.pages() == before
        finally:
            client.end()

    with server(Document, tls=site_tls) as origin, ThreadPoolExecutor(1) as worker:
        for case in ('anonymous', 'account', 'new_document', 'ambiguous'):
            check(case, origin, worker)
    print(json.dumps(outcomes))
    assert outcomes == {
        'anonymous': 'resumed',
        'account': 'resumed',
        'new_document': 'reconcile',
        'ambiguous': 'reconcile',
    }
    return {'revoked_replies': 8, 'changed_account_denied': 1, 'private_resume_denied': 4, 'stopped': 4}


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), turn=exercise, local=True)
