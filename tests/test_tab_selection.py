"""A refused inspection is not equivalent to losing the active target mid-command."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.task import Task, Identity
from original_engine.harness import EngineError
from original_engine.router import Intent
from original_engine.native_surface import _automation_infobar


class ChromeInfobar(unittest.TestCase):
    def test_same_chrome_notice_in_popup_and_regular_window(self):
        for count in (3, 5):
            groups = list(range(count))
            tree = dict.fromkeys(groups, [])
            tree.update(bar=groups)
            tree[1], tree[2] = ['message', 'settings'], ['close']
            labels = dict(bar='Infobar', message='Chrome sedang dikontrol oleh software uji otomatis',
                          settings='Nonaktifkan di setelan', close='Tutup')
            ax = Mock()
            ax.children.side_effect = tree.__getitem__
            ax.control_pid.return_value = 7
            def text(node, field):
                if field == 'AXRole':
                    return 'AXGroup' if node in groups else 'AXStaticText' if node == 'message' else 'AXButton'
                return '' if field == 'AXSubrole' else labels[node]
            ax.text.side_effect = text
            self.assertTrue(_automation_infobar(ax, 'bar', 7))
            self.assertFalse(_automation_infobar(ax, 'bar', 8))
            labels['message'] = 'Different notification'
            self.assertFalse(_automation_infobar(ax, 'bar', 7))


class TabSelection(unittest.TestCase):
    def recovery(self, disconnected=False):
        engine = self.engine
        relay = engine.relay
        relay.private_phase = relay.private_residue = False
        relay.disconnected = disconnected
        relay.owned_pages = set()
        relay.main_window = 2
        relay.wire.call.return_value = {'windowId': 2}
        relay.initial_target = 'replacement'
        relay._open_owned_tab.return_value = {'targetId': 'new'}
        relay.reconnect_active.return_value = []
        engine.replacement = Mock(return_value=MagicMock())
        fresh = engine.replacement.return_value
        fresh.navigate.return_value = {'target': 'replacement', 'state': {}}
        fresh.inspect.return_value = {'target': 'active', 'state': {}}
        engine.close = Mock()
        self.task._tabs = {'active', 'own'}
        self.task._navigation['active'] = 'https://example.org/'
        return relay, fresh

    def test_only_lost_needed_tab_is_recovered_from_same_window(self):
        relay, fresh = self.recovery()
        relay.reconnect_active.return_value = [self.other]
        self.assertFalse(self.task.recover_page()['window_replaced'])
        relay._open_owned_tab.assert_called_once_with('own', 'about:blank')
        fresh.navigate.assert_called_once_with('https://example.org/')
        relay.replace_missing_window.assert_not_called()

    def test_connection_loss_reads_existing_page_without_replaying_navigation(self):
        relay, fresh = self.recovery(True)
        relay.reconnect_active.return_value = [self.current]
        self.assertTrue(self.task.recover_page()['recovered'])
        fresh.inspect.assert_called_once()
        fresh.navigate.assert_not_called()
        relay.replace_missing_window.assert_not_called()

    def test_disconnect_with_unknown_result_never_recreates_the_page(self):
        relay, fresh = self.recovery(True)
        self.task._uncertain(awaiting_read='active')
        with self.assertRaisesRegex(EngineError, '^target_lost$'):
            self.task.recover_page()
        relay.replace_missing_window.assert_not_called()
        relay._open_owned_tab.assert_not_called()
        fresh.navigate.assert_not_called()

    def test_cli_parse_failure_leaves_the_same_task_ready_for_navigation(self):
        relay, _ = self.recovery()
        relay.owned_pages = {'active', 'own'}
        self.engine.surface.check = Mock(return_value=None)
        page = dict(origin='https://example.org', path='/', frame='main', form=True)
        self.engine.ui = Mock(return_value=dict(status='page', page=page))
        self.engine.upstream = Mock(side_effect=[
            dict(status='cli_syntax_error', not_dispatched=True, line=1, offset=3),
            dict(status='dispatched'),
        ])
        error = self.task.perform('act', intent=dict(cli=dict(code='if (')))
        self.assertTrue(error['not_dispatched'])
        self.assertEqual(self.task.phase, 'active')
        result = self.task.perform('act', intent=dict(cli=dict(helper='goto_url', args=['https://example.org/'])))
        self.assertEqual(result['status'], 'executed')
        self.assertEqual(self.engine.target, 'active')

    def test_disconnected_cli_can_check_the_result_after_inspecting_the_original_tab(self):
        relay, fresh = self.recovery()
        relay.owned_pages = {'active', 'own'}
        self.engine.surface.check = Mock(return_value=None)

        def lost(*args, **kwargs):
            relay.disconnected = True
            raise EngineError('outcome_unknown')

        self.task.router.run = Mock(side_effect=lost)
        draft = dict(cli=dict(helper='fill_input', args=['textarea', 'draft']))
        result = self.task.perform('act', intent=draft)
        self.assertEqual(result['error'], 'outcome_unknown')
        relay.reconnect_active.return_value = [self.current, self.other]
        fresh.target, fresh.relay = 'active', relay
        fresh.inspect.return_value = dict(target='active', state=dict(ready='complete'))
        self.task.recover_page()
        relay.disconnected = False
        with self.assertRaisesRegex(EngineError, 'task_unconfirmed'):
            self.task.perform('act', intent=draft)
        self.assertEqual(self.task.perform('inspect')['previous'], 'unconfirmed')
        self.assertEqual(self.task.phase, 'active')
        self.task.router.run.assert_called_once()
        fresh.navigate.assert_not_called()

    def test_disconnected_selected_popup_is_inspected_without_opening_it_again(self):
        relay, fresh = self.recovery(True)
        self.engine.target = 'child'
        self.task._popup_chain = ['child', 'active']
        relay.children = {'child': 'active'}
        relay.owned_pages = {'child', 'active'}
        relay.reconnect_active.return_value = [self.current, dict(type='page', targetId='child')]
        fresh.inspect.return_value = dict(target='child', state={})
        self.assertIsNone(self.task.recover_page('unrelated'))
        relay.reconnect_active.assert_not_called()
        result = self.task.recover_page()
        self.assertTrue(result['recovered'])
        self.assertEqual(result['target'], 'child')
        self.engine.replacement.assert_called_once_with('child')
        fresh.inspect.assert_called_once()
        fresh.navigate.assert_not_called()
        self.assertNotIn('child', self.task._tabs)

    def test_popup_closed_while_disconnected_needs_explicit_inspection_of_opener(self):
        relay, fresh = self.recovery(True)
        self.engine.target = 'child'
        self.task._popup_chain = ['child', 'active']
        relay.reconnect_active.return_value = [self.current]
        relay.owned_pages = {'active'}
        relay.children = {}
        with self.assertRaisesRegex(EngineError, '^target_lost$'):
            self.task.recover_page()
        self.engine.replacement.assert_called_once_with('child')
        self.assertEqual(self.task.phase, 'active')
        fresh.inspect.assert_not_called()
        fresh.navigate.assert_not_called()
        relay.replace_missing_window.assert_not_called()
        relay.disconnected = False
        fresh.relay, fresh.target = relay, 'child'
        fresh.inspect.return_value = dict(target='active', state={})
        self.assertEqual(self.task.perform('inspect', target='active')['target'], 'active')
        self.assertEqual(fresh.target, 'active')
        fresh.inspect.assert_called_once_with('active')

    def test_timer_removed_window_before_target_destroyed_arrives(self):
        relay, fresh = self.recovery()
        relay.kept_target = 'active'
        relay.owned_pages.add('active')
        relay.ledger.retained.return_value = False
        self.assertTrue(self.task.recover_page()['window_replaced'])
        relay.replace_missing_window.assert_called_once()
        fresh.navigate.assert_called_once_with('https://example.org/')

    def test_lost_tab_restores_verified_link_not_start_or_a_second_click(self):
        relay, fresh = self.recovery()
        self.task._origins['active'] = 'https://example.org'
        address = 'https://example.org/report'
        self.task._admit_navigation = Mock(return_value=None)
        self.engine.surface.check = Mock(return_value=None)
        self.task.router.last_landing = (address, 'Report', '')
        self.task.router.run = Mock(return_value=dict(status='verified', route='learned'))
        reply = self.task.perform('act', intent=dict(origin='https://example.org', action='report',
                                                       label='Reports', role='link', expect='Report'))
        self.assertNotIn(address, str(reply))
        fresh.ui.return_value = dict(status='verified', landing=address)
        result = self.task.recover_page()
        self.task._admit_navigation.assert_called_once_with(dict(action='open', url=address))
        fresh.navigate.assert_called_once_with(address)
        self.assertEqual(fresh.ui.call_args.args[0]['mode'], 'proof')
        self.assertEqual(fresh.ui.call_args.args[0]['expect'], 'Report')
        self.assertNotIn('interruption', result['state'])
        self.task.router.run.assert_called_once()

    def test_lost_tab_after_public_read_recovers_the_page_seen_not_the_previous_site(self):
        relay, fresh = self.recovery()
        origin = 'https://example.net'
        address = origin + '/report'
        page = dict(origin=origin, path='/report', frame='main', document='new')
        self.task._origins['active'] = 'https://example.org'
        self.task._admit_navigation = Mock(return_value=None)
        self.engine.surface.check = Mock(return_value=None)
        self.task.router._packages = Mock(return_value=[])
        self.engine.ui = Mock(return_value=dict(status='page', page=page))
        self.engine.read_page = Mock(return_value=dict(status='verified', content='Report', heading='Report'))
        read = self.task.perform('act', intent=dict(origin=origin, action='read_page', effect='read'))
        self.assertTrue(read['success'])
        self.assertEqual(self.task._navigation['active'], address)
        self.assertNotIn('heading', read)
        self.assertNotIn('active', self.task.recovery_addresses())
        fresh.ui.return_value = dict(status='verified', landing=address)
        result = self.task.recover_page()
        self.task._admit_navigation.assert_called_once_with(dict(action='open', url=address))
        fresh.navigate.assert_called_once_with(address)
        self.assertEqual(fresh.ui.call_args.args[0]['page']['origin'], origin)
        self.assertNotIn('interruption', result['state'])
        self.assertEqual(self.task._origins['replacement'], 'https://example.org')

    def test_fresh_page_after_exploration_allows_continuation_and_restores_the_destination(self):
        relay, fresh = self.recovery()
        origin = 'https://example.org'
        self.engine.surface.check = Mock(return_value=None)
        self.task.router.run = Mock(return_value=dict(route='learned', status='unconfirmed', dispatched=True))
        self.task.perform('act', intent=dict(origin=origin, action='open', label='Reports', role='link'))
        self.assertEqual(self.task.phase, 'unconfirmed')
        page = dict(origin=origin, path='/reports', frame='main', document='new')
        self.task.router._packages = Mock(return_value=[])
        self.engine.ui = Mock(return_value=dict(status='page', page=page))
        self.engine.read_page = Mock(return_value=dict(status='verified', content='Reports', heading='Reports'))
        read = self.task.perform('act', intent=dict(origin=origin, action='read_page', effect='read'))
        self.assertEqual((read['status'], read['previous']), ('verified', 'unconfirmed'))
        self.assertEqual(self.task.phase, 'active')
        fresh.ui.return_value = dict(status='verified', landing=origin + '/reports')
        self.task.recover_page()
        fresh.navigate.assert_called_once_with(origin + '/reports')
        self.task.router.run.assert_called_once()

    def test_resumed_link_needs_a_fresh_public_read_before_recovery(self):
        relay, fresh = self.recovery()
        self.task._navigation.clear()
        self.task._tabs.clear()
        relay.owned_pages = {'active', 'own'}
        origin = 'https://example.net'
        address = origin + '/report'
        self.task.resume_pages(dict(manual=False, operation='public', navigation={}))
        self.assertEqual(self.task._navigation, {})
        self.engine.surface.check = Mock(return_value=None)
        self.task.router._packages = Mock(return_value=[])
        page = dict(origin=origin, path='/report', frame='main', document='current')
        self.engine.ui = Mock(return_value=dict(status='page', page=page))
        for manual in (True, False):
            relay.manual_window = manual
            self.engine.read_page = Mock(return_value=dict(status='verified', content='Report', heading='Report'))
            read = self.task.perform('act', intent=dict(origin=origin, action='read_page', effect='read'))
            self.assertTrue(read['success'])
            self.assertEqual(self.task._navigation, {} if manual else {'active': address})
            self.assertEqual(self.task.recovery_addresses(), {})
        relay.owned_pages.clear()
        fresh.ui.return_value = dict(status='verified', landing=address)
        self.task.recover_page()
        fresh.navigate.assert_called_once_with(address)
        self.assertEqual(fresh.ui.call_args.args[0]['expect'], 'Report')

    def test_redirect_does_not_verify_another_page_with_same_heading(self):
        relay, fresh = self.recovery()
        self.task._origins['active'] = 'https://example.org'
        self.task._link_proofs['active'] = ('Report', '')
        fresh.ui.return_value = dict(status='verified', landing='https://example.org/other')
        result = self.task.recover_page()
        self.assertEqual(result['state']['interruption'], 'destination_unconfirmed')
        fresh.navigate.assert_called_once()

    def test_recovery_rechecks_host_before_opening_the_window(self):
        relay, fresh = self.recovery()
        self.task._admit_navigation = Mock(return_value='host_url_refused')
        with self.assertRaisesRegex(EngineError, 'host_url_refused'):
            self.task.recover_page()
        relay.replace_missing_window.assert_not_called()
        fresh.navigate.assert_not_called()

    def test_absent_lease_does_not_replace_a_live_page(self):
        relay, fresh = self.recovery()
        relay.kept_target = 'active'
        relay.owned_pages.add('active')
        relay.ledger.retained.return_value = False
        relay.reconnect_active.return_value = [self.current]
        with self.assertRaisesRegex(EngineError, 'window_lease_changed'):
            self.task.recover_page()
        relay.replace_missing_window.assert_not_called()
        fresh.navigate.assert_not_called()

    def test_idle_or_cancelled_task_never_opens_another_window(self):
        relay, fresh = self.recovery()
        for phase in ('parked', 'stopped', 'waiting', 'unconfirmed'):
            self.task._phase = phase
            self.assertIsNone(self.task.recover_page())
        relay.reconnect_active.assert_not_called()
        fresh.navigate.assert_not_called()

    def test_active_task_replaces_closed_window_without_reusing_id(self):
        relay, fresh = self.recovery()
        result = self.task.recover_page()
        self.assertTrue(result['window_replaced'])
        relay.replace_missing_window.assert_called_once()
        fresh.navigate.assert_called_once_with('https://example.org/')
        self.assertNotIn('active', self.task._tabs)
        self.assertIn('replacement', self.task._tabs)

    def setUp(self):
        relay = Mock(closed=False, disconnected=False, dialog_sessions=set())
        self.current = dict(type='page', targetId='active')
        self.other = dict(type='page', targetId='own')
        relay._inventory.return_value = [self.current, self.other]
        self.task = Task(Identity(Path('/tmp'), 'owner', 'test', 'local', 'Default'), sys.executable, relay)
        self.engine = self.task.engine
        self.engine.proc = Mock()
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

    def test_explicit_inspect_of_surviving_task_tab_after_current_tab_closed(self):
        self.task._tabs = {'active', 'own'}
        relay = self.engine.relay
        relay.owned_pages = {'own'}
        relay.private_phase = relay.private_residue = False
        relay._inventory.return_value = [self.other]
        self.engine.surface.check = Mock(side_effect=lambda t: None if t in relay.owned_pages
                                         else 'native_surface_unverified')
        self.engine._fixed_call.return_value = dict(target='own', state={})
        self.assertIsNone(self.task.recover_page('own'))
        result = self.task.perform('inspect', target='own')
        self.assertEqual(result['target'], 'own')
        self.engine.surface.check.assert_called_once_with('own')
        self.engine._fixed_call.assert_called_once()
        relay.reconnect_active.assert_not_called()

    def test_rejection_does_not_clear_prior_uncertainty(self):
        self.task._phase = 'unconfirmed'
        self.refused('not-owned')
        self.assertEqual(self.task.phase, 'unconfirmed')

    def test_current_tab_inspection_after_exploration_allows_cli_read_not_a_receipt(self):
        self.task._tabs = {'active', 'own'}
        self.engine.surface.check = Mock(return_value=None)
        self.task._uncertain(awaiting_read='active')
        self.engine.inspect = Mock(return_value=dict(target='active', state=dict(ready='complete')))
        state = self.engine.inspect.return_value['state']
        for blocked in (dict(ready='loading'), dict(ready='complete', interruption='dialog_pending')):
            with unittest.mock.patch.dict(state, blocked):
                self.task.perform('inspect')
                self.assertEqual(self.task.phase, 'unconfirmed')
        result = self.task.perform('inspect')
        self.assertEqual(result.get('previous'), 'unconfirmed')
        self.assertEqual(self.task.phase, 'active')
        origin = 'chrome://settings'
        page = dict(origin=origin, path='/appearance', frame='main', document='2')
        self.engine.ui = Mock(return_value=dict(status='page', page=page))
        self.engine.upstream = Mock(return_value=dict(status='dispatched', output=dict(title='Appearance')))
        info = dict(origin=origin, action='page_info', effect='read', cli=dict(helper='page_info'))
        read = self.task.perform('act', intent=info)
        self.assertEqual(read['output']['title'], 'Appearance')
        self.engine.upstream.assert_called_once()
        self.task._uncertain()
        self.task.perform('inspect')
        self.assertEqual(self.task.phase, 'unconfirmed')

    def test_unconfirmed_navigation_can_still_read_public_evidence_without_another_action(self):
        self.task._phase = 'unconfirmed'
        self.task._tabs = {'active', 'own'}
        self.engine.surface.check = Mock(return_value=None)
        page = dict(origin='https://example.org', path='/', frame='main', document='1')
        intent = dict(action='read_controls', effect='read', origin=page['origin'])
        controls = [dict(role='button', label='Library')]
        self.task.router._packages = Mock(return_value=[])
        self.task.router.run = Mock(side_effect=AssertionError('read only, not a workflow'))
        with self.assertRaisesRegex(EngineError, '^target_lost$'):
            self.task.perform('act', target='own', intent=intent)
        for action, mode, content in (('read_controls', 'controls', controls), ('read_page', 'read', 'Library')):
            for same, target in ((True, None), (False, None), (True, 'active')):
                self.engine.ui = Mock(side_effect=[
                    dict(status='page', page=page), dict(status='verified', content=content),
                    dict(status='page', page=page if same else dict(page, document='2')),
                ])
                reply = self.task.perform('act', target=target, intent=dict(intent, action=action))
                self.assertEqual([c.args[0]['mode'] for c in self.engine.ui.call_args_list], ['page', mode, 'page'])
                self.assertEqual(reply.get('content'), content if same else None)
                self.assertEqual(reply['success'], same)
                self.assertEqual(reply['previous'], 'unconfirmed')
                self.assertEqual(self.task.phase, 'unconfirmed')
        for change in (dict(action='read_page', account='owner', label='Report', expect='ready'),
                       dict(cli={'helper':'click_at_xy'}),
                       dict(action='open', label='Menu', effect='navigate', expect='Library')):
            with self.assertRaisesRegex(EngineError, '^task_unconfirmed$'):
                self.task.perform('act', intent=intent | change)
        self.task.router.outstanding = ('a different write',)
        with self.assertRaisesRegex(EngineError, '^target_lost$'):
            self.task.perform('act', target='own', intent=intent)
        with self.assertRaisesRegex(EngineError, '^task_unconfirmed$'):
            self.task.perform('act', intent=intent)
        with self.assertRaisesRegex(EngineError, '^task_unconfirmed$'):
            self.task.perform('act', intent=dict(intent, action='read_page'))
        self.task.router.run.assert_not_called()
        self.assertEqual(self.task.phase, 'unconfirmed')

    def test_stop_during_final_check_withholds_completed_read(self):
        self.check_stopped_read('dom', 'content', None)

    def test_stop_during_final_check_withholds_cli_output(self):
        self.check_stopped_read('browser_use', 'output', {'helper': 'page_info'})

    def test_cli_tab_operations_do_not_require_a_site_button_or_heading(self):
        for helper in ('new_tab', 'switch_tab', 'close_tab'):
            for effect in ('navigate', 'interact'):
                args = dict(origin='https://example.org', action=helper, effect=effect, cli=dict(helper=helper))
                intent = Intent.parse(args)
                self.assertEqual((intent.label, intent.expect), ('', ''))
                for extra in (dict(expect_role='button'), dict(account='team'), dict(effect='submit', event='send')):
                    with self.assertRaises(EngineError):
                        Intent.parse(args | extra)

    def test_tab_metadata_uses_cli_even_when_dom_is_unavailable(self):
        self.engine.relay._inventory.return_value = [self.current]
        self.engine.surface.check = Mock(return_value=None)
        self.engine.ui = Mock(return_value=dict(status='unsupported_page'))
        self.engine.upstream = Mock()
        for helper, output in [('current_tab', self.current), ('list_tabs', [self.current])]:
            for effect in ({}, {'effect': 'read'}):
                with self.subTest(helper=helper, effect=effect):
                    call = dict(helper=helper)
                    self.engine.upstream.reset_mock()
                    self.engine.upstream.return_value = dict(status='dispatched', output=output)
                    result = self.task.perform('act', intent=dict(cli=call, **effect))
                    self.assertTrue(result['success'])
                    self.assertEqual(result['output'], output)
                    self.assertEqual(self.task.phase, 'active')
                    self.engine.upstream.assert_called_once_with(None, call)
        self.engine.ui.assert_not_called()

    def test_tab_read_with_an_origin_still_checks_the_page(self):
        self.engine.relay._inventory.return_value = [self.current]
        self.engine.surface.check = Mock(return_value=None)
        page = dict(frame='main', origin='https://other.example')
        self.engine.ui = Mock(return_value=dict(status='page', page=page))
        self.engine.upstream = Mock()
        result = self.task.perform('act', intent=dict(origin='https://app.example', effect='read',
                                                      cli=dict(helper='current_tab')))
        self.assertEqual(result['status'], 'origin_changed')
        self.engine.upstream.assert_not_called()

    def test_cli_close_requires_the_closed_id_and_its_disappearance(self):
        self.engine.env, self.engine.root = {}, Path('/tmp')
        self.engine.surface.check = Mock(return_value=None)
        relay = self.engine.relay
        def close(*args):
            relay.owned_pages.remove('active')
            relay._inventory.return_value = [self.other]
            return b'OC_RESULT:{"target":"active","state":{"status":"dispatched","output":"active"}}'

        with unittest.mock.patch('original_engine.harness.subprocess.Popen') as process:
            process.return_value.returncode = 0
            self.engine._exchange = Mock(side_effect=close)
            for helper in ('click', 'close_tab'):
                relay.owned_pages = {'active', 'own'}
                relay._inventory.return_value = [self.current, self.other]
                if helper == 'click':
                    with self.assertRaisesRegex(EngineError, '^target_lost$'):
                        self.engine.upstream({}, dict(helper=helper))
                else:
                    reply = self.engine.upstream({}, dict(helper=helper))
                    self.assertEqual(reply, dict(status='tab_closed', output='active'))

    def test_cli_close_background_tab_preserves_the_selected_recovery_address(self):
        self.engine.env, self.engine.root = {}, Path('/tmp')
        self.engine.surface.check = Mock(return_value=None)
        relay = self.engine.relay
        relay.owned_pages = {'active', 'own'}
        self.task._tabs = {'active', 'own'}
        self.task._navigation = {'active': 'https://example.org/', 'own': 'https://example.net/'}

        def close(*args):
            relay.owned_pages.remove('own')
            relay._inventory.return_value = [self.current]
            return b'OC_RESULT:{"target":"active","state":{"status":"dispatched","output":"own"}}'
        with unittest.mock.patch('original_engine.harness.subprocess.Popen') as process:
            process.return_value.returncode = 0
            self.engine._exchange = Mock(side_effect=close)
            reply = self.task.perform('act', intent=dict(cli=dict(helper='close_tab', args=['own'])))
        self.assertEqual(reply['status'], 'tab_closed')
        self.assertEqual(reply['target'], 'active')
        self.assertEqual(self.task._navigation, {'active': 'https://example.org/'})
        self.assertEqual(self.engine.target, 'active')
        self.engine._exchange.assert_called_once()

    def test_script_close_uses_chrome_receipt_not_stdout_or_manual_loss(self):
        self.engine.env, self.engine.root = {}, Path('/tmp')
        self.engine.surface.check = Mock(return_value=None)
        relay = self.engine.relay
        relay.cli_closed = set()
        for accepted in (True, False):
            relay._inventory.return_value = [self.current, self.other]
            def close(*args):
                if accepted:
                    relay.cli_closed.add('active')
                relay._inventory.return_value = [self.other]
                return b'OC_RESULT:{"target":"active","state":{"status":"dispatched","output":"custom"}}'
            with unittest.mock.patch('original_engine.harness.subprocess.Popen') as process:
                process.return_value.returncode = 0
                self.engine._exchange = Mock(side_effect=close)
                if accepted:
                    reply = self.engine.upstream({}, dict(code='close_tab()'))
                    self.assertEqual(reply['closed_targets'], ['active'])
                    self.assertEqual((reply['status'],reply['output']), ('tab_closed','custom'))
                else:
                    with self.assertRaisesRegex(EngineError, '^target_lost$'):
                        self.engine.upstream({}, dict(code='print("custom")'))
                self.engine._exchange.assert_called_once()

    def test_cli_new_tab_recovers_its_own_url_without_replaying_the_helper(self):
        relay, fresh = self.recovery()
        self.task._tabs = {'active'}
        pages = [self.current]
        relay._inventory.return_value = pages
        relay.owned_pages = {'active'}
        self.engine.surface.check = Mock(return_value=None)

        def open_tab(page, call):
            pages.append(self.other)
            relay.owned_pages.add('own')
            self.engine.target = 'own'
            return dict(status='dispatched', output='own')

        self.engine.upstream = Mock(side_effect=open_tab)
        url = 'https://example.net/'
        reply = self.task.perform('act', intent=dict(cli=dict(helper='new_tab', args=[url])))
        self.assertEqual(reply['status'], 'executed')
        pages.pop()
        relay.owned_pages.remove('own')
        relay.reconnect_active.return_value = pages
        self.assertFalse(self.task.recover_page()['window_replaced'])
        fresh.navigate.assert_called_once_with(url)
        self.engine.upstream.assert_called_once()
        self.assertEqual(self.task._navigation['active'], 'https://example.org/')

    def test_cli_new_tab_is_a_task_tab_not_a_blocking_popup(self):
        self.task._tabs = {'active'}
        pages = [self.current]
        relay = self.engine.relay
        relay._inventory.return_value = pages
        relay.owned_pages = {'active'}
        self.engine.surface.check = Mock(return_value=None)

        def open_tab(*args, **kwargs):
            pages.append(self.other)
            relay.owned_pages.add('own')
            self.engine.target = 'own'
            return dict(route='browser_use', status='dispatched', output='own')

        self.task.router.run = Mock(side_effect=open_tab)
        reply = self.task.perform('act', intent=dict(origin='https://example.org', action='visit',
                                  label='Visit', expect='Page', cli=dict(helper='new_tab')))
        self.assertEqual(reply['status'], 'unconfirmed')
        self.assertEqual(reply['target'], 'own')
        self.assertTrue(reply['dispatched'])
        self.assertNotIn('own', self.task._navigation)
        self.assertFalse(self.task.popup())
        self.engine._fixed_call.return_value = dict(target='own', state=dict(ready='complete'))
        self.task.perform('inspect', target='own')
        self.assertEqual(self.task.phase, 'active')
        self.task.router.run.assert_called_once()

    def test_popup_after_click_is_not_a_login_receipt(self):
        self.task._tabs = {'active', 'own'}
        self.engine.surface.check = Mock(return_value=None)
        pages = [self.current, self.other]
        self.engine.relay._inventory.return_value = pages
        parent = dict(origin='https://example.org', path='/', frame='main',
                      language='id', layout='wide', document='1')
        def ui(spec):
            if spec['mode'] == 'page':
                return dict(status='page', page=parent)
            if spec['mode'] == 'proof':
                self.assertEqual(len(pages), 2, 'must not inspect the opener after a popup')
                return dict(status='ready')
            if spec['mode'] == 'resolve':
                return dict(status='matched', locator='button:nth-of-type(1)')
            self.assertEqual(spec['mode'], 'act')
            pages.append(dict(type='page', targetId='child', openerId='active', url='not-for-output'))
            return dict(status='dispatched')

        self.engine.ui = ui
        with unittest.mock.patch.object(self.task.router, '_packages', return_value=[]), \
                unittest.mock.patch.object(self.task.router, 'catalog', policy=lambda site: (False, 0),
                                            lookup=lambda *args: None, blocked=lambda *args: False):
            reply = self.task.perform('act', intent=dict(origin=parent['origin'], action='add',
                                                         label='Add', expect='Connect'))
        self.assertFalse(reply['success'])
        self.assertEqual(reply['status'], 'child_pending')
        self.assertEqual(reply['child_target'], 'child')
        self.assertNotIn('not-for-output', str(reply))
        self.assertEqual(self.task.phase, 'active')
        with self.assertRaisesRegex(EngineError, 'child_pending'):
            self.task.guard()
        pages.pop()
        self.task.guard()

    def test_explicit_leaf_in_multiple_and_nested_popups(self):
        self.task._tabs = {'active'}
        relay = self.engine.relay
        relay.context = 'ctx'
        relay.owned_pages = {'active', 'one', 'two', 'nested'}
        relay._inventory.return_value = [self.current] + [
            dict(type='page', targetId=t, openerId=p, browserContextId='ctx')
            for t,p in [('one','active'),('two','active'),('nested','one')]]
        for target in relay.owned_pages:
            self.engine.target = target
            self.assertEqual(self.task.popup(selected_child=True), target in ('active', 'one'))

    def test_self_closed_selected_popup_allows_inspection_only_of_its_live_opener(self):
        self.task._tabs = {'active', 'own'}
        relay = self.engine.relay
        relay.context = 'profile'
        relay.owned_pages = {'active', 'own', 'child'}
        relay.children = {'child': 'active'}
        relay.private_phase = relay.private_residue = False
        pages = [self.current, self.other, dict(type='page', targetId='child', openerId='active',
                                               browserContextId='profile')]
        relay._inventory.return_value = pages
        self.engine.surface.check = Mock(side_effect=lambda t: None if t in relay.owned_pages
                                         else 'native_surface_unverified')

        def select(request, target, new):
            self.engine.target = target
            return dict(target=target, state={})

        self.engine._fixed_call.side_effect = select
        with unittest.mock.patch('original_engine.harness.NativeSurface') as surface:
            surface.return_value.check.return_value = None
            self.task.perform('inspect', target='child')
            pages.pop()
            relay.owned_pages.remove('child')
            relay.children.clear()
            # The popup can also vanish before the next control lookup or click.
            for action, intent in [('capabilities', None), ('act', {'cli': {'helper': 'click', 'args': [1]}})]:
                with self.assertRaisesRegex(EngineError, '^target_lost$'):
                    self.task.perform(action, target='child', intent=intent)
                self.assertEqual(self.task.phase, 'active')
                self.assertEqual(self.engine.target, 'child')
            # A routine inspection can be the first indication the popup closed.
            for target in (None, 'child'):
                with self.assertRaisesRegex(EngineError, '^target_lost$'):
                    self.task.perform('inspect', target=target)
                self.assertEqual(self.task.phase, 'active')
                self.assertEqual(self.engine.target, 'child')
            with self.assertRaisesRegex(EngineError, 'native_surface_unverified'):
                self.task.perform('inspect', target='own')
            self.assertEqual(self.engine.target, 'child')
            self.task.router.decisions.pending = {'status': 'unconfirmed'}
            with self.assertRaisesRegex(EngineError, 'dialog_outcome_pending'):
                self.task.perform('inspect', target='active')
            self.task.router.decisions.pending = None
            relay.dialog_sessions.add('pending')
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.task.perform('inspect', target='active')
            self.assertEqual(self.engine.target, 'child')
            relay.dialog_sessions.clear()
            self.engine.surface.check.reset_mock()
            result = self.task.perform('inspect', target='active')
        self.assertEqual(result['target'], 'active')
        self.assertNotIn('site_result', result)
        self.engine.surface.check.assert_called_once_with('active')
        self.assertEqual(self.engine._fixed_call.call_count, 2)

    def test_popup_closing_during_a_read_leaves_its_opener_inspectable(self):
        self.task._tabs = {'active', 'own'}
        relay = self.engine.relay
        relay.context = 'profile'
        relay.private_phase = relay.private_residue = False
        self.engine.surface.check = Mock(side_effect=lambda t: None if t in relay.owned_pages
                                         else 'native_surface_unverified')
        del self.engine._fixed_call
        self.engine.fixed = Mock()
        self.engine.fixed.process.poll.return_value = None

        def reply(worker, body, timeout):
            if self.engine.target == 'child':
                relay.owned_pages.remove('child')
                relay.children.clear()
                pages.pop()
                return b'{"target":"child","state":{}}'
            return b'{"target":"active","state":{"ready":"complete"}}'

        self.engine._exchange = Mock(side_effect=reply)
        for action in ('inspect', 'capabilities', 'read_page', 'read_controls'):
            self.engine.target = 'child'
            self.task._popup_chain = ['child', 'active']
            relay.children = {'child': 'active'}
            relay.owned_pages = {'active', 'own', 'child'}
            pages = [self.current, self.other, dict(type='page', targetId='child', openerId='active',
                                                   browserContextId='profile')]
            relay._inventory.return_value = pages
            intent = dict(origin='https://example.org', action=action, effect='read')
            with self.assertRaisesRegex(EngineError, '^target_lost$'):
                if action.startswith('read_'):
                    self.task.perform('act', target='child', intent=intent)
                else:
                    self.task.perform(action, target='child')
            self.assertEqual(self.task.phase, 'active')
            self.assertEqual(self.engine.target, 'child')
            result = self.task.perform('inspect', target='active')
            self.assertEqual(result['target'], 'active')
            self.assertNotIn('site_result', result)

        # The same loss during a write must still hold the task.
        self.engine.target = 'child'
        self.task._popup_chain = ['child', 'active']
        with self.assertRaisesRegex(EngineError, '^target_lost$'):
            with self.task.writer():
                raise EngineError('target_lost')
        self.assertEqual(self.task.phase, 'unconfirmed')

    def test_popup_closes_during_first_selection(self):
        self.task._tabs = {'active', 'own'}
        relay = self.engine.relay
        relay.private_phase = relay.private_residue = False
        self.engine.surface.check = Mock(return_value=None)
        del self.engine._fixed_call
        self.engine.fixed = Mock()
        self.engine.fixed.process.poll.return_value = None

        def reply(worker, body, timeout):
            if relay.children:
                relay.children.clear()
                relay.owned_pages.remove('child')
                pages.pop()
                if not opener_survives:
                    relay.owned_pages.remove('active')
                    pages.remove(self.current)
                return b'{"target":"child","state":{"ready":"complete"}}'
            return b'{"target":"active","state":{"ready":"complete"}}'

        self.engine._exchange = Mock(side_effect=reply)
        for opener_survives in (True, False):
            pages = [self.current, self.other, {'type': 'page', 'targetId': 'child', 'openerId': 'active'}]
            relay._inventory.return_value = pages
            relay.children = {'child': 'active'}
            relay.owned_pages = {'active', 'own', 'child'}
            self.engine._exchange.reset_mock()
            with unittest.mock.patch('original_engine.harness.NativeSurface') as surface:
                surface.return_value.check.return_value = None
                with self.assertRaisesRegex(EngineError, '^target_lost$'):
                    self.task.perform('inspect', target='child')
            self.engine._exchange.assert_called_once()
            self.assertEqual(self.engine.target, 'active')
            self.assertEqual(self.task.phase, 'active' if opener_survives else 'unconfirmed')
            if opener_survives:
                result = self.task.perform('inspect', target='active')
                self.assertEqual(result['target'], 'active')
                self.assertNotIn('site_result', result)

    def test_nested_popup_closes_after_read_before_selection_is_saved(self):
        self.task._tabs = {'active'}
        relay = self.engine.relay
        relay._inventory.side_effect = lambda: [{'type': 'page', 'targetId': t} for t in relay.owned_pages]
        self.engine.surface.check = Mock(return_value=None)

        def closing(request, target, new):
            self.engine.target = target
            del relay.children[target]
            relay.owned_pages.remove(target)
            return {'target': target, 'state': {'ready': 'complete'}}

        self.engine._fixed_call.side_effect = closing
        with unittest.mock.patch('original_engine.harness.NativeSurface') as surface:
            surface.return_value.check.return_value = None
            for chain in (['middle', 'active'], ['active'], ['leaf', 'middle', 'active']):
                with self.subTest(selected=chain[0]):
                    relay.children = {'middle': 'active', 'leaf': 'middle', 'peer': 'active'}
                    relay.owned_pages = self.task._tabs | relay.children.keys()
                    self.task._popup_chain = chain.copy()
                    self.engine.target = chain[0]
                    self.engine._fixed_call.reset_mock()
                    with self.assertRaisesRegex(EngineError, '^target_lost$'):
                        self.task.perform('inspect', target='leaf')
                    self.engine._fixed_call.assert_called_once()
                    self.assertEqual(self.engine.target, chain[0])
                    self.assertEqual(self.task._popup_chain, chain)
                    self.assertEqual(self.task.phase, 'active')

    def test_nested_popups_close_before_inspection_of_the_original_tab(self):
        self.task._tabs = {'active', 'own'}
        relay = self.engine.relay
        relay.private_phase = relay.private_residue = False
        relay.children = {'first': 'active', 'last': 'first'}
        relay.owned_pages = self.task._tabs | relay.children.keys()
        relay._inventory.side_effect = lambda: [dict(type='page', targetId=t) for t in relay.owned_pages]
        self.engine.surface.check = Mock(side_effect=lambda t: None if t in relay.owned_pages
                                         else 'native_surface_unverified')

        def select(request, target, new):
            self.engine.target = target
            return dict(target=target, state={})

        self.engine._fixed_call.side_effect = select
        with unittest.mock.patch('original_engine.harness.NativeSurface') as surface:
            surface.return_value.check.return_value = None
            self.task.perform('inspect', target='last')
            relay.owned_pages.remove('last')
            del relay.children['last']
            with self.assertRaisesRegex(EngineError, 'native_surface_unverified'):
                self.task.perform('inspect', target='active')  # first is still open
            relay.owned_pages.remove('first')
            relay.children.clear()
            with self.assertRaisesRegex(EngineError, 'native_surface_unverified'):
                self.task.perform('inspect', target='own')
            result = self.task.perform('inspect', target='active')
        self.assertEqual(result['target'], 'active')
        self.assertEqual(self.engine._fixed_call.call_count, 2)

    def test_owned_popup_is_actionable_in_the_opening_turn_not_behind_it(self):
        self.task._tabs = {'active', 'own'}
        relay = self.engine.relay
        relay.context = 'profile'
        relay.owned_pages = {'active', 'own', 'child'}
        child = dict(type='page', targetId='child', openerId='active', browserContextId='profile')
        pages = [self.current, self.other, child]
        relay._inventory.return_value = pages
        self.engine.surface.check = Mock(return_value=None)

        def select(request, target, new):
            self.engine.target = target
            return dict(target=target, state={})

        def perform(request, *, active):
            self.assertTrue(active())
            return dict(status='verified')

        self.engine._fixed_call.side_effect = select
        self.task.router.run = Mock(side_effect=perform)
        intent = dict(origin='https://example.org', action='continue', label='Continue', expect='Next')
        with unittest.mock.patch('original_engine.harness.NativeSurface') as surface:
            surface.return_value.check.return_value = None
            self.task.perform('inspect', target='child')
            self.assertTrue(self.task.popup())
            self.task.router.capabilities = Mock(return_value=dict(status='available'))
            self.assertTrue(self.task.perform('capabilities', target='child')['success'])
            for target in ('active', 'own', 'unknown'):
                with self.assertRaisesRegex(EngineError, '^target_lost$'):
                    self.task.perform('capabilities', target=target)
                with self.assertRaisesRegex(EngineError, '^target_lost$'):
                    self.task.perform('act', target=target, intent=intent)
            self.task.router.capabilities.assert_called_once_with()
            self.assertEqual(self.engine.target, 'child')
            self.assertTrue(self.task.perform('act', target='child', intent=intent)['success'])
            self.assertEqual(self.task._tabs, {'active', 'own'})
            pages.append(dict(type='page', targetId='second', openerId='active'))
            with self.assertRaisesRegex(EngineError, 'child_pending'):
                self.task.perform('act', intent=intent)
            pages.pop()
            child['browserContextId'] = 'other'
            with self.assertRaisesRegex(EngineError, 'child_pending'):
                self.task.perform('act', intent=intent)
            child['browserContextId'] = 'profile'
            child['openerId'] = 'unrelated'
            with self.assertRaisesRegex(EngineError, 'child_pending'):
                self.task.perform('act', intent=intent)
            child['openerId'] = 'active'
            self.task.perform('inspect', target='active')
            with self.assertRaisesRegex(EngineError, 'child_pending'):
                self.task.perform('act', intent=intent)
            self.task.router.run.assert_called_once()

    def check_stopped_read(self, route, field, cli):
        self.task._tabs = {'active', 'own'}

        def stop_after_read(target):
            if self.task.router.run.called:
                self.task.stop()

        self.engine.surface.check = Mock(side_effect=stop_after_read)
        self.engine.close = Mock()
        self.task.router.run = Mock(return_value={'status': 'verified', 'route': route, field: 'late result'})
        reply = self.task.perform('act', intent=dict(origin='https://example.org', action='read_page',
                                                     label='Page', effect='read', expect='ready', cli=cli))
        self.assertEqual(self.task.phase, 'stopped')
        self.assertFalse(reply['success'])
        self.assertNotIn('late result', str(reply))
        self.task.router.run.assert_called_once()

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
