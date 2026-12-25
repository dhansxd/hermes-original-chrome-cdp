"""Real Chrome private requests with an in-memory storage boundary. No user Keychain calls."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from isolated_chrome import browser, server
from private_chrome import local_tls
from private_outcome_chrome import Site
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution
from original_engine.private_session import prompt
from original_engine.vault import Vault


class Memory:
    def __init__(self):
        self.locked = False
        self.values = {}
        self.ops = []

    def perform(self, action, ref, *, value=None, consume=None):
        self.ops.append(action)
        if self.locked:
            return 'locked'
        if action == 'add':
            if ref in self.values:
                return 'label_exists'
            self.values[ref] = value
            return 'saved'
        if ref not in self.values:
            return 'not_found'
        if action == 'apply':
            return 'used' if consume(self.values[ref]) else 'unconfirmed'
        if action == 'update':
            self.values[ref] = value
            return 'updated'
        if action == 'delete':
            del self.values[ref]
            return 'deleted'
        raise AssertionError('unknown storage action')


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
        patch('original_engine.vault.Keychain', side_effect=RuntimeError('unavailable')),
    ):
        root = Path(folder).resolve()
        memory = Memory()
        vault = Vault(root, memory)
        blocked = Vault(root)
        results, requests = [], []
        marker = secrets.token_urlsafe(27)
        spec = dict(
            origin=origin, account='Example', kind='password', purpose='login', field='Primary', label='Work'
        )
        proof = dict(origin=origin, expect='Dashboard', account='Example', seconds=6)

        def enter(choice, expected, success, storage=vault):
            def present(request):
                assert relay.private_phase and not relay.clients and task.phase == 'active'
                for previous in requests:
                    assert previous.receive('owner', 'stored') == 'inactive'
                requests.append(request)
                return request.receive('owner', choice, marker if choice in ('use', 'save') else '')

            response = prompt(task, 'owner', spec, present, vault=storage, proof=proof)
            assert marker not in str(response)
            assert response['success'] is success and response['storage'] == expected, response
            if success:
                assert (
                    response['site_result'] == 'verified'
                    and response['submits'] == 0
                    and 'retry' not in response
                )
            else:
                assert (
                    response['retry'] == 'new_private_request' and response['site_result'] == 'not_verified'
                )
            assert not relay.private_phase and task.pending is None and task.phase == 'active'
            results.append(expected)

        for n in range(4):
            with lab.task() as relay:
                task = Task(Identity(root, 'owner', 'test' + str(n), 'local', 'Default'), python, relay)
                try:
                    target = task.perform('open', url=origin + '/login')['target']
                    if n == 0:
                        enter('save', 'saved', True)
                        ref = vault.reference(requests[-1].destination, 'local', 'Work')
                        other = vault.reference(requests[-1].destination, 'local', 'Other')
                        assert memory.values[ref] == marker
                        assert vault.save(ref, 'different') == 'label_exists' and memory.values[ref] == marker
                        assert vault.save(other, 'unrelated') == 'saved'
                    if n == 1:
                        memory.locked = True
                        enter('stored', 'locked', False)
                        assert memory.ops.count('apply') == 1 and Site.loaded == 1
                        assert task.engine.target == target
                        memory.locked = False
                        enter('stored', 'used', True)
                        assert memory.ops.count('apply') == 2
                        assert vault.save(ref, 'changed', replace=True) == 'updated'
                        assert memory.values[ref] == 'changed'
                        assert vault.remove(ref) == 'deleted'
                        assert memory.values == {other: 'unrelated'}
                    if n == 2:
                        enter('stored', 'not_found', False)
                        enter('stored', 'keychain_unavailable', False, blocked)
                        assert Site.loaded == 2
                        enter('use', 'not_requested', True, blocked)
                    if n == 3:
                        enter('save', 'keychain_unavailable', True, blocked)
                    assert Site.loaded == n + 1 and Site.submissions == 0
                finally:
                    task.stop()
        assert not any(marker.encode() in p.read_bytes() for p in root.rglob('*') if p.is_file())
        assert len(requests) == 7 and memory.values == {other: 'unrelated'}
        print(
            json.dumps(
                dict(
                    requests=len(requests),
                    verified=Site.loaded,
                    blocked_before_fill=3,
                    stale_accepted=0,
                    plugin_submits=Site.submissions,
                    workspace_markers=0,
                    storage='isolated_memory',
                    unrelated_items_preserved=1,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
