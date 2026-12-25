"""Hermes subagent lifecycle and three simultaneous tasks in a disposable Chrome profile."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hermes_agent.compat import install

install()

from isolated_chrome import browser, server, TestSession
from native_host import Task, test_host
from hermes_cli.plugins import invoke_hook
from private_chrome import local_tls
from private_outcome_chrome import Site
from private_window import wait


def run(runtime, profile):
    settings = dict(execution_mode='independent', engine_runtime=str(runtime.resolve()))
    source = Path(__file__).resolve().parents[1]
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(initialized=True, profile=profile, local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
    ):
        home = Path(folder) / 'host'
        with test_host(home, source, settings=settings) as provider:
            provider.data = lab.data
            adapter = sys.modules[type(provider).__module__]
            before = lab.pages()
            parent, peer, child = (Task(home) for _ in range(3))

            def factory(data, selected, *, profile_identity, desktop, check_device):
                assert data == lab.data and selected == profile and desktop is None
                relay = TestSession(lab)
                relay.profile = selected
                relay.profile_identity = profile_identity
                relay.check_device = check_device
                return relay

            def start(client):
                state = client.call('original_chrome', action='inspect')
                (task,) = (t for t in provider.independent.values() if t.identity.conversation == client.id)
                assert task.identity.profile == profile and task.engine.target == state['target']
                return task

            def visit(target, path):
                wire = lab.control
                sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
                try:
                    wire.call('Page.navigate', dict(url=origin + path), sid)
                    wait(
                        lambda: wire.call(
                            'Runtime.evaluate',
                            dict(
                                expression='location.pathname==='
                                + json.dumps(path)
                                + " && !!document.querySelector('h1')",
                                returnByValue=True,
                            ),
                            sid,
                        )['result'].get('value')
                    )
                finally:
                    wire.call('Target.detachFromTarget', dict(sessionId=sid))

            with patch.object(adapter, 'ChromeSession', factory):
                try:
                    for client in (parent, peer):
                        client.select(profile)
                    one, two = start(parent), start(peer)
                    invoke_hook(
                        'subagent_start',
                        parent_session_id=parent.id,
                        child_session_id=child.id,
                        child_role='reader',
                    )
                    choice = child.call('chrome_profiles', action='list')
                    assert choice['rule_source'] == 'parent' and choice['rule']['profile'] == profile, choice[
                        'rule_source'
                    ]
                    three = start(child)
                    targets = [t.engine.target for t in (one, two, three)]
                    assert len(set(targets)) == 3 and lab.pages() == before | set(targets)
                    for target in targets:
                        visit(target, '/done')
                    # Focus in the peer window cannot retarget the child.
                    lab.control.call('Target.activateTarget', dict(targetId=targets[1]))
                    with one.native_focus():
                        for rival in (two, three):
                            try:
                                with rival.native_focus():
                                    raise AssertionError('second focus owner')
                            except RuntimeError as exc:
                                assert str(exc) == 'focus_busy', str(exc)
                        denied = parent.call('original_chrome', action='inspect', expect_success=False)
                        assert denied.get('error') == 'writer_busy', denied
                    with three.native_focus():
                        pass
                    for client, task in ((child, three), (parent, one), (peer, two)):
                        assert (
                            client.call('original_chrome', action='inspect')['target'] == task.engine.target
                        )
                    proof = dict(origin=origin, account='Example', expect='Dashboard', seconds=5)
                    assert (
                        child.call('original_chrome', action='wait_for', proof=proof)['site_result']
                        == 'verified'
                    )
                    visit(targets[2], '/wrong')
                    rejected = child.call(
                        'original_chrome', action='wait_for', proof=proof, expect_success=False
                    )
                    assert (
                        not rejected['success']
                        and rejected['site_result'] == 'account_mismatch'
                        and rejected['submits'] == 0
                    ), rejected
                    assert three.phase == 'unconfirmed'
                    for client in (parent, peer):
                        assert (
                            client.call('original_chrome', action='wait_for', proof=proof)['site_result']
                            == 'verified'
                        )
                    assert [t.engine.target for t in (one, two, three)] == targets
                    child.end()
                    invoke_hook(
                        'subagent_stop',
                        parent_session_id=parent.id,
                        child_session_id=child.id,
                        child_role='reader',
                        child_status='completed',
                    )
                    assert lab.pages() == before | set(targets[:2])
                    invoke_hook('on_session_finalize', session_id=child.id)
                    assert lab.pages() == before | set(targets[:2]) and child.id not in provider.parents
                    assert parent.call('original_chrome', action='inspect')['target'] == targets[0]
                    assert peer.call('original_chrome', action='inspect')['target'] == targets[1]
                finally:
                    for client in (child, parent, peer):
                        client.end()
                assert not provider.sessions and not provider.independent and lab.pages() == before
                assert Site.submissions == 0
                print(
                    json.dumps(
                        dict(
                            profile=profile,
                            tasks=3,
                            parent_rule=True,
                            focus_denials=2,
                            changed_account_rejected=True,
                            verified=3,
                            submits=Site.submissions,
                            cleanup=True,
                        )
                    )
                )


if __name__ == '__main__':
    run(Path(sys.argv[1]), sys.argv[2])
