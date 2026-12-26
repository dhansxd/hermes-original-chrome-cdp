"""T45: one Hermes conversation, signed owner action and return, no second chat message.

Only the public IANA navigation below. Real dispatcher and tool replies; SSE proposals
and final Telegram delivery are local test controls. Chrome uses an empty profile.
"""

import json
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from main_channels import Platform, Task, bind_live_source, call
from main_kept_turns import (
    ROUTES,
    TOOL,
    AIAgent,
    Steps,
    clear_session_vars,
    endpoint,
    server,
    set_session_vars,
    wait,
    wrapped,
)
from main_monitor import run
from main_public_catalog import ORIGIN, START, check_source, history
from native_surface_chrome import ax_peer
from overlays_chrome import evaluate


def exercise(
    home, provider, lab, post, identity, notices, *, steps=None, challenge_stale=True, reconnect=False
):
    if steps is None:
        steps = Steps()
    # Only bounded non-sensitive progress can be returned to the agent.
    summary = {'agent_tab': 'navigation_verified'}
    session = uuid.uuid4().hex
    source = SimpleNamespace(platform=Platform.TELEGRAM, chat_id='42', key=session)

    def flow():
        if getattr(steps, 'discover', False):
            found = yield {'name': 'tool_search', 'arguments': {'queries': [TOOL], 'limit': 1}}
            assert TOOL in found['tools']
            described = yield {'name': 'tool_describe', 'arguments': {'names': [TOOL]}}
            assert TOOL in described['tools']
        opened = yield wrapped(TOOL, action='open', url=ORIGIN + START)
        (task,) = provider.independent.values()
        steps.task = task
        target = task.engine.target
        assert opened['success'] and opened['target'] == target
        start, url = history(lab, task)
        assert url == ORIGIN + START
        notice = yield wrapped(TOOL, action='monitor')
        assert notice == {'success': True, 'executor': 'independent', 'status': 'monitor_sent'}, notice
        msg = notices.get(timeout=3)
        identity.start = msg.split('=')[-1]
        identity.now = int(time.time())
        code, body = post(identity.launch(), 'describe')
        assert code == 200
        access = json.loads(body)['access']
        labels = json.loads(body)['labels']
        steps.protected = (access, identity.start)
        steps.heartbeat = lambda: post(access, 'status')[0] == 200

        def send(action, revision, **args):
            code, text = post(access, action, {'revision': revision, **args})
            assert code == 200
            return text

        def user():
            # Test orchestration only: do not satisfy the wait until Main is actually in it.
            wait(lambda: task.panel is not None and task.panel._waiter is not None)
            assert task.phase == 'paused' and not task.lock.locked()
            peer = Task(home)
            try:
                other = call(peer, ROUTES['cli'], {'action': 'inspect'})
                assert other['success'] and other['target'] != target
                assert other['target'] in lab.pages() and target in lab.pages()
            finally:
                peer.end()
            assert task.phase == 'paused' and task.panel._waiter is not None
            assert other['target'] not in lab.pages() and task.engine.target == target
            check_source(lab, task, 'Domains', '/domains', False)
            raw = send('preview', 2)
            assert raw != 'hidden'
            frame = json.loads(raw)
            choice = ['follow', labels.index('Domains')]
            assert frame['choices'].count(choice) == 1
            index = frame['choices'].index(choice)
            anchor = frame['anchors'][index]
            assert type(anchor) is int and 0 <= anchor < len(frame['boxes'])
            role, *_, name, state = frame['boxes'][anchor]
            assert role == 4 and name == choice[1] and state != 1
            args = {'index': index, 'serial': frame['serial']}
            assert send('read_step', 2, **args) in ('view_changed', 'reconcile')
            assert send('read_step', 2, **args) == 'stale'
            wait(lambda: history(lab, task) == (start + 1, ORIGIN + '/domains'))
            wait(
                lambda: evaluate(
                    lab,
                    task,
                    "document.readyState==='complete' && document.querySelector('h1')?.innerText.trim()==='Domain Name Services'",
                )
            )
            revision = 3
            if reconnect:
                # The owner lost the reply to the link tap. A returning viewer can
                # read fresh status, but only a new gesture may release Main.
                panel = task.panel
                waiter = panel._waiter
                control = panel.controller
                seen = control.seen
                visit = task._handoff.visits[target]
                code, body = post(access, 'resync')
                assert code == 200
                fresh = json.loads(body)
                assert fresh['revision'] == revision + 1
                assert fresh['takeover'] and fresh['phase'] == 'paused'
                assert any(t['current'] and t['view'] for t in fresh['tabs'])
                assert send('resume', revision) == 'stale'
                assert send('read_step', 2, **args) == 'stale'
                assert task.panel is panel and panel.controller is control and control.seen == seen
                assert panel._waiter is waiter and not waiter.is_set() and task.phase == 'paused'
                assert task._handoff.visits[target] is visit and task.engine.target == target
                revision = fresh['revision']
            assert send('resume', revision) == 'resumed'

        with ax_peer(home.parent, task.engine.relay, target), ThreadPoolExecutor(max_workers=1) as pool:
            assert send('pause', 0) == 'paused'
            assert send('takeover', 1) == 'taken'
            paused = yield wrapped(TOOL, action='inspect')
            assert paused.get('error') == 'task_paused' and paused.get('next_action') == 'monitor', paused
            assert 'action=monitor' in paused['guidance']
            owner = pool.submit(user)
            returned = yield wrapped(TOOL, action=paused['next_action'])
            owner.result(timeout=3)
            assert 'action=inspect' in returned.pop('guidance')
            assert returned == {
                'success': True,
                'executor': 'independent',
                'status': 'control_returned',
                'next_action': 'inspect',
                'handback': summary,
            }, returned
            if challenge_stale:
                # An already prepared command must not reload the page the owner just reached.
                blocked = yield wrapped(TOOL, action='open', url=ORIGIN + '/domains')
                assert 'action=inspect' in blocked.pop('guidance')
                assert blocked == {
                    'success': False,
                    'executor': 'independent',
                    'error': 'inspect_after_takeover',
                    'next_action': 'inspect',
                }, blocked
            state = yield wrapped(TOOL, action=returned['next_action'])
            assert state.get('handback') == summary and state['target'] == target and state['success']
            final = yield wrapped(TOOL, action='inspect')
            assert final['success'] and final['target'] == target and 'handback' not in final
            assert task.panel._waiter is None and notices.empty()
            assert history(lab, task) == (start + 1, ORIGIN + '/domains')
            assert task.router.catalog.list(ORIGIN) == []

    steps.flow = flow()
    token = set_session_vars(session_id=session, session_key=session, **ROUTES['telegram'])
    try:
        with bind_live_source(source), server(endpoint(steps)) as base:
            agent = AIAgent(
                provider='custom',
                base_url=base + '/v1',
                api_key='only-loopback',
                model='oc-lab',
                quiet_mode=True,
                skip_context_files=True,
                skip_memory=True,
                skip_background_review=True,
                max_iterations=11,
                enabled_toolsets=['browser', 'terminal'],
                cwd=str(home.parent),
                session_id=session,
                run_budget_seconds=85,
                **ROUTES['telegram'],
            )
            try:
                result = agent.run_conversation(
                    'Buka '
                    + ORIGIN
                    + START
                    + ' dan kirim panel pantauan. Setelah kukembalikan, periksa tab tanpa mengulang navigasi.',
                    task_id=uuid.uuid4().hex,
                )
                if steps.error:
                    raise steps.error
                assert (
                    steps.complete
                    and result['completed']
                    and not result['failed']
                    and result['final_response'] == 'done'
                )
                raw = json.dumps(result['messages'])
                assert not any(value in raw for value in steps.protected)
                assert sum(m['role'] == 'user' for m in result['messages']) == 1
                catalog_reads = len(getattr(steps, 'lookups', ())) + (
                    2 if getattr(steps, 'discover', False) else 0
                )
                assert catalog_reads <= 2 and steps.requests == 7 + int(challenge_stale) + catalog_reads
            finally:
                agent.close()
                steps.flow.close()
        assert steps.task.phase == 'stopped' and steps.task.panel is None
        assert post(steps.protected[0], 'status')[0] == 403
    finally:
        clear_session_vars(token)
    return {
        'stream_requests': steps.requests,
        'user_messages': 1,
        'owner_links': 1,
        'public_link_anchors': 1,
        'resync_while_waiting': int(reconnect),
        'stale_resume_denied': int(reconnect),
        'stale_commands_denied': int(challenge_stale),
        'handback': summary,
        'same_tab': True,
        'independent_peer': True,
        'notice_revoked': True,
        'cleanup': True,
    }


if __name__ == '__main__':
    assert sys.argv[2:] in ([], ['--reconnect'])
    run(Path(sys.argv[1]).resolve(), links=True, turn=partial(exercise, reconnect=len(sys.argv) == 3))
