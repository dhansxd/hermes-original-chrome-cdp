"""V44/V47: signed Stop vs. Hermes turn end. Only disposable loopback Chrome and TLS."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from isolated_chrome import server
from main_channels import Task, call, wait
from main_monitor import run


def exercise(home, provider, lab, post, identity, notices, *, site_tls):
    route = {'platform': 'telegram', 'chat_id': '42', 'user_id': '42', 'chat_type': 'dm'}
    before = lab.pages()

    def check(mode, site, worker):
        client = Task(home)
        try:

            def ask(action, **fields):
                return call(client, route, dict(action=action, **fields))

            assert ask('inspect')['success']
            (task,) = provider.independent.values()
            relay = task.engine.relay
            # Local page setup through the engine itself, not a change to Main's URL checks.
            for number in range(5):
                task.perform('new_tab' if number else 'open', url=f'{site}/{number}')
            agent = task.engine.target
            assert len(task._tabs) == 5 and task._tabs == relay.owned_pages
            peer = ask('inspect', session='other')['target']
            untouched = before | {peer}
            assert lab.pages() == untouched | task._tabs
            if mode == 'kept':
                kept = call(client, route, {'action': 'keep_window', 'target': agent}, 'chrome_profiles')
                assert kept['state'] == 'kept' and kept['target'] == agent
            if mode == 'observing':
                proof = {'origin': site, 'expect': 'Not yet visible', 'seconds': 12}
                pending = worker.submit(ask, 'wait_for', proof=proof)
            else:
                assert ask('monitor')['status'] == 'monitor_sent'
            identity.start = notices.get(timeout=3).split('=')[-1]
            identity.now = int(time.time())
            code, body = post(identity.launch(), 'describe')
            assert code == 200
            access = json.loads(body)['access']

            def send(action, version, **data):
                return post(access, action, dict(revision=version, **data))

            code, body = post(access, 'status')
            state = json.loads(body)
            assert code == 200 and len(state['tabs']) == 5
            slot = next(tab['slot'] for tab in state['tabs'] if not tab['current'])
            assert send('select', 0, slot=slot) == (200, 'selected')
            assert send('stop', 0) == (200, 'stale')
            assert task.phase == ('observing' if mode == 'observing' else 'active')
            assert task.engine.target == agent
            assert send('pause', 1) == (200, 'paused')
            if mode == 'observing':
                revision = 2
            elif mode == 'paused':
                pending = worker.submit(ask, 'monitor')
                wait(lambda: task.panel._waiter is not None)
                revision = 2
            else:
                assert send('resume', 2) == (200, 'resumed')
                revision = 3

            if mode in ('status', 'resync'):
                # Delay only the reader's profile check, not the relay's cleanup.
                entered, release = Event(), Event()
                check_device = relay.check_device

                def delayed():
                    check_device()
                    if not entered.is_set():
                        entered.set()
                        release.wait(3)

                with patch.object(relay, 'check_device', delayed):
                    poll = worker.submit(post, access, mode)
                    try:
                        assert entered.wait(2)
                        if mode == 'resync':
                            revision += 1
                        assert send('stop', revision) == (200, 'stopped')
                        assert not poll.done() and relay.cleanup_complete and lab.pages() == untouched
                    finally:
                        release.set()
                    assert poll.result(timeout=2) == (200, 'inactive')
            elif mode == 'unconfirmed_cleanup':
                # Force one transport cleanup failure, not a failed Stop.
                with patch.object(relay, 'close', return_value=False) as close:
                    assert send('stop', revision) == (200, 'stopped')
                    close.assert_called_once()
            else:
                assert send('stop', revision) == (200, 'stopped')
            if mode == 'observing':
                observed = pending.result(timeout=3)
                assert not observed['success'] and observed['status'] == 'stopped'
                assert observed['submits'] == 0
            if mode == 'paused':
                assert pending.result(timeout=3)['error'] == 'control_not_returned'
            assert task.phase == 'stopped' and task.panel is None
            assert task.engine.target == agent
            assert send('stop', revision)[0] == send('resume', revision)[0] == 403
            assert post(access, 'resync')[0] == post(access, 'status')[0] == 403
            assert not ask('inspect').get('success') and not ask('monitor').get('success')
            assert notices.empty()
            assert ask('inspect', session='other')['target'] == peer
            if mode in ('kept', 'unconfirmed_cleanup'):
                assert relay in provider.sessions.values() and not relay.cleanup_complete
                assert relay.closed == (mode == 'unconfirmed_cleanup')
                assert lab.pages() == untouched | task._tabs
            else:
                # Do not let on_session_end or test teardown hide a stale live relay.
                assert relay.cleanup_complete and relay not in provider.sessions.values(), (
                    'Stop left a live session before Hermes turn end',
                    len(lab.pages() - untouched),
                )
                assert lab.pages() == untouched
        finally:
            client.end()
        assert relay.cleanup_complete and not provider.sessions and not provider.independent
        assert not provider.owners and lab.pages() == before

    with server(tls=site_tls) as site, ThreadPoolExecutor(1) as worker:
        for mode in ('status', 'resync', 'resumed', 'paused', 'observing', 'kept', 'unconfirmed_cleanup'):
            check(mode, site, worker)
    return {
        'stopped': 7,
        'tabs_closed_before_end': 25,
        'peer_preserved': 7,
        'duplicate_or_late_denied': 28,
        'polls_retired_after_stop': 2,
        'waiters_retired': 2,
        'kept_deferred': 1,
        'cleanup_recovered': 1,
    }


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), turn=exercise, local=True)
