"""V45–V47. Hermes dispatcher, task-owned GUI Chrome and signed loopback test panel only."""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import psutil
from isolated_chrome import server
from main_channels import Task, call, wait
from main_monitor import run
from profile_singleton_chrome import discover, identity
from reading_chrome import Page, tab


@contextmanager
def task_window(adapter, lab):
    """Only the browser Popen from this disposable run is eligible for GUI startup."""
    assert lab.visible and sys.platform == 'darwin'
    process = identity(lab)
    roots = discover(lab)
    anchors = {w.anchor for w in roots.values()}
    assert len(anchors) == 2 and anchors == lab.pages()
    startup = sys.modules[adapter.ChromeSession.__module__].startup
    assert startup.accessibility_trusted()
    notify, command = startup.notify_running_chrome, startup.subprocess.run
    sends = 0

    def child_only():
        child = psutil.Process(lab.pid)
        assert child.create_time() == process[1]
        return iter([child])

    def scoped_command(argv, **kwargs):
        if argv[0] != '/bin/launchctl' or argv[1] != 'print':
            raise AssertionError('no LaunchServices or additional application launch allowed')
        return command(argv, **kwargs)

    def scoped_notify(data, owner, args):
        nonlocal sends
        assert not sends and owner == process and data == lab.data
        assert '--profile-directory=Default' in args
        sends += 1
        return notify(data, owner, args)

    with (
        patch.object(psutil, 'process_iter', child_only),
        patch.object(startup, 'subprocess', SimpleNamespace(run=scoped_command)),
        patch.object(startup, 'notify_running_chrome', scoped_notify),
    ):
        yield
    assert sends == 1 and identity(lab) == process and lab.pages() == anchors
    for key in anchors:
        assert lab.control.call('Target.getTargetInfo', {'targetId': key})['targetInfo']['url'] == 'about:blank'


class ScrollProof:
    """Measure only the scroll offsets of five disposable pages owned by this task."""

    def __init__(self, lab, task, targets):
        self.task, self.agent = task, task.engine.target
        self.call = lab.control.call
        self.sessions = {}
        relay = task.engine.relay
        assert lab.visible and relay.data == lab.data and relay.identity['pid'] == lab.pid
        assert len(targets) == 5 and set(targets) == relay.owned_pages == task._tabs
        for key in targets:
            sid = self.call('Target.attachToTarget', {'targetId': key, 'flatten': True})['sessionId']
            self.sessions[key] = sid
            # Same constrained viewport as the existing example.com scroll check.
            self.call('Emulation.setDeviceMetricsOverride', {
                'width': 300, 'height': 120, 'deviceScaleFactor': 1, 'mobile': False,
            }, sid)
            assert self.scroll_state(key) == [True, False], 'test tab does not offer a scroll'

    def scroll_state(self, key):
        assert key in self.task.engine.relay.owned_pages
        return self.call('Runtime.evaluate', {
            'expression': '[document.scrollingElement.scrollHeight > innerHeight + 1, scrollY > 0]',
            'returnByValue': True,
        }, self.sessions[key])['result']['value']

    def confirmed(self, panel):
        changed = {key for key in self.sessions if self.scroll_state(key)[1]}
        return (
            len(changed) == 1 and self.agent not in changed
            and self.task.engine.target == self.agent and self.task.phase == 'paused'
            and panel.handoff and panel.selected == panel.change_slot
            and panel.change_slot == panel.slots[next(iter(changed))]
        )


def lease_boundary(task, post, auth, access):
    """Delay the real profile check across the controller's idle deadline, without changing either clock."""
    panel = task.panel
    control = panel.controller
    relay = task.engine.relay
    check_device = relay.check_device
    seen = control.seen
    idle = sys.modules[type(panel).__module__].CONTROL_IDLE_SECONDS
    deadline = seen + idle
    assert idle == 15 and deadline < panel.deadline

    def delayed():
        check_device()
        assert task.clock() < deadline
        time.sleep(max(0, deadline + 0.1 - task.clock()))

    time.sleep(max(0, deadline - 1.5 - task.clock()))
    with patch.object(relay, 'check_device', side_effect=delayed) as check:
        code, body = post(access, 'status')
        check.assert_called_once()
    assert code == 200 and task.clock() >= deadline
    assert body == 'inactive' and control.expired and control.seen == seen, (
        'late panel status', body.startswith('{'), control.seen != seen,
    )
    assert task.phase == 'paused' and panel.handoff
    assert post(access, 'resume', {'revision': panel.seq}) == (200, 'inactive')
    auth.now = int(time.time())
    code, body = post(auth.launch(), 'describe')
    assert code == 200 and post(access, 'status')[0] == 403
    renewed = json.loads(body)['access']
    state = json.loads(post(renewed, 'status')[1])
    assert state['phase'] == 'paused' and not state['takeover'] and state['changed']
    assert state['revision'] == 5 and state['change_slot'] == panel.selected
    assert post(renewed, 'takeover', {'revision': 5}) == (200, 'taken')
    return renewed


def exercise(home, provider, lab, post, auth, notices, *, site_tls, scroll=False, lease=False):
    route = {'platform': 'telegram', 'chat_id': '42', 'user_id': '42', 'chat_type': 'dm'}
    before = lab.pages()
    client = Task(home)

    def ask(action):
        return call(client, route, {'action': action})

    with server(Page, tls=site_tls) as site:
        try:
            assert ask('inspect').get('success'), 'Hermes could not start the task window'
            (task,) = provider.independent.values()
            relay = task.engine.relay
            assert relay.identity == {'pid': lab.pid, 'started': identity(lab)[1], 'endpoint': lab.ws}
            assert relay.data == lab.data and relay.profile == 'Default'
            # As in main_panel_stop, only the task itself sets up the five loopback pages.
            targets = []
            for i in range(5):
                page = task.perform('new_tab' if i else 'open', url=f'{site}/page/{i}')
                targets.append(page['target'])
            agent, selected = targets[-1], targets[0]
            assert len(set(targets)) == 5 and set(targets) == relay.owned_pages
            assert len({relay.wire.call('Browser.getWindowForTarget', {'targetId': key})['windowId']
                        for key in targets}) == 1
            assert task.engine.target == agent and lab.pages() == before | set(targets)
            proof = ScrollProof(lab, task, targets) if scroll else None
            assert ask('monitor')['status'] == 'monitor_sent'
            panel = task.panel
            auth.start = notices.get(timeout=3).split('=')[-1]
            auth.now = int(time.time())
            code, body = post(auth.launch(), 'describe')
            assert code == 200
            access = json.loads(body)['access']
            assert post(auth.launch(), 'describe')[0] == 403

            def command(action, revision, **fields):
                status, data = post(access, action, {'revision': revision, **fields})
                assert status == 200
                return data

            status = json.loads(post(access, 'status')[1])
            assert status['connected'] and not status['private'] and len(status['tabs']) == 5
            assert command('pause', 0) == 'paused'
            assert command('takeover', 1) == 'taken'
            assert command('select', 2, slot=panel.slots[selected]) == 'selected'
            assert ask('inspect').get('error') == 'task_paused'
            frame = command('preview', 3, notice=True)
            assert not any(value in frame for value in [agent, selected, Page.marker, auth.start])
            assert frame.startswith('{'), 'control tab not available'
            offered = json.loads(frame)
            step = 'down' if scroll else 'expand'
            index = next(i for i, choice in enumerate(offered['choices']) if choice[0] == step)
            item = {'index': index, 'serial': offered['serial']}
            assert command('read_step', 3, **item) == 'view_changed'
            assert command('read_step', 3, **item) == 'stale'
            current, chosen = tab(lab, agent), tab(lab, selected)
            if scroll:
                assert proof.confirmed(panel)
            else:
                wait(lambda: chosen('report.open && openings===1'))
            assert current('!report.open && !openings && !presses')
            assert task.engine.target == agent and task.phase == 'paused'
            revision = 7 if lease else 5
            with ThreadPoolExecutor(max_workers=1) as worker:
                if lease:
                    pending = worker.submit(ask, 'monitor')
                    wait(lambda: panel._waiter is not None)
                    access = lease_boundary(task, post, auth, access)
                    assert ask('inspect').get('error') == 'task_paused'
                recovered = json.loads(post(access, 'resync')[1])
                assert recovered['phase'] == 'paused' and recovered['revision'] == revision
                assert command('resume', revision - 1) == 'stale'
                if lease:
                    assert not pending.done()
                assert command('resume', revision) == 'resumed'
                if lease:
                    result = pending.result(timeout=3)
                    assert result['status'] == 'control_returned' and result['next_action'] == 'inspect'
                    assert result['handback'] == {'other_tabs': 'view_requested'}
            returned = ask('inspect')
            assert returned['target'] == agent and returned['handback'] == {'other_tabs': 'view_requested'}
            if scroll:
                assert chosen('scrollY>0 && !presses') and current('scrollY===0 && !presses')
            else:
                assert chosen('report.open && openings===1') and current('!report.open && !presses')
            assert command('stop', revision + 1) == 'stopped'
            assert relay.cleanup_complete and not provider.sessions and lab.pages() == before
            assert post(access, 'status')[0] == 403 and post(access, 'resync')[0] == 403
            assert notices.empty()
        finally:
            client.end()
    return {
        'gui_session': True,
        'lease_reclaimed': lease,
        'task_tabs': 5,
        'original_tabs_preserved': len(before),
        'second_claim_denied': True,
        'paused_agent_denied': True,
        'other_tab_changes': 1,
        'step': step,
        'replayed': 0,
        'old_resume_denied': True,
        'agent_target_unchanged': True,
        'closed_before_turn_end': True,
        'late_denied': 2,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--visible', action='store_true', required=True)
    parser.add_argument('--scroll', action='store_true')
    parser.add_argument('--lease', action='store_true')
    args = parser.parse_args()
    turn = partial(exercise, scroll=args.scroll, lease=args.lease)
    run(args.runtime.resolve(), turn=turn, local=True, window=task_window)
