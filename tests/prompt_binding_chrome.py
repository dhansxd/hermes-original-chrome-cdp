"""T11/T13: read-only prompt inspection via main_engine.py --prompt-binding.

The isolated AX test application has no credentials, account controls or open
windows. Never enumerate SecurityAgent, activate a window or send an input.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Event
from unittest.mock import patch

from isolated_chrome import different_profile
from native_surface_chrome import ax_peer


def exercise(client, provider, lab, folder, mode):
    (relay,) = provider.sessions.values()
    (target,) = relay.owned_pages
    assert set(relay.owned_pages) == {target}
    assert any(
        page.get('targetId') == target and page.get('url') == 'https://example.com/'
        for page in relay._inventory()
    )
    adapter = sys.modules[type(provider).__module__]
    native = sys.modules[adapter.auth_prompt.__module__]
    matched = native._match
    probes = []

    def observe(*, system=False):
        data = {} if system else {'target': target}
        result = client.call('chrome_profiles', action='auth_prompt', expect_success=False, **data)
        assert str(lab.data) not in json.dumps(result)
        return result

    def denied(reply):
        return reply.get('success') is False and 'state' not in reply and 'choices' not in reply

    with ExitStack() as stack:
        update = stack.enter_context(ax_peer(folder, relay, target))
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
            checks['return_to_tab'] = owner.receive('42', 'resume', {'revision': paused_revision}) == 'resumed'
            if checks['return_to_tab']:
                assert task.phase == 'active' and task.engine.target == target
                assert owner.receive('42', 'resume', {'revision': paused_revision}) == 'stale'
            panel.close()
        assert relay.owned_pages == {target}
        for probe in probes:
            probe.assert_not_called()
        print(json.dumps(checks), flush=True)
        assert all(checks.values()), 'unexpected prompt ownership or handback'
