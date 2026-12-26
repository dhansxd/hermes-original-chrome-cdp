"""V04/V09: two turns of one real Main agent around an intervening unrelated session."""

import argparse
import json
import os
import sys
import threading
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main_agent_session import (
    BRIDGE,
    NATIVE,
    ROUTES,
    TOOL,
    AIAgent,
    TestSession,
    browser,
    clear_session_vars,
    endpoint,
    inspect_site,
    server,
    set_session_vars,
    test_host,
    wait,
)


def wrapped(tool, **kwargs):
    return {'name': 'tool_call', 'arguments': {'calls': [{'name': tool, 'arguments': kwargs}]}}


class Steps:
    def __init__(self):
        self.requests = 0
        self.error = None
        self.closed = False
        self.lock = threading.Lock()
        self.pending = None

    def respond(self, data):
        return self.advance(self.receive(data))

    def receive(self, data):
        self.requests += 1
        last = data['messages'][-1]
        if last['role'] == 'tool':
            (call,) = data['messages'][-2]['tool_calls']
            assert call['id'] == last['tool_call_id'] and self.pending
            function = call['function']
            assert self.pending['name'] == function['name']
            assert json.loads(function['arguments']) == self.pending['arguments']
            payload = last['content']
            if 'Current mode: independent' in payload:
                reply = 'second_writer_denied'
            elif 'original Hermes conversation' in payload:
                reply = 'foreign_denied'
            else:
                reply = json.loads(payload)
        else:
            assert self.pending is None and last['role'] == 'user'
            reply = None
        return reply

    def advance(self, reply):
        try:
            self.pending = self.flow.send(reply)
        except StopIteration:
            self.pending = None
            self.complete = True
        return self.pending


def exercise(home, channel, provider, lab, before, *, boundary=None):
    from hermes_cli.lifecycle import invoke_hook

    def begin():
        result = yield BRIDGE
        inspect_site(provider, lab, before, 'independent', result)
        kept = yield wrapped('chrome_profiles', action='keep_window')
        assert kept['success'] and kept['state'] == 'kept' and result['target'] == kept['target']
        assert provider.independent[kept['session']].engine.target == kept['target']

    def peer():
        result = yield wrapped('chrome_profiles', action='list_windows')
        assert result['success'] and not result['windows']
        denied = yield wrapped(TOOL, action='inspect', session=key)
        assert denied == 'foreign_denied'
        assert task.phase == 'parked' and lab.pages() == before | {target}

    def finish():
        windows = yield wrapped('chrome_profiles', action='list_windows')
        (held,) = windows['windows']
        assert held['session'] == key and held['target'] == target and held['state'] == 'parked'
        result = yield wrapped(TOOL, action='inspect', session=key)
        inspect_site(provider, lab, before, 'independent', result)
        assert task.engine.target == target and task.phase == 'active'
        # A competing writer should be rejected by pre_tool_call, not by a provider swap.
        denied = yield {'name': NATIVE, 'arguments': {'session': key, 'code': 'print(1)'}}
        assert denied == 'second_writer_denied'
        inspect_site(provider, lab, before, 'independent', result)
        result = yield wrapped('chrome_profiles', action='close_window', session=key)
        assert result['success'] and result['state'] == 'closed'
        assert task.phase == 'stopped' and lab.pages() == before

    def turn(agent, steps, text, flow, history=None):
        token = set_session_vars(session_id=agent.session_id, session_key=agent.session_id, **ROUTES[channel])
        steps.flow = flow
        steps.complete = False
        try:
            result = agent.run_conversation(text, task_id=uuid.uuid4().hex, conversation_history=history)
            if steps.error:
                raise steps.error
            assert result['completed'] and not result['failed'] and result['final_response'] == 'done'
            assert steps.complete and not steps.pending
            return result['messages']
        finally:
            clear_session_vars(token)

    steps = Steps()
    with server(endpoint(steps)) as base:

        def actor():
            return AIAgent(
                provider='custom',
                base_url=base + '/v1',
                api_key='only-loopback',
                model='oc-lab',
                quiet_mode=True,
                skip_context_files=True,
                skip_memory=True,
                skip_background_review=True,
                max_iterations=6,
                enabled_toolsets=['browser', 'terminal'],
                cwd=str(home.parent),
                session_id=uuid.uuid4().hex,
                platform=channel,
                run_budget_seconds=80,
                **{
                    key: v for key, v in ROUTES[channel].items() if key in ('user_id', 'chat_id', 'chat_type')
                },
            )

        owner = actor()
        try:
            history = turn(
                owner, steps, 'Tolong buka https://example.com dan biarkan jendelanya terbuka.', begin()
            )
            ((key, task),) = provider.independent.items()
            target = task.engine.target
            assert task.phase == 'parked' and lab.pages() == before | {target}
            other = actor()
            try:
                turn(other, steps, 'Adakah jendela yang kusimpan? Periksa jika ada.', peer())
            finally:
                other.close()
            assert task.phase == 'parked' and lab.pages() == before | {target}
            if boundary:
                successor = actor()
                try:
                    old, new = owner.session_id, successor.session_id
                    if boundary == 'compaction':
                        invoke_hook(
                            'post_compaction',
                            session_id=new,
                            old_session_id=old,
                            kind='summarize',
                            reason='manual',
                            before_tokens=8000,
                            after_tokens=2000,
                            messages_removed=10,
                        )
                        assert task.identity.conversation == new, (
                            'committed compaction stranded retained window'
                        )
                        assert provider.owners[key][1:] == (new, new)
                        turn(owner, steps, 'Periksa akses sesi lama.', peer(), history)
                        invoke_hook('on_session_finalize', session_id=old, reason='session_boundary')
                        assert task.phase == 'parked' and lab.pages() == before | {target}
                        turn(successor, steps, 'Periksa tab tadi, lalu tutup jendelanya.', finish(), history)
                    else:
                        if boundary == 'delete':
                            invoke_hook(
                                'on_session_delete',
                                session_id='other',
                                deleted_ids=['other', old],
                                reason='delete',
                            )
                        else:
                            assert boundary == 'reset'
                            invoke_hook(
                                'on_session_reset',
                                session_id=new,
                                old_session_id=old,
                                new_session_id=new,
                                reason='new_session',
                            )
                        assert task.phase == 'stopped' and lab.pages() == before, (
                            'retained window leaked at boundary'
                        )
                finally:
                    successor.close()
            else:
                turn(owner, steps, 'Periksa tab tadi, lalu tutup jendelanya.', finish(), history)
            assert task.phase == 'stopped' and task.engine.proc.poll() is not None
        finally:
            owner.close()
    assert steps.requests == {None: 11, 'compaction': 14, 'delete': 6, 'reset': 6}[boundary]
    assert lab.pages() == before and not provider.sessions and not provider.independent
    assert not provider.profile_choices and not provider.independent_names and not provider.owners
    print(
        json.dumps(
            {
                'channel': channel,
                'parked': True,
                'peer_held': True,
                'boundary': boundary,
                'resumed': boundary in (None, 'compaction'),
                'native_denied': boundary in (None, 'compaction'),
                'closed': True,
                'requests': steps.requests,
            }
        )
    )


def run(runtime, channels, *, boundary=None):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires disposable host')
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as tmp, browser(initialized=True, public_example=True) as lab:
        home = Path(tmp) / 'host'
        wait(lambda: (lab.data / 'Local State').is_file())
        before = lab.pages()
        settings = {'execution_mode': 'independent', 'engine_runtime': str(Path(runtime).resolve())}
        with test_host(home, root, settings=settings, discover=True) as provider:
            provider.data = lab.data

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                session = TestSession(lab)
                session.profile_identity = profile_identity
                session.check_device = check_device
                return session

            with patch.object(sys.modules[type(provider).__module__], 'ChromeSession', factory):
                for channel in channels:
                    exercise(home, channel, provider, lab, before, boundary=boundary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime')
    parser.add_argument('channels', nargs='*')
    parser.add_argument('--boundary', choices=['compaction', 'delete', 'reset'])
    args = parser.parse_args()
    run(args.runtime, args.channels or ROUTES, boundary=args.boundary)
