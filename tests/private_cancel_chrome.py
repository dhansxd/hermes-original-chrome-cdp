"""V32/V47: pause and stop during private destination checks, on disposable Chrome only."""

import json
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from isolated_chrome import browser, server
from private_chrome import Page, local_tls
from private_storage_chrome import Memory

from original_engine.distribution import Distribution
from original_engine.effects import key
from original_engine.panel import Panel
from original_engine.private_session import BoundField, prompt
from original_engine.receipt_log import change_item, prepare
from original_engine.task import Identity, Task
from original_engine.vault import Vault


def exercise(task, origin, command, action, boundary):
    task.perform('open', url=origin)
    control = Panel(task, 'owner', revoke=lambda panel: None).bind(100, 100)
    spec = {
        'origin': origin,
        'purpose': 'document',
        'kind': 'passphrase',
        'field': 'Document passphrase',
        'label': 'Test',
    }
    store = Memory()
    vault = Vault(task.identity.workspace, store)
    reached, release = Event(), Event()
    checks = 0
    applied = False
    check = BoundField.check
    perform = store.perform

    def wait_for_control():
        reached.set()
        if not release.wait(6):
            raise TimeoutError

    def checked(field, value=None):
        nonlocal checks, applied
        ok = check(field, value)
        if value is None:
            checks += 1
            if ok and boundary == checks:
                wait_for_control()
        else:
            applied = True
        return ok

    def editing(workspace, binding, mutate):
        def after_intent():
            if boundary == 'intent':
                wait_for_control()
            return mutate()

        return change_item(workspace, binding, after_intent)

    def recorded(operation, ref, **kwargs):
        result = perform(operation, ref, **kwargs)
        if boundary == 'committed':
            wait_for_control()
        return result

    def present(request):
        ref = vault.reference(request.destination, 'local', spec['label'])
        assert vault.save(ref, 'before') == 'saved'
        db = task.identity.workspace / 'automations.sqlite3'
        receipt = task.identity.task
        if boundary == 'intent':
            with closing(sqlite3.connect(db)) as conn, conn:
                prepare(conn)
                conn.execute(
                    'INSERT INTO private_receipts VALUES(?,?,?)',
                    (receipt, key(ref.service, ref.item), 'verified'),
                )
        payload = ''
        if action != 'stored':
            confirmation = request.receive('owner', 'prepare_' + action)
            assert confirmation.startswith('confirm:')
            payload = {'confirmation': confirmation.split(':', 1)[1]}
            if action == 'update':
                payload['replacement'] = 'after'
        with (
            patch.object(BoundField, 'check', checked),
            patch.object(store, 'perform', recorded),
            patch('original_engine.vault.change_item', editing),
            ThreadPoolExecutor(1) as worker,
        ):
            reply = worker.submit(request.receive, 'owner', action, payload)
            try:
                assert reached.wait(6) and request.status == 'processing'
                if boundary == 'intent':
                    with closing(sqlite3.connect(db)) as conn:
                        assert conn.execute(
                            'SELECT 1 FROM private_receipt_changes WHERE id=?', (receipt,)
                        ).fetchone()
                if command == 'expire':
                    request._clock = lambda: request.deadline
                else:
                    assert control.receive('owner', command, {'revision': 0}) == phase
            finally:
                release.set()
            result = reply.result(6)
        assert request.receive('owner', action, payload) == 'inactive'
        if boundary == 'committed':
            assert store.ops == ['add', action] and result == action + 'd'
            assert store.values == ({ref: 'after'} if action == 'update' else {})
        elif store.ops == ['add']:
            assert store.values == {ref: 'before'}
            if boundary == 'intent':
                with closing(sqlite3.connect(db)) as conn:
                    assert not conn.execute(
                        'SELECT 1 FROM private_receipt_changes WHERE id=?', (receipt,)
                    ).fetchone()
        return result

    phase = {'pause': 'paused', 'stop': 'stopped', 'expire': 'unconfirmed'}[command]
    response = prompt(task, 'owner', spec, present, vault=vault)
    assert task.pending is None and not applied
    if boundary == 'committed':
        assert response['status'] == 'storage_only' and response['storage'] == action + 'd'
    elif store.ops != ['add']:
        return (command, action, boundary)
    else:
        expected = 'cancelled' if boundary == 'intent' else 'not_requested'
        assert response['storage'] == expected and not response['success']
    assert task.phase == phase


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Page, tls=tls) as origin,
    ):
        late = []
        count = 0
        for command in ('pause', 'stop', 'expire'):
            for action in ('stored', 'update', 'delete'):
                boundaries = (1,) if action == 'stored' else (1, 2, 'intent', 'committed')
                for boundary in boundaries:
                    if command == 'expire' and boundary != 'intent':
                        continue
                    count += 1
                    with lab.task() as relay:
                        task = Task(
                            Identity(Path(folder), 'owner', str(count), 'local', 'Default'),
                            python,
                            relay,
                        )
                        try:
                            unexpected = exercise(task, origin, command, action, boundary)
                            if unexpected:
                                late.append(unexpected)
                        finally:
                            task.stop()
        print(json.dumps({'cases': count, 'late_operations': late, 'backend': 'memory'}))
        assert count == 20 and not late


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
