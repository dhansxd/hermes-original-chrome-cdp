"""A real JavaScript confirmation is dismissed only by the external test user."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server
from private_chrome import local_tls
from private_window import wait
from overlays_chrome import Site, blocked, evaluate
from original_engine.distribution import Distribution
from original_engine.task import Task, Identity


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
        lab.task() as a,
        lab.task() as b,
    ):
        one = Task(Identity(Path(folder), 'one', 'one', 'local', 'Default'), python, a)
        peer = Task(Identity(Path(folder), 'peer', 'peer', 'local', 'Default'), python, b)
        report = dict(origin=origin, action='reports.open', label='Report', expect='Report ready')
        try:
            target = one.perform('open', url=origin + '/passive')['target']
            peer.perform('open', url=origin + '/passive')
            one.engine.timeout = 2
            wire = lab.control
            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
            try:
                wire.call('Page.enable', {}, sid)
                wire.call(
                    'Runtime.evaluate',
                    dict(
                        expression="""
                    setTimeout(()=>window.accepted=confirm('Disposable site: apply a change?'),50);true
                """
                    ),
                    sid,
                )
                try:
                    wait(lambda: bool(a.dialog_sessions))
                    assert not b.dialog_sessions
                    blocked(one, 'dialog_pending', 'act', intent=report)
                    blocked(one, 'dialog_pending', 'new_tab', url=origin + '/passive')
                    blocked(one, 'dialog_pending', 'inspect')
                    assert peer.perform('act', intent=report)['success']
                    assert a.dialog_sessions
                finally:
                    wire.call('Page.handleJavaScriptDialog', dict(accept=False), sid)
                wait(lambda: not a.dialog_sessions)
            finally:
                wire.call('Target.detachFromTarget', dict(sessionId=sid))
            assert evaluate(lab, one, '[accepted,actions]') == [False, []]
            assert one.perform('inspect')['target'] == target
            assert one.perform('act', intent=report)['success']
            assert evaluate(lab, one, 'actions') == ['report']

            # Suspend the original command in an actual JS confirmation. The test
            # controller declines it after the ordinary command budget has elapsed.
            evaluate(
                lab,
                one,
                """
                document.querySelector('button').onclick=()=>{
                    mark('filter');
                    out.innerText=confirm('Apply a filter?')?'Applied':'Report unchanged';
                };true
            """,
            )
            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
            try:
                wire.call('Page.enable', {}, sid)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    operation = pool.submit(
                        one.perform,
                        'act',
                        intent=dict(report, action='filter.open', expect='Report unchanged'),
                    )
                    try:
                        wait(lambda: bool(a.dialog_sessions))
                        assert peer.perform('inspect')['success']
                        time.sleep(2.35)
                        assert not operation.done(), 'writer lost during user decision'
                    finally:
                        wire.call('Page.handleJavaScriptDialog', dict(accept=False), sid)
                    assert operation.result(timeout=6)['success']
                assert evaluate(lab, one, 'actions') == ['report', 'filter']
                assert one.engine.target == target and not a.dialog_sessions
            finally:
                wire.call('Target.detachFromTarget', dict(sessionId=sid))
        finally:
            one.stop()
            peer.stop()
    print(
        json.dumps(
            dict(
                blocked=3,
                controller_dismissals=2,
                mid_call_resume=True,
                replays=0,
                plugin_responses=0,
                peer_actions=1,
                underlying_actions_before_dismissal=0,
                actions_after_dismissal=1,
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
