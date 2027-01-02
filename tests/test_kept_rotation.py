"""Automatic host rotation and explicit resumption of an idle window."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plugin
from original_engine.task import Identity, Task


class RetainedRotation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.config = {'browser': {'cloud_provider': plugin.NAME}}
        self.provider = p = plugin.ChromeProvider({'execution_mode': 'independent'}.get, data=root)
        self.addCleanup(p.unload)
        task = self.task = Task(Identity(root, 'old', 'window', 'local', 'Default'), sys.executable, Mock())
        task.engine.target = 'owned'
        self.assertTrue(task.hold('parked'))
        self.addCleanup(task.stop)
        owner = ('begin', 'old', 'gateway-route')
        self.choice = plugin.SessionProfile(
            owner,
            profile=plugin.ChromeProfile('Default', 'Lab', (1, 2, 3)),
            browser_name='window',
            turn_id='turn',
            parked=True,
            writer='original_chrome',
            kept_title='Held',
        )
        p.owners['window'] = owner
        p.profile_choices['window'] = self.choice
        p.profile_routes['window'] = 'window'
        p.independent['window'] = task
        for data in (p.owners, p.profile_choices, p.profile_routes, p.independent):
            self.addCleanup(data.clear)

    def rotate(self):
        self.provider.compacted(session_id='new', old_session_id='old', kind='summarize', reason='manual')

    def test_gateway_shutdown_detaches_interrupted_public_work_only(self):
        self.provider.windows = Mock()
        self.choice.parked = False
        relay = self.task.engine.relay
        relay.closed = relay.manual_window = False
        relay.private_phase = True
        self.task._phase = 'observing'
        for reason, private, expected in (
            ('interrupted_by_system(gateway_shutdown)', False, True),
            ('interrupted_during_api_call(gateway_shutdown)', False, True),
            ('interrupted_by_system(gateway_shutdown)', True, False),
            ('interrupted_by_user', False, False),
            ('interrupted', False, False),
        ):
            with self.subTest(reason=reason, private=private), patch.object(self.provider, 'finish') as finish:
                relay.detach_only = relay.interrupted_on_close = relay.release_on_close = False
                relay.private_residue = private
                self.provider.ended(session_id='old', interrupted=True, turn_exit_reason=reason)
                finish.assert_called_once()
                self.assertEqual(relay.detach_only, expected)
                self.assertEqual(relay.interrupted_on_close, expected)
                self.assertFalse(relay.release_on_close)
                self.assertFalse(self.choice.parked)

    def test_iteration_budget_does_not_cancel_an_independent_keep(self):
        self.provider.windows = Mock()
        relay = self.task.engine.relay
        for interrupted in (True, False):
            self.task._phase = 'active'
            self.choice.parked = False
            relay.detach_only = relay.release_on_close = False
            with patch.object(self.provider, 'finish') as finish:
                self.provider.ended(session_id='old', turn_exit_reason='max_iterations_reached(12/12)',
                                    interrupted=interrupted)
                finish.assert_called_once()
                self.assertEqual(self.choice.parked, not interrupted)
                self.assertEqual(relay.detach_only, not interrupted)
                self.assertEqual(relay.release_on_close, not interrupted)

    def test_failed_turn_releases_writer_without_closing_the_kept_window(self):
        self.provider.windows = Mock()
        self.choice.parked = False
        self.task._phase = 'active'
        relay = self.task.engine.relay
        self.provider.sessions['lab'] = relay
        self.provider.independent_names['lab'] = 'window'
        relay.lock = self.provider.lock
        relay.window_key, relay.kept_target = ('window', 'writer'), 'owned'
        relay.manual_window = relay.interrupted_on_close = False
        relay.private_residue = relay.private_phase = False
        relay.detach_only = relay.release_on_close = False
        self.provider.ended(session_id='old', task_id='begin', turn_id='turn', failed=True)
        relay.close.assert_called_once()
        self.assertTrue(relay.detach_only and relay.release_on_close)
        self.assertFalse(relay.interrupted_on_close)
        self.assertNotIn('window', self.provider.owners)

    def test_failed_observation_detaches_only_a_clean_public_keep(self):
        self.provider.windows = Mock()
        relay = self.task.engine.relay
        self.task._phase = 'unconfirmed'
        self.choice.parked = False
        relay.kept_target, relay.owned_pages = 'owned', {'owned'}
        relay.private_residue = relay.private_phase = False
        relay.dialog_sessions = set()
        for public in (False, True):
            relay.detach_only = relay.release_on_close = False
            relay.ledger.retained.return_value = public
            with patch.object(self.provider, 'finish') as finish:
                self.provider.ended(session_id='old', completed=True)
                finish.assert_called_once()
                self.assertEqual(relay.release_on_close, public)
                self.assertEqual(self.task.phase, 'unconfirmed')
        for obj, field in ((self.task, 'pending'), (self.task.router, 'outstanding'),
                           (relay, 'private_phase'), (relay, 'private_residue')):
            with patch.object(obj, field, True):
                self.assertFalse(self.task.release_public_keep())

    def select(self, available):
        session = Mock(disconnected=False)
        session.kept_window_exists.return_value = True
        with patch.object(self.provider, '_browser_sessions', return_value=[('id', session)]), \
             patch.object(self.provider, 'verify_at', return_value=self.choice.profile), \
             patch.object(self.task.engine, 'resumable', return_value=available):
            return self.provider.prepare_call(
                'chrome_profiles', dict(action='select', profile='Default', session='window'),
                'next', 'new', 'whatsapp', turn_id='another', config=self.config)

    def test_failed_check_never_transfers_owner(self):
        self.assertEqual(self.select(False)['action'], 'block')
        self.unchanged()
        self.assertTrue(self.choice.parked)

    def test_explicit_idle_id_can_continue_across_channels(self):
        self.assertEqual(self.select(True)['action'], 'modify')
        self.assertEqual(self.choice.owner, ('next', 'new', 'whatsapp'))
        self.assertEqual(self.task.identity.conversation, 'new')
        self.assertFalse(self.choice.parked)
        self.assertEqual(self.provider.prepare_call(
            'chrome_profiles', dict(action='select', profile='Default', session='window'),
            'other', 'other', 'telegram', turn_id='parallel', config=self.config)['action'], 'block')

    def test_handover_cannot_inherit_pending_action(self):
        self.task.router.outstanding = object()
        self.assertEqual(self.select(True)['action'], 'block')
        self.unchanged()

    def unchanged(self):
        self.assertEqual(self.task.identity.conversation, 'old')
        self.assertEqual(self.choice.owner, ('begin', 'old', 'gateway-route'))
        self.assertEqual(self.provider.owners['window'], self.choice.owner)

    def test_route_stays_bound_and_old_owner_cannot_resume(self):
        self.rotate()
        self.rotate()
        task = self.task
        self.assertEqual(self.choice.owner, ('begin', 'new', 'gateway-route'))
        self.assertEqual(self.provider.owners['window'], self.choice.owner)
        self.assertIs(task.identity, task.router.identity)
        self.assertIs(task.identity, task.router.decisions.identity)
        with patch.object(task.engine, 'resumable', return_value=True) as check:
            self.assertFalse(task.resume('old', 'parked'))
            check.assert_not_called()
            self.assertTrue(task.resume('new', 'parked'))
            check.assert_called_once_with('owned')

    def test_inflight_old_target_check_cannot_commit_after_rotation(self):
        def race(target):
            self.rotate()
            return True

        with patch.object(self.task.engine, 'resumable', side_effect=race):
            self.assertFalse(self.task.resume('old', 'parked'))
        self.assertEqual(self.task.phase, 'parked')
        self.assertEqual(self.task.identity.conversation, 'new')

    def test_no_inheritance_for_missing_lineage_and_in_place_notifications(self):
        for kind, old, new in [
            ('summarize', '', 'new'),
            ('summarize', 'old', 'old'),
            ('summarize', 'old', ''),
            ('micro_summarize', 'old', 'new'),
            ('prune_tool_results', 'old', 'new'),
            ('fork', 'old', 'new'),
        ]:
            self.provider.compacted(session_id=new, old_session_id=old, kind=kind)
            self.unchanged()
        self.provider.child_started(parent_session_id='old', child_session_id='new', child_role='worker')
        self.rotate()
        self.unchanged()

    def test_collision_with_live_conversation_and_unconfirmed_state(self):
        p = self.provider
        with patch.dict(p.profile_choices, {'other': plugin.SessionProfile(('other', 'new', 'peer'))}):
            self.rotate()
            self.unchanged()
        with patch.dict(p.waiting, {'old': {'prompt'}}):
            self.rotate()
            self.unchanged()
        for field, value in [
            ('writer', 'browser_exec'),
            ('parked', False),
            ('finished', True),
            ('switching', True),
            ('device', 'peer'),
            ('profile', None),
        ]:
            with self.subTest(field=field), patch.object(self.choice, field, value):
                self.rotate()
                self.unchanged()

    def test_never_migrate_pending_private_action_or_manual_control(self):
        task = self.task
        for obj, field in [
            (task, '_private_binding'),
            (task, 'pending'),
            (task, '_handoff'),
            (task, '_inspection_target'),
            (task, '_handback'),
            (task, 'observation_end'),
            (task.router, 'outstanding'),
            (task.router.decisions, 'pending'),
        ]:
            with self.subTest(field=field), patch.object(obj, field, object()):
                self.rotate()
                self.unchanged()
        for lock in (task.lock, task._viewer):
            with lock:
                self.rotate()
                self.unchanged()
        for phase in ('active', 'paused', 'manual', 'waiting', 'unconfirmed', 'stopped'):
            with self.subTest(phase=phase), patch.object(task, '_phase', phase):
                self.rotate()
                self.unchanged()

    def test_reset_never_finalizes_the_new_conversation(self):
        p = self.provider
        with patch.object(p, 'finalize') as close:
            p.reset(session_id='new', new_session_id='new')
            p.reset(session_id='new', old_session_id='new', new_session_id='new')
            close.assert_not_called()
            p.reset(session_id='new', old_session_id='old', new_session_id='new')
            close.assert_called_once_with('old')
            close.reset_mock()
            p.deleted(session_id='archived', deleted_ids=['archived', 'other', None, 'other', ''])
            self.assertEqual(2, close.call_count)
            self.assertEqual({call.args[0] for call in close.call_args_list}, {'archived', 'other'})
