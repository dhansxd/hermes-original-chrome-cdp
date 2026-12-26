"""V41/V47: one real loopback site notification request. No permission decision or OS input."""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate
from private_chrome import local_tls
from private_window import wait
from profile_singleton_chrome import discover, identity, relay_window

from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.native_surface import _reader
from original_engine.panel import Panel
from original_engine.task import Identity, Task


def window_roles(lab):
    """Only roles belonging to the temporary browser PID. No titles, URLs, text or page trees."""
    ax = _reader()
    try:
        ax.deadline = time.monotonic() + 1
        return sorted(
            (ax.text(node, 'AXRole') or '-', ax.text(node, 'AXSubrole') or '-')
            for node in ax.roots(lab.pid)
            if ax.control_pid(node) == lab.pid
        )
    finally:
        ax.clear()


def request(lab, target):
    wire = lab.control.call
    sid = wire('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
    try:
        result = wire(
            'Runtime.evaluate',
            {
                'expression': """(() => {
                    if (!isSecureContext || Notification.permission !== 'default'
                        || window.requestState !== undefined) return false;
                    window.requestState='pending';
                    Notification.requestPermission().then(value => window.requestState=value,
                        () => window.requestState='failed');
                    return true;
                })()""",
                'userGesture': True,
                'returnByValue': True,
            },
            sid,
        )
        assert result['result'].get('value') is True
    finally:
        wire('Target.detachFromTarget', {'sessionId': sid})


def place(session, left):
    # Separate the two disposable windows; never position a window by focus or title.
    (key,) = session.owned_pages
    info = session.wire.call('Browser.getWindowForTarget', {'targetId': key})
    bounds = {'left': left, 'top': 65, 'width': 570, 'height': 520}
    session.wire.call('Browser.setWindowBounds', {'windowId': info['windowId'], 'bounds': bounds})


def check(lab, task, origin, peer, delay_ms):
    target = task.perform('open', url=origin + '/passive')['target']
    surface = task.engine.surface
    assert surface.check(target) is None, surface.status
    assert evaluate(lab, task, 'actions') == []
    before = window_roles(lab)
    intent = {'origin': origin, 'action': 'reports.open', 'label': 'Report', 'expect': 'Report ready'}
    request(lab, target)
    if delay_ms is not None:
        # Do not pre-poll the observer: the next action can arrive while Chrome paints.
        if delay_ms:
            time.sleep(delay_ms / 1000)
        started = time.monotonic()
        try:
            outcome = task.perform('act', intent=intent)
            reason = outcome.get('status')
        except EngineError as error:
            reason = str(error)
        elapsed = round((time.monotonic() - started) * 1000)
        count = len(evaluate(lab, task, 'actions'))
        allowed = ('native_dialog_pending', 'native_surface_unverified')
        print(
            json.dumps({'delay_ms': delay_ms, 'dispatch_ms': elapsed, 'withheld': reason in allowed, 'actions': count}),
            flush=True,
        )
    until = time.monotonic() + 4
    observed = []
    while time.monotonic() < until:
        time.sleep(0.15)
        status = surface.check(target)
        if not observed or status != observed[-1]:
            observed.append(status)
        if status == 'native_dialog_pending':
            break
    state = '[window.requestState, Notification.permission]'
    result = evaluate(lab, task, state)
    print(json.dumps({'before': before, 'during': window_roles(lab), 'status': observed, 'site': result}),
          flush=True)
    if delay_ms is not None:
        assert count == 0 and reason in allowed, 'action not withheld during permission startup'
        assert result == ['pending', 'default']
        assert observed[-1] == 'native_dialog_pending'
        return
    assert result == ['pending', 'default'], 'no pending notification request'
    assert observed[-1] == 'native_dialog_pending', 'Chrome permission not confirmed by native observer'
    panel = Panel(task, 'owner')
    try:
        blocked(task, 'native_dialog_pending', 'act', intent=intent)
        blocked(task, 'native_dialog_pending', 'inspect')
        assert panel.view()['private'] and panel.view()['attention'] == 'dialog_pending'
        assert panel.receive('owner', 'pause', {'revision': 0}) == 'paused'
        assert panel.receive('owner', 'resume', {'revision': 1}) == 'reconcile'
        assert evaluate(lab, task, 'actions') == []
        assert evaluate(lab, task, state) == ['pending', 'default']
        assert surface.check(target) == 'native_dialog_pending'
        if peer is not None:
            assert peer.perform('act', intent=intent)['success']
            assert evaluate(lab, peer, 'actions') == ['report']
            assert evaluate(lab, task, 'actions') == []
            assert evaluate(lab, task, state) == ['pending', 'default']
            assert surface.check(target) == 'native_dialog_pending'
            print(json.dumps({'peer_actions': 1, 'permission_still_pending': True}), flush=True)
    finally:
        panel.close()
    print(json.dumps({'blocked': 2, 'early_actions': 0, 'blocked_resume': 1, 'granted': 0}), flush=True)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--visible', action='store_true', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--peer', action='store_true', help='Exercise a second disposable profile')
    mode.add_argument('--immediate', dest='delay_ms', action='store_const', const=0)
    mode.add_argument('--after-ms', dest='delay_ms', type=int, choices=(180, 320))
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'darwin' or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires a disposable Mac test home')
    python = Distribution(args.runtime.resolve()).python()
    with (
        TemporaryDirectory() as root,
        local_tls() as (tls, pin),
        server(Site, tls=tls) as origin,
        browser(paired=True, local_cert_pin=pin, visible=True) as lab,
    ):
        process = identity(lab)
        roots = discover(lab)
        for view in roots.values():
            assert lab.control.call('Target.closeTarget', {'targetId': view.anchor})['success']
        wait(lambda: not lab.pages())

        workspace = Path(root).resolve()

        def probe(session, peer=None):
            if peer is not None:
                place(session, 0)
            task = Task(Identity(workspace, 'owner', 'permission', 'local', 'Default'), python, session)
            try:
                check(lab, task, origin, peer, args.delay_ms)
            finally:
                task.stop()

        def second_profile(session):
            place(session, 610)
            peer = Task(Identity(workspace, 'peer', 'report', 'local', 'Profile 1'), python, session)
            try:
                url = origin + '/passive'
                key = peer.perform('open', url=url)['target']
                relay_window(lab, process, 'Default', {key}, probe=lambda other: probe(other, peer),
                             anchor_url=url)
            finally:
                peer.stop()

        if args.peer:
            relay_window(lab, process, 'Profile 1', set(), probe=second_profile)
        else:
            relay_window(lab, process, 'Default', set(), probe=probe)


if __name__ == '__main__':
    run()
