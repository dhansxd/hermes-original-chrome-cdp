import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.task import Identity
from original_engine.harness import EngineError, Harness
from original_engine.decisions import Decisions


class DecisionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.d = Decisions(Identity(root, 'owner', 'work', 'local', 'Default'))
        self.engine = Mock(target='tab')
        self.origin = 'https://example.com'
        self.state = dict(status='dialog_pending', origin=self.origin, document='1')
        self.rule = {'button': 'Necessary', 'expect': 'Saved'}
        self.prefs = {self.origin: {'Cookies': self.rule}}

    def test_preferences_reject_untrusted_scope_or_incomplete_rule(self):
        for state, prefs in (
            (self.state, {}),
            (dict(self.state, origin='http://example.com'), {'http://example.com': self.prefs[self.origin]}),
            (dict(self.state, origin='https://other.example'), self.prefs),
            (self.state, {self.origin: {'Cookies': dict(self.rule, other='data')}}),
            (self.state, {self.origin: {'Cookies': dict(button='')}}),
            (self.state, {self.origin: {'Cookies': None}}),
            (dict(self.state, document=''), self.prefs),
        ):
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.d.prioritize(self.engine, lambda: True, prefs, state)
        self.engine.ui.assert_not_called()

    def test_heading_source_must_be_explicit_and_exact(self):
        for value in ('', 'Heading', 'auto', True, None, 'heading ', ['heading']):
            prefs = {self.origin: {'Cookies': dict(self.rule, title_source=value)}}
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.d.prioritize(self.engine, lambda: True, prefs, self.state)
        self.engine.ui.assert_not_called()

    def test_title_source_follows_its_rule_after_filtering(self):
        rules = {
            'Other': self.rule,
            'Ignored': dict(self.rule, title_source='auto'),
            'Cookies': dict(self.rule, title_source='heading', frame='Notice'),
        }
        self.engine.ui.side_effect = [
            {'status': 'matched', 'index': 1, 'document': '1:2'},
            {'status': 'dialog_conflict'},
        ]
        with self.assertRaisesRegex(EngineError, 'dialog_pending'):
            self.d.prioritize(self.engine, lambda: True, {self.origin: rules}, self.state)
        lookup, spec = (c.args[0] for c in self.engine.ui.call_args_list)
        self.assertEqual(lookup['names'], ['Other', 'Cookies'])
        self.assertEqual(lookup['frames'], ['', 'Notice'])
        self.assertEqual(lookup['headings'], [False, True])
        self.assertIs(spec['heading'], True)
        self.assertEqual((spec['area'], spec['frame'], spec['document']), ('Cookies', 'Notice', '1:2'))
        self.assertIsNone(self.d.pending)

    def test_notice_source_is_bound_to_one_rule_across_implicit_and_explicit_titles(self):
        rules = {
            'Plain': self.rule,
            'Heading': dict(self.rule, title_source='heading'),
            'Invalid': dict(self.rule, title_source='Notice'),
            'We use cookies.': dict(self.rule, title_source='notice'),
        }
        self.engine.ui.side_effect = [
            {'status': 'matched', 'index': 2, 'document': '1'},
            {'status': 'dialog_conflict'},
        ]
        with self.assertRaisesRegex(EngineError, 'dialog_pending'):
            self.d.prioritize(self.engine, lambda: True, {self.origin: rules}, self.state)
        lookup, probe = (c.args[0] for c in self.engine.ui.call_args_list)
        self.assertEqual(lookup['names'], ['Plain', 'Heading', 'We use cookies.'])
        self.assertEqual(lookup['notices'], [False, False, True])
        self.assertEqual(lookup['headings'], [False, True, False])
        self.assertIs(probe['notice'], True)
        self.assertNotIn('heading', probe)
        self.assertNotIn('press', probe)
        self.assertIsNone(self.d.pending)

    def test_frame_rule_needs_a_real_name_and_a_child_of_the_selected_document(self):
        for value in ('', ' ', True, 123, 'too long' * 30):
            rules = {self.origin: {'Cookies': dict(self.rule, frame=value)}}
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.d.prioritize(self.engine, lambda: True, rules, self.state)
        self.engine.ui.assert_not_called()
        self.rule['frame'] = 'Notice'
        for doc in (None, '1', '1:', '12:20', '1:2:3', 0):
            self.engine.ui.return_value = dict(status='matched', index=0, document=doc)
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.d.prioritize(self.engine, lambda: True, self.prefs, self.state)
        self.assertEqual(self.engine.ui.call_count, 6)
        for invocation in self.engine.ui.call_args_list:
            self.assertEqual(invocation.args[0]['frames'], ['Notice'])
            self.assertEqual(invocation.args[0]['mode'], 'preference')

    def test_frame_name_lookup_cannot_retarget_or_swap_the_child_before_consent(self):
        self.rule['frame'] = 'Notice'
        for change_target in (True, False):
            steps = []
            self.engine.target = 'tab'

            def observe(spec):
                steps.append(spec)
                if spec['mode'] == 'preference':
                    if change_target:
                        self.engine.target = 'second'
                    return dict(status='matched', index=0, document='1:2')
                self.assertEqual(
                    spec,
                    dict(
                        mode='dialog',
                        frame='Notice',
                        document='1:2',
                        origin=self.origin,
                        area='Cookies',
                        label='Necessary',
                        expect='Saved',
                    ),
                )
                return dict(status='ready', document='1:3')

            self.engine.ui.side_effect = observe
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.d.prioritize(self.engine, lambda: True, self.prefs, self.state)
            self.assertEqual(len(steps), 1 if change_target else 2)
            self.assertIsNone(self.d.pending)
            self.assertFalse((self.d.identity.workspace / 'automations.sqlite3').exists())

    def test_lookup_can_only_select_a_configured_ordinal(self):
        for selection in (False, -1, 1, '0', None):
            self.engine.ui.return_value = dict(status='matched', index=selection)
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.d.prioritize(self.engine, lambda: True, self.prefs, self.state)
        for call in self.engine.ui.call_args_list:
            self.assertEqual(
                call.args[0], dict(mode='preference', origin=self.origin, document='1', names=['Cookies'])
            )

    def test_task_stop_during_name_resolution_prevents_click(self):
        active = True

        def select(spec):
            nonlocal active
            active = False
            return dict(status='matched', index=0)

        self.engine.ui.side_effect = select
        with self.assertRaisesRegex(EngineError, 'dialog_pending'):
            self.d.prioritize(self.engine, lambda: active, self.prefs, self.state)
        self.assertEqual(self.engine.ui.call_count, 1)
        self.assertIsNone(self.d.pending)

    def test_target_change_after_press_cannot_use_another_tabs_receipt(self):
        calls = []

        def reply(spec):
            calls.append(spec)
            if spec.get('press'):
                self.engine.target = 'other'
                return dict(status='dispatched')
            return dict(status='verified' if self.engine.target == 'other' else 'ready', document='1')

        self.engine.ui.side_effect = reply
        result = self.d.choose(self.engine, lambda: True, self.origin, 'Cookies', 'Necessary', 'Saved')
        self.assertEqual(result['status'], 'dialog_outcome_pending')
        self.assertFalse(self.d.reconcile(self.engine, lambda: True))
        self.assertEqual(sum(1 for c in calls if c.get('press')), 1)
        self.assertTrue(calls[-1].get('press'))


class DialogBudget(unittest.TestCase):
    def test_suspended_command_has_a_separate_bounded_allowance_and_no_replay(self):
        for opened, expected in ((True, 1.5), (False, 0.5)):
            t = 0.0
            sent = []
            client = Mock()
            relay = Mock(dialog_sessions={'one'} if opened else set())
            engine = Harness(sys.executable, relay, dialog_wait=1)

            def communicate(payload, timeout):
                nonlocal t
                sent.append(payload)
                t += timeout
                raise subprocess.TimeoutExpired('client', timeout)

            client.communicate.side_effect = communicate
            with patch('original_engine.harness.time.monotonic', side_effect=lambda: t):
                with self.assertRaises(subprocess.TimeoutExpired):
                    engine._exchange(client, b'command', 0.5)
            self.assertEqual(t, expected)
            self.assertEqual([v for v in sent if v is not None], [b'command'])

    def test_stop_ends_dialog_allowance(self):
        engine = Harness(sys.executable, Mock(dialog_sessions={'one'}), dialog_wait=60)

        def abort(payload, timeout):
            engine.aborted.set()
            raise subprocess.TimeoutExpired('client', timeout)

        client = Mock()
        client.communicate.side_effect = abort
        with self.assertRaises(subprocess.TimeoutExpired):
            engine._exchange(client, b'command', 0.5)
        self.assertEqual(client.communicate.call_count, 1)
