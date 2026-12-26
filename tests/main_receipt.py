"""Trusted in-process delivery on an admitted Main task; no new tool or production site."""

import json
import os
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hermes_agent.compat import install

install()

from disposable_keychain import scratch
from isolated_chrome import browser, server, TestSession
from continuity_chrome import Page
from private_chrome import local_tls
from private_window import wait
from native_host import Task, test_host
from test_receipt import Issuer
from gateway.session_context import set_session_vars, clear_session_vars
from tools.registry import registry


def run(runtime):
    with (
        TemporaryDirectory() as folder,
        scratch() as (file, _),
        local_tls() as (tls, pin),
        browser(initialized=True, local_cert_pin=pin) as lab,
        server(Page, tls=tls) as origin,
    ):
        settings = dict(
            execution_mode='independent', engine_runtime=str(runtime), private_telegram=dict(owner_id='42')
        )
        root = Path(folder) / 'host'
        package = Path(__file__).resolve().parents[1]
        with test_host(root, package, settings=settings) as provider:
            provider.data = lab.data
            adapter = sys.modules[type(provider).__module__]

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                session = TestSession(lab)
                session.profile_identity = profile_identity
                session.check_device = check_device
                return session

            with patch.object(adapter, 'ChromeSession', factory):
                client = Task(root)
                try:
                    assert 'provision' not in str(registry.get_entry('original_chrome').schema)
                    result = client.call('original_chrome', action='inspect')
                    (task,) = provider.independent.values()
                    assert task.engine.target == result['target']
                    ns = type(task).__module__.rsplit('.', 1)[0]
                    receipt = sys.modules[ns + '.receipt']
                    vault = sys.modules[ns + '.vault']
                    target = task.engine.target
                    wire = lab.control
                    sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
                    try:
                        # User navigation in this isolated browser, not a URL-policy exception.
                        wire.call('Page.navigate', dict(url=origin + '/complete'), sid)
                        wait(
                            lambda: wire.call(
                                'Runtime.evaluate',
                                dict(
                                    expression="document.readyState==='complete' && document.querySelector('h1')?.innerText==='Done'",
                                    returnByValue=True,
                                ),
                                sid,
                            )['result'].get('value')
                        )
                    finally:
                        wire.call('Target.detachFromTarget', dict(sessionId=sid))

                    local = 'local:' + str(os.getuid())
                    order = receipt.Creation(local, origin, 'Example', 'Done', 'request', 'Service', 'Key')
                    issuer = Issuer()
                    auth = []

                    def authorized(o, i):
                        auth.append(o)
                        return o == order and i == task.identity and task.engine.relay.private_phase

                    issuer.authorized = authorized
                    labels = dict(name=task.identity.task, task_id=client.id, session_id=client.id)

                    def request(o=order, route=None, **kwargs):
                        route = route or dict(source='cli')
                        current = set_session_vars(session_id=client.id, session_key=client.id, **route)
                        try:
                            response = provider.provision_private(o, issuer, **dict(labels, **kwargs))
                            assert issuer.marker not in str(response)
                            return response
                        finally:
                            clear_session_vars(current)

                    # Test hook locks the loaded plugin's Keychain backend to this test file,
                    # including the independent preflight dictionary checks before SecItem calls.
                    with (
                        patch.object(vault.Keychain, '_destination', file._destination),
                        patch.object(vault.Keychain, '_query', file._query),
                    ):
                        denied = [
                            request(task_id='foreign'),
                            request(name='alien'),
                            request(session_id='other'),
                            request(vars(order)),
                            request(replace(order, owner='other')),
                            request(replace(order, project='unrelated')),
                            request(replace(order, event='other')),
                            request(
                                replace(order, owner='42'),
                                dict(platform='telegram', chat_id='42', user_id='42', chat_type='group'),
                            ),
                            request(
                                replace(order, owner='77'),
                                dict(platform='telegram', chat_id='77', user_id='77', chat_type='dm'),
                            ),
                        ]
                        assert all(x['creation'] == 'not_authorized' and not x['success'] for x in denied)
                        assert auth == [replace(order, event='other')]
                        assert not issuer.calls and len(provider.independent) == 1
                        result = request()
                        assert result['success'] and result['location'] == 'local_keychain', result
                        again = request()
                        assert again['success'] and again['current_storage'] == 'not_rechecked'
                        assert issuer.calls == 1 and not task.engine.relay.private_phase
                        assert task.engine.target == target
                        assert client.call('original_chrome', action='inspect')['target'] == target
                finally:
                    client.end()
        for path in root.rglob('*'):
            if path.is_file() and not path.is_symlink():
                assert issuer.marker.encode() not in path.read_bytes()
        print(
            json.dumps(
                dict(
                    denials=len(denied),
                    issuances=issuer.calls,
                    verified=1,
                    rechecks=1,
                    added_tools=0,
                    workspace_markers=0,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
