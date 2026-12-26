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


def check(lab, task, origin):
    target = task.perform('open', url=origin + '/passive')['target']
    surface = task.engine.surface
    assert surface.check(target) is None, surface.status
    assert evaluate(lab, task, 'actions') == []
    before = window_roles(lab)
    request(lab, target)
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
    assert result == ['pending', 'default'], 'no pending notification request'
    assert observed[-1] == 'native_dialog_pending', 'Chrome permission not confirmed by native observer'
    panel = Panel(task, 'owner')
    try:
        intent = {'origin': origin, 'action': 'reports.open', 'label': 'Report', 'expect': 'Report ready'}
        blocked(task, 'native_dialog_pending', 'act', intent=intent)
        blocked(task, 'native_dialog_pending', 'inspect')
        assert panel.view()['private'] and panel.view()['attention'] == 'dialog_pending'
        assert panel.receive('owner', 'pause', {'revision': 0}) == 'paused'
        assert panel.receive('owner', 'resume', {'revision': 1}) == 'reconcile'
        assert evaluate(lab, task, 'actions') == []
        assert evaluate(lab, task, state) == ['pending', 'default']
        assert surface.check(target) == 'native_dialog_pending'
    finally:
        panel.close()
    print(json.dumps({'blocked': 2, 'early_actions': 0, 'blocked_resume': 1, 'granted': 0}), flush=True)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--visible', action='store_true', required=True)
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

        def probe(session):
            task = Task(Identity(Path(root).resolve(), 'owner', 'permission', 'local', 'Default'), python, session)
            try:
                check(lab, task, origin)
            finally:
                task.stop()

        relay_window(lab, process, 'Default', set(), probe=probe)


if __name__ == '__main__':
    run()
