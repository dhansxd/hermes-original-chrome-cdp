import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from contextlib import contextmanager

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.harness import EngineError
from original_engine.task import Identity, Task
from original_engine.continuity import wait_for
from original_engine.panel import Panel


class Controls(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.relay = Mock(
            owned_pages={'tab'},
            dialog_sessions=set(),
            closed=False,
            disconnected=False,
            private_phase=False,
            lock=threading.RLock(),
        )
        self.relay._inventory.return_value = [dict(targetId='tab', type='page')]
        self.now = 0
        self.task = Task(
            Identity(root, 'chat', 'task', 'local', 'test'),
            sys.executable,
            self.relay,
            clock=lambda: self.now,
        )
        self.task.engine.target = 'tab'
        self.task._tabs.add('tab')
        self.panel = Panel(self.task, 'owner', ttl=30)

    def action(self, name, n):
        return self.panel.receive('owner', name, dict(revision=n))

    def test_disconnect_does_not_resume_or_reassign(self):
        self.assertEqual(self.action('pause', 0), 'paused')
        self.relay.disconnected = True
        self.assertEqual(self.action('resume', 1), 'reconcile')
        self.assertFalse(json.loads(self.panel.receive('owner', 'status'))['connected'])
        self.panel.close()
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.action('resume', 2), 'inactive')
        self.task.stop()

    def test_pause_during_action_cancels_pending_request_not_the_task(self):
        req = self.task.pending = Mock()
        with self.task.writer():
            self.assertEqual(self.action('pause', 0), 'paused')
            self.assertEqual(self.action('resume', 1), 'reconcile')
        req.receive.assert_called_once_with('owner', 'cancel')
        self.assertEqual(self.action('resume', 2), 'resumed')
        self.assertEqual(self.action('resume', 2), 'stale')
        self.assertEqual(self.action('stop', 3), 'stopped')
        self.assertEqual(self.action('resume', 4), 'inactive')

    def test_expired_control_cannot_start_task(self):
        self.assertEqual(self.action('pause', 0), 'paused')
        self.now = 30
        self.assertEqual(self.action('resume', 1), 'inactive')
        self.assertEqual(self.task.phase, 'paused')

    def test_no_redirect_to_another_target_or_action_through_native_modal(self):
        self.action('pause', 0)
        self.relay.dialog_sessions.add('dialog')
        self.assertEqual(self.action('resume', 1), 'reconcile')
        self.relay.dialog_sessions.clear()
        self.relay._inventory.return_value = [dict(targetId='substitute', type='page')]
        self.assertEqual(self.action('resume', 2), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')

    def test_wait_success_requires_two_checks_of_same_document(self):
        @contextmanager
        def scope(task):
            yield self.relay, 'sid', 'tab'

        results = [('not_ready', None), ('verified', 'one'), ('verified', 'two'), ('verified', 'two')]
        notify = Mock()
        with (
            patch('original_engine.continuity.private_page', scope),
            patch('original_engine.continuity.page_status', side_effect=results) as check,
        ):
            out = wait_for(
                self.task, dict(origin='https://example.com', expect='Ready'), announce=notify, interval=0.001
            )
        self.assertEqual(check.call_count, 4)
        notify.assert_called_once()
        self.assertTrue(out['success'])
        self.assertEqual(out['submits'], 0)

    def test_wait_expiry_never_replays(self):
        @contextmanager
        def scope(task):
            yield self.relay, 'sid', 'tab'

        def expire(*args):
            self.now = 301
            return 'verified', 'tab'

        with (
            patch('original_engine.continuity.private_page', scope),
            patch('original_engine.continuity.page_status', side_effect=expire),
        ):
            out = wait_for(self.task, dict(origin='https://example.com', expect='Ready'))
        self.assertEqual(out['status'], 'expired')
        self.assertEqual(self.task.phase, 'unconfirmed')
        with self.assertRaisesRegex(EngineError, 'task_unconfirmed'), self.task.writer():
            self.fail()

    def test_private_proof_rejected_before_launch(self):
        from original_engine.private_session import prompt

        present = Mock()
        spec = dict(origin='https://example.org', kind='password', purpose='login', field='Password')
        proof = dict(origin=spec['origin'], expect='Home', account='Example')
        for request, receipt in [
            (spec, proof),
            (dict(spec, account='Another'), proof),
            (dict(spec, account='Example'), dict(proof, origin='https://wrong.example')),
        ]:
            with self.assertRaisesRegex(EngineError, 'private_proof_mismatch'):
                prompt(self.task, 'owner', request, present, proof=receipt)
        present.assert_not_called()
        self.relay._inventory.assert_not_called()

    def test_channel_passes_proof_through_without_chat_fallback(self):
        from original_engine.channels import Channels, desktop

        channels = Channels(lambda: {}, Mock())
        spec = dict(origin='https://example.org', kind='password', purpose='document', field='Document')
        proof = dict(origin=spec['origin'], expect='Open')
        with patch('original_engine.channels.prompt', return_value={'site_result': 'verified'}) as submit:
            out = channels.run(
                self.task, spec, platform='desktop', actor='', chat_id='', chat_type='', proof=proof
            )
        self.assertEqual(out['site_result'], 'verified')
        self.assertIs(submit.call_args.args[3], desktop)
        self.assertEqual(submit.call_args.kwargs['proof'], proof)
        channels.post.assert_not_called()

    def test_interruption_invalidates_prior_success_sample(self):
        from original_engine.continuity import observe_attached

        for cause in ('pause', 'dialog'):
            attempts = []

            def probe(*_):
                attempts.append(True)
                if len(attempts) == 2:
                    if cause == 'pause':
                        self.assertEqual(self.action('pause', 0), 'paused')
                        self.assertEqual(self.action('resume', 1), 'resumed')
                    else:
                        self.relay.dialog_sessions.add('sid')
                if len(attempts) == 3:
                    self.relay.dialog_sessions.clear()
                return 'verified', 'same'

            with patch('original_engine.continuity.page_status', side_effect=probe):
                result = observe_attached(self.task, self.relay, 'sid', {'seconds': 1}, interval=0)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual(len(attempts), 4)

    def test_private_modal_without_general_clients_and_engine_removal(self):
        import relay
        from original_engine.private_session import private_page

        self.relay.clients = {}
        self.relay.wire.call.return_value = dict(sessionId='sid')
        self.relay.owned = {'tab'}

        def event(sid, verb):
            relay.ChromeSession._event(self.relay, dict(method='Page.javascriptDialog' + verb, sessionId=sid))

        with self.assertRaisesRegex(EngineError, 'engine_not_installed'):
            with private_page(self.task):
                self.assertTrue(self.relay.private_phase)
                event('peer', 'Opening')
                self.assertFalse(self.relay.dialog_sessions)
                event('sid', 'Opening')
                self.assertEqual(self.relay.dialog_sessions, {'sid'})
                event('sid', 'Closed')
                self.assertFalse(self.relay.dialog_sessions)
                event('sid', 'Opening')
                self.task.engine.python = self.task.identity.workspace / 'removed'
        self.assertFalse(self.relay.dialog_sessions)
        self.assertIsNone(self.relay.private_observer)
        self.assertFalse(self.relay.private_phase)
        self.assertEqual(self.task.phase, 'stopped')
