"""Chrome CDP and an independently controlled AppKit AX peer; no visible macOS windows."""

import json
import os
import select
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import psutil

from isolated_chrome import browser, server
from private_chrome import local_tls
from overlays_chrome import Site, blocked, evaluate, rules
from original_engine.distribution import Distribution
from original_engine.task import Task, Identity
from original_engine.panel import Panel
from original_engine.continuity import wait_for
from original_engine.private_session import prompt
from original_engine.harness import EngineError


@contextmanager
def ax_peer(root, relay, target):
    # Headless Chrome exposes no AXWindows. Use actual target bounds and a separate
    # test application's AX tree. No AX connection to a daily process or the desktop.
    assert sys.platform == 'darwin' and os.environ.get('OC_DISPOSABLE_TEST') == 'yes'
    assert __debug__ and relay.identity is None
    frame = relay.wire.call('Browser.getWindowForTarget', {'targetId': target})['bounds']
    exe = root / 'surface'
    subprocess.run(
        [
            '/usr/bin/clang',
            '-fobjc-arc',
            '-framework',
            'AppKit',
            '-o',
            exe,
            Path(__file__).with_name('ax_surface.m'),
        ],
        check=True,
        timeout=25,
    )
    with subprocess.Popen(
        [exe, *(str(frame[k]) for k in ('left', 'top', 'width', 'height'))],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as proc:

        def expect(line):
            ready, _, _ = select.select([proc.stdout], [], [], 4)
            assert ready and proc.stdout.readline() == line

        def update(action):
            proc.stdin.write(action)
            proc.stdin.flush()
            expect(b'updated\n')

        try:
            expect(b'ready\n')
            identity = dict(pid=proc.pid, started=psutil.Process(proc.pid).create_time())
            with patch.object(relay, 'identity', identity):
                yield update
        finally:
            try:
                proc.communicate(b'q', timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            assert proc.returncode == 0


def permission_negative(lab, target):
    """Headless Chrome decides this request, not the plugin or a grant/reset call."""
    wire = lab.control
    sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
    try:
        outcome = wire.call(
            'Runtime.evaluate',
            dict(
                expression="""(async () => {
              const before = Notification.permission;
              const result = await Notification.requestPermission();
              return [before, result, Notification.permission];
            })()""",
                returnByValue=True,
                userGesture=True,
                awaitPromise=True,
            ),
            sid,
            timeout=4,
        )
        assert outcome['result']['value'] == ['default', 'denied', 'denied']
    finally:
        wire.call('Target.detachFromTarget', dict(sessionId=sid))


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
        lab.task() as a,
        lab.task() as b,
    ):
        root = Path(tmp).resolve()
        one = Task(Identity(root, 'one', 'one', 'local', 'Default'), python, a)
        peer = Task(Identity(root, 'peer', 'peer', 'local', 'Default'), python, b)
        intent = dict(origin=origin, action='reports.open', label='Report', expect='Report ready')
        try:
            target = one.perform('open', url=origin + '/passive')['target']
            peer.perform('open', url=origin + '/passive')
            permission_negative(lab, target)
            with ax_peer(root, a, target) as update:
                surface = one.engine.surface
                assert surface.check(target) is None, surface.status
                elapsed = []
                for _ in range(10):
                    start = time.monotonic()
                    assert not surface.check(target)
                    elapsed.append(time.monotonic() - start)
                panel = Panel(one, 'owner')
                update(b's')
                blocked(one, 'native_dialog_pending', 'act', intent=intent)
                blocked(one, 'native_dialog_pending', 'inspect')
                blocked(one, 'native_dialog_pending', 'new_tab', url=origin + '/permission')
                assert panel.view()['private'] and panel.view()['attention'] == 'dialog_pending'
                assert peer.perform('act', intent=intent)['success']
                assert panel.receive('owner', 'pause', dict(revision=0)) == 'paused'
                assert panel.receive('owner', 'resume', dict(revision=1)) == 'reconcile'
                update(b'd')
                assert panel.receive('owner', 'resume', dict(revision=2)) == 'reconcile'
                assert surface.status == 'native_surface_unverified' and surface.held
                update(b'c')
                assert panel.receive('owner', 'resume', dict(revision=3)) == 'resumed'
                assert not surface.held and not surface.status
                # No command may cross the IPC boundary after the controller
                # paused during the last native check, even for a resolved button.
                reached, release = threading.Event(), threading.Event()
                before_send = []
                observer, action = surface.check, one.engine.ui

                def slow(target):
                    result = observer(target)
                    before_send.append(one.engine.fixed.sequence)
                    reached.set()
                    assert release.wait(4)
                    return result

                def delay(spec):
                    if spec.get('mode') == 'act':
                        with patch.object(surface, 'check', slow):
                            return action(spec)
                    return action(spec)

                with patch.object(one.engine, 'ui', delay), ThreadPoolExecutor(max_workers=1) as pool:
                    op = pool.submit(blocked, one, 'task_paused', 'act', intent=intent)
                    try:
                        assert reached.wait(3)
                        assert panel.receive('owner', 'pause', dict(revision=4)) == 'paused'
                    finally:
                        release.set()
                    op.result(3)
                assert one.phase == 'paused' and before_send == [one.engine.fixed.sequence]
                assert evaluate(lab, one, 'actions') == []
                assert panel.receive('owner', 'resume', dict(revision=5)) == 'resumed'
                panel.close()
                # A native layer appears after the last DOM lookup. No late click is allowed.
                engine = one.engine
                original = engine.ui

                def intervene(spec):
                    if spec.get('mode') == 'act':
                        update(b'p')
                    return original(spec)

                with patch.object(engine, 'ui', intervene):
                    blocked(one, 'native_dialog_pending', 'act', intent=intent)
                assert evaluate(lab, one, 'actions') == []
                update(b'a')
                try:
                    prompt(
                        one,
                        'owner',
                        dict(origin=origin, kind='pin', purpose='document', field='Pin'),
                        lambda request: (_ for _ in ()).throw(AssertionError('presented')),
                    )
                except EngineError as e:
                    assert str(e) == 'native_dialog_pending', str(e)
                else:
                    raise AssertionError('private entry should have stopped')
                assert one.engine.surface is surface and surface.held
                ready = threading.Event()
                notices = []

                def announce(state):
                    notices.append(state)
                    ready.set()

                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(
                        wait_for,
                        one,
                        dict(origin=origin, expect='Welcome', seconds=6),
                        announce=announce,
                        interval=0.1,
                    )
                    assert ready.wait(3) and notices == ['dialog_pending']
                    time.sleep(0.3)
                    assert not future.done()
                    update(b'c')
                    assert future.result(4)['success']
                assert one.engine.surface is surface and one.engine.target == target
                assert evaluate(lab, one, 'actions') == []
                # A late Chrome choice also suspends proof after dispatch. The
                # next request sees page evidence and must not actuate twice.
                previous = one.engine.ui

                def after_press(spec):
                    result = previous(spec)
                    if spec.get('mode') == 'act':
                        update(b'p')
                    return result

                with patch.object(one.engine, 'ui', after_press):
                    blocked(one, 'native_dialog_pending', 'act', intent=intent)
                assert evaluate(lab, one, 'actions') == ['report']
                update(b'c')
                assert one.perform('act', intent=intent)['success']
                assert evaluate(lab, one, 'actions') == ['report']
                one.router.dialog_preferences = rules(origin)
                navigate = one.engine.navigate

                def late(*args, **kwargs):
                    result = navigate(*args, **kwargs)
                    update(b's')
                    return result

                with patch.object(one.engine, 'navigate', late):
                    outcome = one.perform('open', url=origin + '/stack')
                    assert outcome['state']['interruption'] == 'native_dialog_pending'
                    assert 'decisions' not in outcome
                assert evaluate(lab, one, 'actions') == []
                update(b'c')
                assert one.perform('act', intent=intent)['success']
                assert evaluate(lab, one, 'actions') == ['detail', 'base', 'report']
                print(
                    json.dumps(
                        dict(
                            ax_peer='appkit',
                            chrome='headless',
                            pending_refusals=6,
                            dispatches_after_pause=0,
                            replay_after_prompt=0,
                            chrome_permissions_denied=1,
                            refused_resume=2,
                            confirmations=len(notices),
                            peer=1,
                            late_native_overlay=1,
                            ordered_site_dialogs=2,
                            early_clicks=0,
                            max_probe_ms=round(1000 * max(elapsed), 1),
                        )
                    )
                )
        finally:
            one.stop()
            peer.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
