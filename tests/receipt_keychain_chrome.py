"""V33–V34: first-party disposable HTTPS project, Chrome and macOS file Keychain.

No external issuer, reusable site adapter, live account or historic page values.
"""

import http.client
import json
import secrets
import ssl
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from disposable_keychain import scratch
from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from original_engine.distribution import Distribution
from original_engine.effects import key
from original_engine.private import Destination
from original_engine.private_session import prompt
from original_engine.receipt import Creation, provision
from original_engine.task import Task, Identity
from original_engine.vault import Vault


def run(runtime):
    python = Distribution(runtime).python()
    permit = secrets.token_urlsafe(30)
    items, writes, masked_pages = {}, [], []
    expected = {
        'new': 'verified',
        'collision': 'label_exists',
        'locked': 'locked',
        'masked': 'not_available',
        'lost': 'unconfirmed',
    }

    class Project(Handler):
        def reply(self, payload, typ='text/plain'):
            data = payload.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', typ + '; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ('/staging', '/other', '/form'):
                heading = 'Other' if self.path == '/other' else 'Staging'
                page = f'<!doctype html><p aria-label="Account">Lab</p><h1>{heading}</h1>'
                if self.path == '/form':
                    page += '<form method="post"><input type="password" aria-label="Key"></form>'
                elif items:
                    page += '<p>••••</p>'
                    masked_pages.append(len(items))
                return self.reply(page, 'text/html')
            if self.headers.get('X-Test-Owner') != permit:
                return self.send_error(404)
            # Read-only reconciliation only ever returns a state.
            self.reply('verified' if self.path in items else 'ready')

        def do_POST(self):
            if self.headers.get('X-Test-Owner') != permit or self.path not in {
                '/staging/' + event for event in expected
            }:
                return self.send_error(403)
            writes.append(self.path)
            if self.path in items:
                return self.send_error(409)
            items[self.path] = secrets.token_urlsafe(31)
            if self.path == '/staging/lost':
                self.close_connection = True  # site committed, response lost
                return
            self.reply('••••' if self.path == '/staging/masked' else items[self.path])

    with (
        TemporaryDirectory() as tmp,
        scratch() as (backend, lock),
        local_tls(export=Path(tmp) / 'cert.pem') as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Project, tls=tls) as origin,
        lab.task() as relay,
    ):
        root = Path(tmp).resolve()
        context = ssl.create_default_context(cafile=str(root / 'cert.pem'))
        identity = Identity(root, 'test-owner', 'project', 'local', 'Default')
        task = Task(identity, python, relay)
        vault = Vault(root, backend)
        checks = []

        class ProjectOrder:
            def __init__(self, order):
                self.order = order

            def authorized(self, order, who):
                return who == identity and order == self.order and order.owner == identity.conversation

            def request(self, order, method):
                assert order == self.order and relay.private_phase and not relay.clients
                conn = http.client.HTTPSConnection(
                    '127.0.0.1', urlsplit(origin).port, context=context, timeout=4
                )
                try:
                    conn.request(method, '/staging/' + order.event, headers={'X-Test-Owner': permit})
                    response = conn.getresponse()
                    assert response.status == 200
                    return response.read(128).decode('utf8')
                finally:
                    conn.close()

            def state(self, order):
                return self.request(order, 'GET')

            def create_once(self, order, deliver):
                fresh = self.request(order, 'POST')
                deliver(order.event, fresh, masked=fresh == '••••')
                assert not deliver(order.event, fresh)

        base = Creation(identity.conversation, origin, 'Lab', 'Staging', 'new', 'Local test', 'Key')

        def reference(order):
            dest = Destination(
                order.owner,
                identity.task,
                identity.profile,
                'tab',
                'doc',
                origin,
                'settings',
                order.kind,
                key(order.account, order.field, order.project),
            )
            return vault.reference(dest, identity.device, order.label)

        def verify(order, source):
            result = provision(task, order, source, vault=vault)
            assert set(result) <= {'success', 'creation', 'current_storage', 'storage', 'label', 'location'}
            assert not any(marker in str(result) for marker in [permit, *items.values()])
            assert not relay.private_phase
            checks.append(result)
            return result

        try:
            source = ProjectOrder(base)
            task.perform('open', url=origin + '/other')
            assert verify(base, source)['creation'] == 'not_authorized'
            task.perform('open', url=origin + '/staging')
            for field in ('account', 'owner', 'label', 'project', 'event'):
                assert verify(replace(base, **{field: 'wrong'}), source)['creation'] == 'not_authorized'
            assert not writes
            for event, status in expected.items():
                label = base.label if event in ('new', 'collision') else 'Lab ' + event
                order = replace(base, event=event, label=label)
                source = ProjectOrder(order)
                if event == 'locked':
                    lock(True)
                result = verify(order, source)
                if event == 'locked':
                    lock(False)
                assert result['success'] is (event == 'new') and result['storage'] == status
                assert result['creation'] == ('unconfirmed' if event == 'lost' else 'verified')
                if event == 'new':
                    assert (
                        result['location'] == 'local_keychain'
                        and result['current_storage'] == 'verified_at_delivery'
                    )
                assert result['label'] == label
                task.perform('open', url=origin + '/staging')
                check = verify(order, source)
                assert check['storage'] == status and check['creation'] == 'verified'
                assert check['success'] is (event == 'new') and 'location' not in check
                if event == 'new':
                    assert check['current_storage'] == 'not_rechecked'
                if label != base.label:
                    assert vault.apply(reference(order), lambda _: True) == 'not_found'
                assert vault.apply(reference(base), lambda value: value == items['/staging/new']) == 'used'
                assert writes.count('/staging/' + event) == 1
            assert len(masked_pages) >= len(expected) and len(writes) == len(items) == len(expected)
            task.perform('open', url=origin + '/form')
            spec = dict(
                origin=origin,
                account=base.account,
                project=base.project,
                field=base.field,
                purpose='settings',
                kind='api_key',
                label=base.label,
            )
            reuse = prompt(task, base.owner, spec, lambda req: req.receive(base.owner, 'stored'), vault=vault)
            assert reuse['storage'] == 'used' and reuse['status'] == 'filled'
            assert not any(marker in str(reuse) for marker in items.values())
            assert vault.remove(reference(base)) == 'deleted'
        finally:
            task.stop()
        for f in root.rglob('*'):
            if f.is_file():
                data = f.read_bytes()
                assert not any(marker.encode() in data for marker in [permit, *items.values()])
        print(
            json.dumps(
                dict(
                    denials=6,
                    checks=len(checks),
                    events=len(expected),
                    writes=len(writes),
                    reloads=len(masked_pages),
                    verified_local=1,
                    stored_in_bound_field=1,
                    workspace_markers=0,
                    duplicate_writes=0,
                    unintended_updates=0,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
