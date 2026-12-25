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
