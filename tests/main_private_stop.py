"""V43/V47: live panel vs private request on the same Hermes turn, signed loopback only."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from threading import Event
from unittest.mock import patch

from isolated_chrome import server
from main_channels import Task, call
from main_monitor import run
from private_chrome import Page
from private_storage_chrome import Memory


def exercise(home, provider, lab, post, identity, notices, *, site_tls):
    owner = {'platform': 'telegram', 'chat_id': '42', 'user_id': '42', 'chat_type': 'dm'}
    before = lab.pages()

    def claim(notice=None):
        identity.start = (notice or notices.get(timeout=4)).split('=')[-1]
        identity.now = int(time.time())
        code, body = post(identity.launch(), 'describe')
        assert code == 200
        return json.loads(body)['access']

    def check(command, origin, worker):
        client = Task(home)
        store = Memory()
        reached, release = Event(), Event()

        def ask(action, **fields):
            return call(client, owner, {'action': action, **fields})

        try:
            assert ask('inspect')['success']
            (task,) = provider.independent.values()
            relay = task.engine.relay
            task.perform('open', url=origin)
            peer = ask('inspect', session='other')['target']
            assert ask('monitor')['status'] == 'monitor_sent'
            panel = claim()
            package = type(task).__module__.rpartition('.')[0]
            fields = import_module(package + '.private_session')
            backend = import_module(package + '.vault')
            spec = {
                'origin': origin,
                'purpose': 'document',
                'kind': 'passphrase',
                'field': 'Document passphrase',
                'label': 'Test',
            }
            original = fields.BoundField.check
            checks = 0

            def delayed(field, value=None):
                nonlocal checks
                result = original(field, value)
                checks += 1
                if checks == 2 and result:
                    reached.set()
                    if not release.wait(5):
                        raise TimeoutError
                return result

            with patch.object(backend, 'Keychain', return_value=store):
                pending = worker.submit(ask, 'private_input', private=spec)
                try:
                    notice = notices.get(timeout=4)
                    link = notice.splitlines()[-1]
                    # Delivery to the queue can precede the positive transport acknowledgement.
                    deadline = time.monotonic() + 3
                    while True:
                        code, body = post(panel, 'status')
                        view = json.loads(body)
                        assert code == 200 and view['private']
                        if view['attention'] != 'idle' or time.monotonic() >= deadline:
                            break
                        time.sleep(0.05)
                    assert view['attention'] == 'form_ready' and view.get('form_link') == link
                    assert link.startswith('https://t.me/test_bot?startapp=') and origin not in body
                    assert 'Document passphrase' not in body and 'form_link' not in task.panel.view()
                    assert post(panel, 'preview', {'revision': 0}) == (200, 'hidden')
                    assert post(link.split('=')[-1], 'status')[0] == 403
                    form = claim(link)
                    assert form != panel and relay.private_phase
                    code, body = post(panel, 'status')
                    assert code == 200 and json.loads(body)['attention'] == 'form_open'
                    assert 'form_link' not in body and link not in body and form not in body
                    code, body = post(form, 'prepare_delete')
                    assert code == 200 and body.startswith('confirm:')
                    confirmation = {'confirmation': body.partition(':')[2]}
                    with patch.object(fields.BoundField, 'check', delayed):
                        reply = worker.submit(post, form, 'delete', confirmation)
                        try:
                            assert reached.wait(4) and task.pending.status == 'processing'
                            code, state = post(panel, 'status')
                            assert code == 200 and json.loads(state)['private']
                            assert json.loads(state)['attention'] == 'form_processing'
                            assert 'form_link' not in state and confirmation['confirmation'] not in state
                            assert post(panel, 'preview', {'revision': 0}) == (200, 'hidden')
                            expected = 'paused' if command == 'pause' else 'stopped'
                            assert post(panel, command, {'revision': 0}) == (200, expected)
                            assert task.phase == expected and not pending.done() and not reply.done()
                            if command == 'stop':
                                assert relay.cleanup_complete and lab.pages() == before | {peer}
                        finally:
                            release.set()
                        assert reply.result(timeout=5) == (200, 'unconfirmed')
                    outcome = pending.result(timeout=5)
                    assert not outcome['success'] and outcome['storage'] == 'not_requested'
                    assert not store.ops and task.pending is None and not relay.private_phase
                    assert post(form, 'delete', confirmation)[0] == 403
                    if command == 'pause':
                        # A processing delivery is not an unanswered form, even when the write was refused.
                        assert task.phase == 'paused' and task._pause_identity is None
                        assert post(panel, 'stop', {'revision': 1}) == (200, 'stopped')
                    assert post(panel, 'resync')[0] == 403
                    assert task.phase == 'stopped' and relay.cleanup_complete
                    assert lab.pages() == before | {peer}
                    assert ask('inspect', session='other')['target'] == peer and notices.empty()
                finally:
                    release.set()
                    if not pending.done():
                        task.stop()
                        pending.result(timeout=5)
        finally:
            client.end()
        assert not provider.sessions and not provider.independent and lab.pages() == before

    with server(Page, tls=site_tls) as origin, ThreadPoolExecutor(2) as worker:
        for command in ('pause', 'stop'):
            check(command, origin, worker)
    return {
        'controls': ['pause', 'stop'],
        'linked_forms': 2,
        'late_store_operations': 0,
        'hidden': 2,
        'revoked': 4,
        'peers_preserved': 2,
        'closed_before_turn_end': 2,
    }


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), turn=exercise, local=True)
