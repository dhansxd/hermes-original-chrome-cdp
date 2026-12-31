"""T11/T13: read-only prompt inspection via main_engine.py --prompt-binding.

The isolated AX test application has no credentials, account controls or open
windows. Never enumerate SecurityAgent, activate a window or send an input.
"""

import hashlib
import inspect
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from threading import Event
from unittest.mock import patch

from ax_peer import ax_peer
from isolated_chrome import different_profile


def picker(observe, update, native):
    """Common observation-only path on the two baselines and both candidate writers."""
    google, apple = 'google_password_manager', 'apple_passwords'
    matched = native._match
    reads = []

    def arrive(*args, **kwargs):
        reply = matched(*args, **kwargs)
        reads.append(reply is not None)
        if len(reads) == 1:
            assert not reply
            update(b'l')
        return reply

    # The pinned GitHub archive predates passive waiting. Record the extra
    # dispatcher call as such, never interpret its initial no_prompt as success.
    legacy = hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest() == (
        '7f324ba737a76759fda11e8f4dcf6fef96cbb32453b4e5a979948259772f19ee'
    )
    assert ('wait_for_prompt' in inspect.signature(native.auth_prompt).parameters) is not legacy
    with patch.object(native, '_match', side_effect=arrive):
        first = observe(wait_for_prompt=not legacy)
        if legacy:
            assert first.get('state') == 'no_prompt' and reads == [False]
            first = observe()
    assert reads == [False, True], 'delayed picker was not observed'
    assert first.get('state') == 'account_required'
    choices = first['choices']
    assert [(row['password_manager'], row['credential_type']) for row in choices] == [
        (apple, 'passkey'),
        (google, 'password'),
    ]
    assert choices[0]['choice'] != choices[1]['choice']
    assert choices[0]['account_ref'] == choices[1]['account_ref']
    for row in choices:
        scoped = observe(password_manager=row['password_manager'])
        assert scoped['state'] == 'account_required' and scoped['choices'] == [row]

    update(b'g')
    missing = observe(password_manager=apple)
    assert missing['state'] == 'provider_unavailable' and not missing.get('choices')
    remaining = observe(password_manager=google)
    assert remaining['state'] == 'account_required' and len(remaining['choices']) == 1
    row = remaining['choices'][0]
    assert (row['password_manager'], row['credential_type']) == (google, 'password')
    update(b'w')
    assert observe().get('state') == 'no_prompt'
    return {
        'delayed_picker': not legacy,
        'inspections': 1 + int(legacy),
        'ordered_sources': 2,
        'scoped_reads': 3,
        'missing_held': True,
    }


def exercise(client, provider, lab, folder, mode, *, parity=False):
    (relay,) = provider.sessions.values()
    (target,) = relay.owned_pages
    assert set(relay.owned_pages) == {target}
    assert any(
        page.get('targetId') == target and page.get('url') == 'https://example.com/'
        for page in relay._inventory()
    )
    adapter = sys.modules[type(provider).__module__]
    native = sys.modules[adapter.auth_prompt.__module__]
    root = Path(__file__).resolve().parents[1]
    # Compare the provider, the native matcher and the underlying relay from
    # the same archive. Importing any candidate module in a baseline is a failure.
    base = type(relay).__bases__[0]
    for module in (adapter, native, sys.modules[base.__module__]):
        assert Path(module.__file__).resolve().parent == root
    matched = native._match
    probes = []

    def observe(*, system=False, password_manager=None, wait_for_prompt=False):
        data = {} if system else {'target': target}
        if password_manager:
            data['password_manager'] = password_manager
        if wait_for_prompt:
            data['wait_for_prompt'] = True
        result = client.call('chrome_profiles', action='auth_prompt', expect_success=False, **data)
        # Only the account labels in the visible picker may name the fixture account.
        without_labels = dict(result, choices=[{k: v for k, v in row.items() if k != 'hint'}
                                                for row in result.get('choices', [])])
        assert 'ada@example.org' not in json.dumps(without_labels)
        assert str(lab.data) not in json.dumps(result)
        return result

    def denied(reply):
        return reply.get('success') is False and 'state' not in reply and 'choices' not in reply

    wire_call = relay.wire.call
    inputs = []

    def read_only(method, *args, **kwargs):
        if method in ('Target.activateTarget', 'Page.bringToFront') or method.startswith('Input.'):
            inputs.append(method)
            raise AssertionError('unexpected CDP input or activation')
        return wire_call(method, *args, **kwargs)

    with ExitStack() as stack:
        update = stack.enter_context(ax_peer(folder, relay, target))
        stack.enter_context(patch.object(relay.wire, 'call', side_effect=read_only))
        update(b'w')
        # Even tab-only inspection normally checks the system for a separate
        # device prompt. Supply the absence of that unrelated signal.
        system = stack.enter_context(patch.object(native, '_chrome_dialog', return_value=False))
        for method in ('press_choice', 'press_button', 'fill_secret'):
            probes.append(
                stack.enter_context(
                    patch.object(native.NativeAX, method, side_effect=AssertionError('read-only AX required'))
                )
            )

        result = observe()
        assert result.get('success') and result.get('state') == 'no_prompt', result
        assert observe(system=True).get('state') == 'no_prompt'
        assert system.called
        if parity:
            counts = picker(observe, update, native)
            assert not inputs and relay.owned_pages == {target}
            for probe in probes:
                probe.assert_not_called()
            print(json.dumps(dict(counts, input_calls=0, same_tab=True)), flush=True)
            return
        system.reset_mock()
        with different_profile(lab), patch.object(native, '_match', wraps=matched) as read:
            checks = {
                'tab_denied': denied(observe()),
                'global_denied': denied(observe(system=True)),
                'no_stale_scan': not read.called and not system.called,
            }
        assert observe().get('state') == 'no_prompt'

        # The real isolated app has already been inspected. Change the profile
        # while the result is in flight, without changing the CDP connection.
        with ExitStack() as late:

            def change(*args, **kwargs):
                reply = matched(*args, **kwargs)
                late.enter_context(different_profile(lab))
                return reply

            with patch.object(native, '_match', side_effect=change) as scan:
                checks['late_denied'] = denied(observe())
                scan.assert_called_once()
        assert observe().get('state') == 'no_prompt'

        if mode == 'independent':
            (task,) = provider.independent.values()
            panel_class = sys.modules[adapter.__package__ + '.original_engine.panel'].Panel
            panel = panel_class(task, '42', revoke=lambda _: None)
            owner = panel.bind(1, 1)
            arrived, release = Event(), Event()

            def delay(*args, **kwargs):
                answer = matched(*args, **kwargs)
                arrived.set()
                assert release.wait(5)
                return answer

            with patch.object(native, '_match', side_effect=delay), ThreadPoolExecutor(max_workers=1) as pool:
                worker = pool.submit(observe)
                try:
                    assert arrived.wait(6)
                    assert owner.receive('42', 'pause', {'revision': panel.seq}) == 'paused'
                    assert owner.receive('42', 'resume', {'revision': panel.seq}) == 'reconcile'
                finally:
                    release.set()
                checks['pause_denied'] = denied(worker.result(timeout=6))
            assert task.phase == 'paused' and task.engine.target == target
            paused_revision = panel.seq
            checks['return_to_tab'] = (
                owner.receive('42', 'resume', {'revision': paused_revision}) == 'resumed'
            )
            if checks['return_to_tab']:
                assert task.phase == 'active' and task.engine.target == target
                assert owner.receive('42', 'resume', {'revision': paused_revision}) == 'stale'
            panel.close()
        assert not inputs and relay.owned_pages == {target}
        for probe in probes:
            probe.assert_not_called()
        print(json.dumps(checks), flush=True)
        assert all(checks.values()), 'unexpected prompt ownership or handback'
