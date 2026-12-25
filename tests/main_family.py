"""Hermes subagent lifecycle in one or two concurrent, disposable Chrome instances."""

import json
import sys
from contextlib import ExitStack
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


def run(runtime, profile, peer_profile=None):
    peer_profile = peer_profile or profile
    settings = dict(execution_mode='independent', engine_runtime=str(runtime.resolve()))
    source = Path(__file__).resolve().parents[1]
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(initialized=True, profile=profile, local_cert_pin=pin) as lab,
        ExitStack() as stack,
        server(Site, tls=tls) as origin,
    ):
        labs = {profile: lab}
        if peer_profile != profile:
            labs[peer_profile] = stack.enter_context(
                browser(initialized=True, profile=peer_profile, local_cert_pin=pin)
            )
        peer_lab = labs[peer_profile]

        def pages():
            return set().union(*(x.pages() for x in labs.values()))

        home = Path(folder) / 'host'
        with test_host(home, source, settings=settings) as provider:
            provider.data = lab.data
            adapter = sys.modules[type(provider).__module__]
            before = pages()
            parent, peer, child = (Task(home) for _ in range(3))

            # Chrome headless cannot start a second process on a locked data root.
            # Bind *only the host test* to a union of real inventories. Use the original
            # lookup, ownership and identity checks in the exact corresponding data root.
            if len(labs) > 1:
                inventory, lookup, verify = adapter.list_profiles, adapter.get_profile, adapter.verify_profile

                def all_profiles(data):
                    assert data == lab.data
                    return [p for key, item in labs.items() for p in inventory(item.data) if p.id == key]

                def selected_profile(identifier, data):
                    assert data == lab.data
                    return lookup(identifier, labs[identifier].data)

                def verify_current(item, data):
                    assert data == lab.data
                    return verify(item, labs[item.id].data)

                stack.enter_context(patch.object(adapter, 'list_profiles', all_profiles))
                stack.enter_context(patch.object(adapter, 'get_profile', selected_profile))
                stack.enter_context(patch.object(adapter, 'verify_profile', verify_current))
                assert len({p.identity for p in all_profiles(lab.data)}) == 2

            def factory(data, selected, *, profile_identity, desktop, check_device):
                assert data == lab.data and selected in labs and desktop is None
                relay = TestSession(labs[selected])
                relay.profile = selected
                relay.profile_identity = profile_identity
                relay.check_device = check_device
                return relay

            def start(client):
                state = client.call('original_chrome', action='inspect')
                (task,) = (t for t in provider.independent.values() if t.identity.conversation == client.id)
                expected = peer_profile if client is peer else profile
                assert task.identity.profile == expected and task.engine.target == state['target']
                assert state['target'] in labs[expected].pages()
                assert all(state['target'] not in l.pages() for key, l in labs.items() if key != expected)
                return task

            def visit(target, path, instance=lab):
                wire = instance.control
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
                    # Same origin and key, distinct real profile storage. No page values returned.
                    expected = 'main' if instance is lab else 'peer'
                    probe = f"""(() => {{
                        const expected = {json.dumps(expected)};
                        if (localStorage.getItem('profile') === null)
                            localStorage.setItem('profile', expected);
                        return localStorage.getItem('profile') === expected;
                    }})()"""
                    assert wire.call(
                        'Runtime.evaluate',
                        dict(expression=probe, returnByValue=True),
                        sid,
                    )['result']['value']
                finally:
                    wire.call('Target.detachFromTarget', dict(sessionId=sid))

            with patch.object(adapter, 'ChromeSession', factory):
                try:
                    parent.select(profile)
                    peer.select(peer_profile)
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
                    assert len(set(targets)) == 3 and pages() == before | set(targets)
                    for target, instance in zip(targets, (lab, peer_lab, lab), strict=True):
                        visit(target, '/done', instance)
                    # Focus in the peer window cannot retarget the child.
                    peer_lab.control.call('Target.activateTarget', dict(targetId=targets[1]))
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
                    assert pages() == before | set(targets[:2])
                    invoke_hook('on_session_finalize', session_id=child.id)
                    assert pages() == before | set(targets[:2]) and child.id not in provider.parents
                    assert parent.call('original_chrome', action='inspect')['target'] == targets[0]
                    assert peer.call('original_chrome', action='inspect')['target'] == targets[1]
                finally:
                    for client in (child, parent, peer):
                        client.end()
                assert not provider.sessions and not provider.independent and pages() == before
                assert Site.submissions == 0
                print(
                    json.dumps(
                        dict(
                            profile=profile,
                            peer_profile=peer_profile,
                            chrome_instances=len(labs),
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
    run(Path(sys.argv[1]), *sys.argv[2:])
