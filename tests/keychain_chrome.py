"""Opt-in V32: isolated Chrome + actual, newly created non-login macOS file keychains."""

import json
import secrets
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from disposable_keychain import scratch
from isolated_chrome import browser, server
from private_chrome import local_tls, Page
from private_outcome_chrome import Site
from original_engine.distribution import Distribution
from original_engine.private_session import prompt
from original_engine.task import Task, Identity
from original_engine.vault import Vault


def populated(lab, task):
    client = lab.control
    sid = client.call('Target.attachToTarget', dict(targetId=task.engine.target, flatten=True))['sessionId']
    try:
        # No value leaves the test page. The first field is the only authorised one.
        return client.call(
            'Runtime.evaluate',
            dict(
                expression="Array.from(document.querySelectorAll('input'), n=>!!n.value)", returnByValue=True
            ),
            sid,
        )['result']['value']
    finally:
        client.call('Target.detachFromTarget', dict(sessionId=sid))


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        TemporaryDirectory() as other,
        scratch() as (backend, lock),
        scratch() as (second, _),
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Page, tls=tls) as url,
        server(Site, tls=tls) as login,
    ):
        root = Path(folder).resolve()
        vault = Vault(root, backend)
        peer = Vault(root, second)
        foreign = Vault(Path(other), backend)
        requests, markers = [], []
        fields = [
            ('document', 'pin'),
            ('document', 'passphrase'),
            ('document', 'password'),
            ('settings', 'api_key'),
            ('settings', 'token'),
        ]
        label = 'Project A'
        for n, (purpose, kind) in enumerate(fields):
            with lab.task() as relay:
                task = Task(Identity(root, 'owner', 'task' + str(n), 'local', 'Default'), python, relay)
                spec = dict(origin=url, purpose=purpose, kind=kind, field='Document passphrase', label=label)
                marker = (
                    str(1000000000 + secrets.randbelow(9000000000))
                    if kind == 'pin'
                    else 'ø' + secrets.token_urlsafe(26)
                )
                older = secrets.token_hex(24)
                changed = secrets.token_urlsafe(26)
                markers.extend([marker, older, changed])

                def ask(action, expected, filled):
                    def present(request):
                        assert not relay.clients and relay.private_phase
                        assert request.destination.kind == kind
                        assert request.describe()['account_hint'] is None
                        for previous in requests:
                            assert previous.receive('owner', 'stored') == 'inactive'
                        requests.append(request)
                        return request.receive('owner', action, marker if action == 'save' else '')

                    response = prompt(task, 'owner', spec, present, vault=vault)
                    assert not any(v in json.dumps(response, ensure_ascii=False) for v in markers)
                    assert response['storage'] == expected and response['success'] is filled, response
                    assert response['site_result'] == 'not_verified' and not task.pending
                    assert task.phase == 'active' and not relay.private_phase
                    assert populated(lab, task) == [filled] + 5 * [False]
                    if not filled:
                        assert response['retry'] == 'new_private_request'

                def never(_):
                    raise AssertionError('unexpected callback')

                try:
                    task.perform('open', url=url)
                    ask('save', 'saved', True)
                    destination = requests[-1].destination
                    ref = vault.reference(destination, 'local', label)
                    unrelated = vault.reference(destination, 'local', 'Other')
                    assert vault.save(ref, older) == 'label_exists'
                    assert vault.save(unrelated, older) == 'saved'
                    assert peer.save(ref, older) == 'saved'
                    assert vault.apply(ref, lambda v: v == marker) == 'used'
                    assert foreign.apply(ref, never) == 'invalid_reference'
                    assert foreign.remove(ref) == 'invalid_reference'
                    assert foreign.save(ref, older, replace=True) == 'invalid_reference'
                    assert foreign.apply(foreign.reference(destination, 'local', label), never) == 'not_found'
                    for missing in (
                        vault.reference(destination, 'remote', label),
                        *(
                            vault.reference(replace(destination, **{attr: value}), 'local', label)
                            for attr, value in [
                                ('owner', 'peer'),
                                ('profile', 'Profile 1'),
                                ('origin', 'https://wrong.example'),
                                ('context', 'another'),
                            ]
                        ),
                    ):
                        assert vault.apply(missing, never) == 'not_found'
                    target = task.perform('open', url=url)['target']
                    lock(True)
                    assert vault.save(ref, older, replace=True) == 'locked'
                    assert vault.remove(ref) == 'locked'
                    assert vault.save(ref, older) == 'locked'
                    ask('stored', 'locked', False)
                    assert task.engine.target == target
                    assert peer.apply(ref, lambda v: v == older) == 'used'
                    lock(False)
                    ask('stored', 'used', True)
                    assert task.engine.target == target
                    assert vault.save(ref, changed, replace=True) == 'updated'
                    assert vault.apply(ref, lambda v: v == changed) == 'used'
                    assert vault.remove(ref) == 'deleted'
                    assert vault.apply(ref, never) == 'not_found'
                    assert vault.save(ref, marker, replace=True) == 'not_found'
                    assert peer.apply(ref, lambda v: v == older) == 'used'
                    assert vault.apply(unrelated, lambda v: v == older) == 'used'
                    assert peer.remove(ref) == 'deleted' and vault.remove(unrelated) == 'deleted'
                finally:
                    task.stop()

        # A positive site outcome is not a positive storage receipt.
        with lab.task() as relay:
            task = Task(Identity(root, 'owner', 'separate', 'local', 'Default'), python, relay)
            try:
                task.perform('open', url=login + '/login')
                lock(True)

                def offer(request):
                    requests.append(request)
                    return request.receive('owner', 'save', markers[-1])

                result = prompt(
                    task,
                    'owner',
                    dict(
                        origin=login,
                        account='Example',
                        kind='password',
                        purpose='login',
                        field='Primary',
                        label=label,
                    ),
                    offer,
                    vault=vault,
                    proof=dict(origin=login, expect='Dashboard', account='Example', seconds=6),
                )
                assert (
                    result['success']
                    and result['storage'] == 'locked'
                    and result['site_result'] == 'verified'
                )
                assert not result['submits'] and Site.loaded == 1 and not Site.submissions
                lock(False)
                assert (
                    vault.apply(vault.reference(requests[-1].destination, 'local', label), never)
                    == 'not_found'
                )
            finally:
                task.stop()
        for path in (root, Path(other), lab.data):
            for f in path.rglob('*'):
                if f.is_symlink() or not f.is_file():
                    continue
                try:
                    data = f.read_bytes()
                except FileNotFoundError:
                    continue
                assert not any(v.encode() in data for v in markers)
        print(
            json.dumps(
                dict(
                    keychains=2,
                    types=len(fields),
                    private_requests=len(requests),
                    locked_retries=len(fields),
                    site_verified_save_locked=1,
                    markers=0,
                    peer_items_preserved=len(fields),
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
