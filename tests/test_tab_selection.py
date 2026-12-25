"""A refused inspection is not equivalent to losing the active target mid-command."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.task import Task, Identity
from original_engine.harness import EngineError


class TabSelection(unittest.TestCase):
    def setUp(self):
        relay = Mock(closed=False, disconnected=False, dialog_sessions=set())
        self.current = dict(type='page', targetId='active')
        self.other = dict(type='page', targetId='own')
        relay._inventory.return_value = [self.current, self.other]
        self.task = Task(Identity(Path('/tmp'), 'owner', 'test', 'local', 'Default'), sys.executable, relay)
        self.engine = self.task.engine
        self.engine.proc = Mock()
        self.engine._owns_socket = Mock(return_value=True)
        self.engine.target = 'active'
        self.engine._fixed_call = Mock()

    def refused(self, target):
        with self.assertRaisesRegex(EngineError, '^target_lost$'):
            self.task.perform('inspect', target=target)
        self.engine._fixed_call.assert_not_called()
        self.assertEqual(self.engine.target, 'active')

    def test_missing_requested_tab_preserves_the_current_writer(self):
        self.refused('not-owned')
        self.assertEqual(self.task.phase, 'active')
        with self.task.writer():
            self.assertTrue(self.task.lock.locked())

    def test_missing_current_target_holds_writer_even_when_another_was_requested(self):
        self.engine.relay._inventory.return_value = [self.other]
        for target in (None, 'active', 'not-owned'):
            self.refused(target)
            self.assertEqual(self.task.phase, 'unconfirmed')

    def test_rejection_does_not_clear_prior_uncertainty(self):
        self.task._phase = 'unconfirmed'
        self.refused('not-owned')
        self.assertEqual(self.task.phase, 'unconfirmed')

    def test_target_loss_during_operation_is_not_a_rejected_selection(self):
        self.engine._fixed_call.side_effect = EngineError('target_lost')
        with self.assertRaisesRegex(EngineError, '^target_lost$'):
            self.task.perform('inspect', target='own')
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.engine._fixed_call.assert_called_once()

    def test_relay_failure_still_holds_writer(self):
        self.engine.relay._inventory.side_effect = OSError('disconnect')
        with self.assertRaisesRegex(EngineError, '^relay_lost$'):
            self.task.perform('inspect', target='not-owned')
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.engine._fixed_call.assert_not_called()
