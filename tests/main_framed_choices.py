"""V41: exercise a frame-only preference through the actual Main adapter and dispatcher."""

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main_bridge import (
    ROUTES,
    Task,
    TestSession,
    browser,
    clear_session_vars,
    set_session_vars,
    test_host,
    wait,
)
from main_selection import independent
from frame_decisions_chrome import INSTALL
from isolated_chrome import server
from overlays_chrome import Site, evaluate
from private_chrome import local_tls


def run(runtime, eager):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test home required')
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(initialized=True, local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
    ):
        home = Path(tmp) / 'host'
        root = Path(__file__).resolve().parents[1]
        prefs = {origin: {'Cookies': dict(frame='Notice', button='Necessary', expect='Saved')}}
        settings = dict(execution_mode='independent', engine_runtime=str(runtime), dialog_preferences=prefs)
        tools = ['browser', 'terminal']
        wait(lambda: (lab.data / 'Local State').is_file())
        before = lab.pages()

        def factory(data, profile, *, profile_identity, desktop, check_device):
            assert data == lab.data and profile == 'Default' and desktop is None
            session = TestSession(lab)
            session.profile_identity = profile_identity
            session.check_device = check_device
            return session

        signals = []
        with test_host(home, root, settings=settings, discover=True, eager=eager) as provider:
            provider.data = lab.data
            with patch.object(sys.modules[type(provider).__module__], 'ChromeSession', factory):
                for name, route in ROUTES.items():
                    client = Task(home)
                    token = set_session_vars(session_id=client.id, session_key=client.id, **route)
                    try:

                        def dispatch(action, **args):
                            return independent(client, tools, eager, action=action, **args)

                        target = dispatch('inspect')['target']
                        (task,) = provider.independent.values()
                        assert task.engine.target == target

                        def js(expr):
                            return evaluate(lab, task, expr)

                        # The test controller opens the local fixture, not the model or adapter.
                        wire = lab.control
                        sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))[
                            'sessionId'
                        ]
                        try:
                            wire.call('Page.navigate', dict(url=origin + '/changed'), sid)
                        finally:
                            wire.call('Target.detachFromTarget', dict(sessionId=sid))
                        wait(lambda: js('!!document.querySelector("template")'))
                        assert js(INSTALL)
                        wait(
                            lambda: js(
                                "!!notice.contentDocument?.querySelector('section') && !!work.contentWindow.actions"
                            )
                        )
                        assert js("notice.style.height='258px';true")
                        state = dispatch('inspect')
                        assert state['state'].get('interruption') == 'dialog_pending'
                        intent = dict(
                            origin=origin,
                            action='dialog.choose',
                            label='Necessary',
                            expect='Saved',
                            area='Cookies',
                        )
                        wrong = dispatch('act', intent=intent)
                        assert not wrong['success'] and wrong['status'] == 'dialog_needs_decision'
                        assert js('[actions,notice.contentWindow.actions,work.contentWindow.actions]') == [
                            [],
                            [],
                            [],
                        ]
                        if name == 'cli':
                            decision = dispatch('act', intent=dict(intent, frame='Notice'))
                            assert decision['success'] and decision['status'] == 'verified'
                            assert js('[actions,notice.contentWindow.actions]') == [[], ['cookie']]
                        report = dict(
                            origin=origin, action='reports.open', label='Report', expect='Report ready'
                        )
                        result = dispatch('act', intent=report)
                        assert result['success'] and result['executor'] == 'independent'
                        assert result.get('decisions', 0) == int(name != 'cli')
                        assert js('[actions,notice.contentWindow.actions,work.contentWindow.actions]') == [
                            ['report'],
                            ['cookie'],
                            [],
                        ]
                        assert dispatch('inspect')['target'] == target and lab.pages() == before | {target}
                        signals.append(name)
                    finally:
                        clear_session_vars(token)
                        client.end()
                    assert not provider.sessions and not provider.independent and lab.pages() == before
        assert signals == ['cli', 'desktop', 'telegram']
        print(
            json.dumps(
                dict(
                    direct=eager, channels=signals, denied=3, explicit=1, automatic=2, reports=3, cleanup=True
                )
            )
        )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--eager', action='store_true')
    args = parser.parse_args()
    run(args.runtime.resolve(), args.eager)
