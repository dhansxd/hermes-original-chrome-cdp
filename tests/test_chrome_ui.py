"""G2: window identity, current toolbar controls, and one delivery per request."""

import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import chrome_ui as ui
from original_engine.harness import EngineError
from original_engine.router import Intent, Router
from original_engine.task import Identity


class AppControls(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        identity = Identity(root, 'session', 'task', 'local', 'Default')
        relay = SimpleNamespace(
            identity={'pid': 89},
            main_window=144,
            owned_pages={'tab'},
            closed=False,
            disconnected=False,
            check_device=Mock(),
            wire=Mock(),
            desktop=None,
            private_phase=False,
            private_residue=False,
        )
        self.normal = {'windowId': 144, 'bounds': {'windowState': 'normal'}}
        relay.wire.call.return_value = self.normal
        self.engine = Mock(target='tab', root=root, relay=relay, dispatch=nullcontext)
        self.engine.surface.check.return_value = None
        self.engine.upstream.return_value = {
            'status': 'dispatched',
            'output': 1,
        }
        self.router = Router(identity, self.engine)
        self.frame = (100, 90, 850, 700)
        self.win = {
            'window_id': 700,
            'bounds': {'x': 100, 'y': 90, 'width': 850, 'height': 700},
        }
        self.inventory = {
            'target_application_info': {'pid': 89, 'bundle_id': 'com.google.Chrome'},
            'windows': [self.win],
        }
        self.button = {
            'id': 'toolbar',
            'ax_role': 'AXButton',
            'title': 'Reload',
            'is_actionable': True,
            'bounds': {'x': 200, 'y': 140, 'width': 30, 'height': 30},
        }
        self.snapshot = {
            'snapshot_id': 'fresh-id',
            'snapshot_reusable': True,
            'ui_elements': [
                self.button,
                dict(
                    self.button,
                    id='site',
                    value='PRIVATE',
                    bounds=dict(self.button['bounds'], y=400),
                ),
            ],
        }
        self.enterContext(patch.object(ui.PeekabooRuntime, 'executable', return_value=root / 'peekaboo'))
        self.enterContext(patch.object(ui, '_same_process', return_value=True))
        self.enterContext(patch.object(ui.sys, 'platform', 'darwin'))
        self.frame_read = self.enterContext(patch.object(ui, '_frame', return_value=(144, self.frame)))
        self.enterContext(
            patch.object(
                ui,
                '_toolbar',
                return_value={('AXButton', (200, 140, 30, 30)): 'Reload'},
            )
        )
        self.menu = {
            'bundle_id': 'com.google.Chrome',
            'menu_structure': [
                {'title': 'View', 'items': [{'title': 'Reload'}, {'separator': True}]},
                {'title': 'Window', 'items': [{'title': 'PRIVATE'}]},
            ],
        }
        self.run_cli = self.enterContext(patch.object(ui, '_run', side_effect=[self.inventory, self.snapshot, {}]))

    def invoke(self, action='press', label='Reload'):
        if action == 'read_controls':
            self.run_cli.side_effect = [self.inventory, self.snapshot, self.menu]
        return self.router.run(Intent.parse({'surface': 'chrome', 'action': action, 'label': label}))

    def test_read_does_not_return_page_values_or_ids(self):
        result = self.invoke('read_controls', '')
        self.assertEqual(result['buttons'], ['Reload'])
        self.assertEqual(result['menus'], ['View', 'Window'])
        self.assertEqual(result['items'], [])
        self.assertNotIn('PRIVATE', repr(result))
        self.assertNotIn('fresh-id', repr(result))
        self.engine.relay.wire.call.assert_not_called()
        self.assertEqual(self.run_cli.call_args.args[2:], ('menu', 'list', '--pid', '89', '--window-id', '700'))

    def test_only_requested_menu_items_are_returned(self):
        self.assertEqual(self.invoke('read_controls', 'View')['items'], ['Reload'])

    def test_confirmed_shortcut_resolves_fresh_toolbar_ids_and_stays_separate_from_menu(self):
        args = dict(surface='chrome', action='press', name='reload')
        self.run_cli.side_effect = [self.inventory, self.snapshot, dict(effect='confirmed')]
        first = self.router.run(Intent.parse(dict(args, label='Reload')))
        self.assertEqual(first['learning'], 'candidate')
        self.engine.upstream.return_value['output'] = 2
        self.button['id'] = 'new-node'
        self.run_cli.side_effect = [self.inventory, self.snapshot, dict(effect='confirmed')]
        again = self.router.run(Intent.parse(args))
        self.assertEqual((again['control'], again['learning']), ('press.reload', 'active'))
        self.assertEqual(self.run_cli.call_args.args[-1], 'new-node')
        data = self.router.manage('export', 'application:chrome')['controls']
        self.assertEqual(len(data), 1)
        self.assertNotIn('new-node', repr(data))
        self.assertNotIn('Reload', repr(data))
        self.run_cli.side_effect = [self.inventory, self.menu]
        with self.assertRaisesRegex(EngineError, 'chrome_control_missing'):
            self.router.run(Intent.parse(dict(args, action='menu')))

    def test_confirmed_menu_shortcut_uses_current_menu_path_only(self):
        args = dict(surface='chrome', action='menu', name='reload')
        self.run_cli.side_effect = [self.inventory, dict(effect='confirmed')]
        self.router.run(Intent.parse(dict(args, label='View>Reload')))
        self.run_cli.side_effect = [self.inventory, self.menu, {}]
        reply = self.router.run(Intent.parse(args))
        self.assertEqual(reply['control'], 'menu.reload')
        self.assertNotIn('learning', reply)
        self.assertEqual(self.run_cli.call_args.args[-1], 'View > Reload')

    def test_repeated_chrome_steps_become_a_recipe_and_stop_at_an_uncertain_result(self):
        steps = [dict(surface='chrome', action=a, name='reload') for a in ('press', 'menu')]
        for task, doc in [('one', 1), ('two', 2)]:
            identity = Identity(self.router.identity.workspace, 'chat', task, 'local', 'Default')
            router = Router(identity, self.engine)
            self.engine.upstream.return_value['output'] = doc
            self.run_cli.side_effect = [self.inventory, self.snapshot, dict(effect='confirmed'),
                                        self.inventory, dict(effect='confirmed')]
            for step, label in zip(steps, ('Reload', 'View > Reload')):
                router.run(Intent.parse(dict(step, label=label)))
        self.engine.ui.return_value = dict(status='page', page=dict(origin='https://example.org', path='/', frame='main'))
        recipe, = self.router.capabilities()['chrome_recipes']
        self.assertEqual(recipe['steps'], ['press.reload', 'menu.reload'])
        self.run_cli.side_effect = [self.inventory, self.snapshot, {}]
        request = Intent.parse(dict(surface='chrome', recipe=recipe['id'], steps=steps))
        result = self.router.run(request)
        self.assertEqual((result['status'], result['completed']), ('unconfirmed', 0))

    def test_menu_navigation_requires_a_fresh_document_receipt(self):
        page = dict(origin='https://example.org', path='/', frame='main', document='1')
        request = Intent.parse(dict(surface='chrome', action='menu', label='View > Reload',
                                    name='refresh', expect='Example Domain'))
        for status in ('ready', 'verified'):
            self.run_cli.side_effect = [self.inventory, dict(effect='confirmed')]
            self.engine.ui.side_effect = [dict(status='page', page=page), dict(status=status)]
            reply = self.router.run(request)
            self.engine.ui.assert_called_with(dict(mode='proof', page=page, destination='https://example.org/',
                                                   expect='Example Domain'))
            self.assertEqual('learning' in reply, status == 'verified')

    def test_menu_must_belong_to_chrome(self):
        self.menu['bundle_id'] = 'other.app'
        with self.assertRaisesRegex(EngineError, 'chrome_snapshot_changed'):
            self.invoke('read_controls', 'View')

    def test_uses_window_server_id_not_cdp_and_never_claims_success_from_press(self):
        result = self.invoke()
        self.assertEqual(result['status'], 'executed')
        self.assertFalse(result['verified'])
        self.assertEqual(
            self.run_cli.call_args.args[2:],
            (
                'click',
                '--pid',
                '89',
                '--window-id',
                '700',
                '--snapshot',
                'fresh-id',
                '--on',
                'toolbar',
            ),
        )
        self.assertEqual(self.run_cli.call_count, 3)

    def test_same_geometry_in_two_windows_is_not_ownership(self):
        self.inventory['windows'].append(dict(self.win, window_id=701))
        with self.assertRaisesRegex(EngineError, 'chrome_window_unconfirmed'):
            self.invoke()
        self.assertEqual(self.run_cli.call_count, 1)

    def test_resize_before_press_needs_fresh_view(self):
        self.frame_read.side_effect = [
            (144, self.frame),
            (144, self.frame),
            (144, (0, 0, 1000, 900)),
        ]
        with self.assertRaisesRegex(EngineError, 'chrome_snapshot_changed'):
            self.invoke()
        self.assertEqual(self.run_cli.call_count, 2)

    def test_minimized_window_restores_before_a_single_toolbar_press(self):
        wire = self.engine.relay.wire
        minimized = {'windowId': 144, 'bounds': {'windowState': 'minimized'}}
        wire.call.side_effect = [minimized, {}, self.normal]
        self.assertEqual(self.invoke()['status'], 'executed')
        wire.call.assert_any_call('Browser.setWindowBounds', {'windowId': 144, 'bounds': {'windowState': 'normal'}})
        self.assertEqual(self.run_cli.call_count, 3)

    def test_background_tab_cannot_press_another_tabs_toolbar(self):
        self.engine.upstream.return_value['output'] = None
        with self.assertRaisesRegex(EngineError, 'chrome_tab_not_visible'):
            self.invoke()
        self.engine.relay.wire.call.assert_called_once_with('Browser.getWindowForTarget', {'targetId': 'tab'})
        self.assertEqual(self.run_cli.call_count, 2)

    def test_unknown_effect_never_retries(self):
        self.run_cli.side_effect = [
            self.inventory,
            EngineError('outcome_unknown'),
        ]
        with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
            self.invoke('menu', 'View > Reload')
        self.assertEqual(self.run_cli.call_count, 2)
        self.assertEqual(
            self.run_cli.call_args.args[2:],
            ('menu', 'click', '--pid', '89', '--window-id', '700', '--foreground', '--path', 'View > Reload'),
        )

    def test_lost_menu_reply_can_only_be_reconciled_by_fresh_evidence(self):
        page = dict(origin='https://example.org', path='/', frame='main', document='1')
        request = Intent.parse(dict(surface='chrome', action='menu', label='View > Reload',
                                    name='refresh', expect='Example Domain'))
        for status in ('ready', 'verified'):
            self.run_cli.reset_mock()
            self.run_cli.side_effect = [self.inventory, EngineError('outcome_unknown')]
            self.engine.ui.side_effect = [dict(status='page', page=page), dict(status=status)]
            if status == 'ready':
                with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
                    self.router.run(request)
            else:
                self.assertTrue(self.router.run(request)['verified'])
            self.assertEqual(self.run_cli.call_count, 2)

    def test_menu_rechecks_window_without_scanning_toolbar(self):
        self.frame_read.side_effect = [(144, self.frame), (144, (0, 0, 1000, 900))]
        with self.assertRaisesRegex(EngineError, 'chrome_snapshot_changed'):
            self.invoke('menu', 'View > Reload')
        self.assertEqual(self.run_cli.call_count, 1)

    def test_menu_returns_temporary_focus_only_if_still_on_task(self):
        self.inventory['windows'].append(dict(self.win, window_id=701, bounds=dict(self.win['bounds'], x=125)))
        for after, minimized, document, restore in [
            ('task', False, 2, True), ('other', False, 2, False),
            ('task', True, 2, False), ('task', False, 1, False),
        ]:
            with self.subTest(after=after, minimized=minimized, document=document):
                ax = Mock()
                ax.c.c_void_p.in_dll.side_effect = lambda _, key: key == 'kCFBooleanTrue'
                ax.cf.CFEqual.side_effect = lambda a, b: a == b
                ax.geometry.side_effect = lambda w: self.frame if w == 'task' else (125, 90, 850, 700)
                focus = iter(['previous', after])
                ax.attr.side_effect = lambda w, k: next(focus) if k == 'AXFocusedWindow' else {
                    'AXFrontmost': True, 'AXMinimized': minimized,
                }[k]
                ax.string.side_effect = str
                self.run_cli.side_effect = [self.inventory, {}]
                self.engine.upstream.side_effect = [{'output': 1}, {'output': document}]
                with patch.object(ui, '_chrome_ax', return_value=nullcontext((ax, ['task', 'previous']))):
                    self.assertTrue(self.invoke('menu', 'View > Reload')['dispatched'])
                if restore:
                    ax.ax.AXUIElementPerformAction.assert_called_once_with('previous', 'AXRaise')
                else:
                    ax.ax.AXUIElementPerformAction.assert_not_called()

    def test_no_mixed_page_command_or_external_window_selector(self):
        for other in (
            {'cli': {'code': 'print(1)'}},
            {'target': 'other'},
            {'window_id': 700},
        ):
            with self.assertRaisesRegex(EngineError, 'invalid_intent'):
                Intent.parse(dict(surface='chrome', action='press', label='Reload', **other))
