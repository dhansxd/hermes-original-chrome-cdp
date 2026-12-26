"""V41: explicit frame, heading and notice preferences through the actual Main dispatcher."""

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
from modal_visibility_chrome import MOUNT
from heading_decisions_chrome import HEADING
from notice_decisions_chrome import NOTICE, TEXT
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
        prefs[origin]['Pilihan kuki'] = {'button': 'Necessary', 'expect': 'Saved', 'title_source': 'heading'}
        prefs[origin][TEXT] = {'button': 'Necessary', 'expect': 'Saved', 'title_source': 'notice'}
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
                        report = dict(
                            origin=origin, action='reports.open', label='Report', expect='Report ready'
                        )
                        # An excluded modal is not a second authorization for
                        # the configured button, nor permission to act below it.
                        kind = {'cli': 'inert', 'desktop': 'shadow', 'telegram': 'shadow-frame'}[name]
                        assert js('(' + MOUNT + ')(' + json.dumps(kind) + ')')
                        pending = dispatch('act', intent=report)
                        assert not pending['success'] and pending['error'] == 'dialog_pending', pending
                        assert js('[actions,notice.contentWindow.actions,work.contentWindow.actions]') == [
                            [],
                            [],
                            [],
                        ]
                        assert js('holder.remove();true')
                        if name == 'cli':
                            decision = dispatch('act', intent=dict(intent, frame='Notice'))
                            assert decision['success'] and decision['status'] == 'verified'
                            assert js('[actions,notice.contentWindow.actions]') == [[], ['cookie']]
                        result = dispatch('act', intent=report)
                        assert result['success'] and result['executor'] == 'independent'
                        assert result.get('decisions', 0) == int(name != 'cli')
                        assert js('[actions,notice.contentWindow.actions,work.contentWindow.actions]') == [
                            ['report'],
                            ['cookie'],
                            [],
                        ]
                        assert dispatch('inspect')['target'] == target and lab.pages() == before | {target}
                        # A second choice in the same tab, with a different title source.
                        assert js("""
                            notice.remove();work.remove();out.innerText='Welcome';
                            document.body.append(document.querySelector('template').content.cloneNode(true));
                            document.querySelector('section').setAttribute('aria-label','Pilihan kuki');true""")
                        mismatch = dispatch('act', intent=report)
                        assert not mismatch['success'] and mismatch['error'] == 'dialog_pending', mismatch
                        assert js('actions') == ['report']
                        assert js(HEADING + '(document)')
                        assert js("document.querySelector('section h2').innerText='Pilihan kuki';true")
                        assert dispatch('inspect')['state']['interruption'] == 'dialog_pending'
                        if name == 'desktop':
                            explicit = dispatch('act', intent=dict(intent, area='Pilihan kuki'))
                            assert explicit['success'] and explicit['status'] == 'verified', explicit
                            assert js('actions') == ['report', 'cookie']
                        again = dispatch('act', intent=report)
                        assert again['success'] and again.get('decisions', 0) == int(name != 'desktop'), again
                        assert js('actions') == ['report', 'cookie', 'report']
                        assert dispatch('inspect')['target'] == target and lab.pages() == before | {target}
                        # Same sentence, different source. A title alone cannot claim a notice rule.
                        assert js("""
                            out.innerText='Welcome';proof.innerText='';
                            document.body.append(document.querySelector('template').content.cloneNode(true));true""")
                        assert js(HEADING + '(document)')
                        assert js("document.querySelector('section h2').innerText=" + json.dumps(TEXT) + ";true")
                        held = dispatch('act', intent=report)
                        assert not held['success'] and held['error'] == 'dialog_pending'
                        assert js('actions') == ['report', 'cookie', 'report']
                        assert js("document.querySelector('section h2').remove();true")
                        assert js(NOTICE + '(document)')
                        status = dispatch('inspect')
                        assert status['state']['interruption'] == 'dialog_pending' and TEXT not in json.dumps(status)
                        if name == 'telegram':
                            decision = dispatch('act', intent=dict(intent, area=TEXT))
                            assert decision['success'] and decision['status'] == 'verified'
                            assert js('actions') == ['report', 'cookie', 'report', 'cookie']
                        result = dispatch('act', intent=report)
                        assert result['success'] and result.get('decisions', 0) == int(name != 'telegram')
                        assert TEXT not in json.dumps(result)
                        assert js('actions') == ['report', 'cookie', 'report', 'cookie', 'report']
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
                    direct=eager, channels=signals, denied=12, modal_holds=3,
                    explicit=3, automatic=6, reports=9, cleanup=True
                )
            )
        )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--eager', action='store_true')
    args = parser.parse_args()
    run(args.runtime.resolve(), args.eager)
