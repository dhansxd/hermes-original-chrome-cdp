"""G2: window identity, current toolbar controls, and one delivery per request."""

import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import chrome_ui as ui
from original_engine.harness import EngineError
from original_engine.router import Intent, Router
from original_engine.task import Identity


class NativeControls(unittest.TestCase):
    def test_panel_outside_toolbar_excludes_web_tabs_and_secure_fields(self):
        ax = Mock()
        tree = {'win': ['tabs', 'page', 'panel'], 'page': ['web'], 'panel': ['button', 'field', 'secure']}
        roles = dict(win='AXWindow', tabs='AXTabGroup', page='AXScrollArea', web='AXWebArea',
                     panel='AXScrollArea', button='AXButton', field='AXTextField', secure='AXTextField')
        ax.children.side_effect = tree.__getitem__
        ax.geometry.side_effect = lambda node: node
        ax.text.side_effect = lambda node, key: {
            'AXRole': roles[node], 'AXTitle': node, 'AXSubrole': 'AXSecureTextField' if node == 'secure' else '',
        }[key]
        ax.attr.return_value = None
        self.assertEqual(ui._app_controls(ax, 'win'), {
            'scroll': [('panel', 'panel')], 'press': [('button', 'button')], 'fill': [('field', 'field')]})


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
        self.windows = ['task']
        self.focus = 'task'
        self.frames = {'task': self.frame}
        self.owner = 89
        self.nodes = {
            'task': dict(AXRole='AXWindow', children=['page']),
            'page': dict(AXRole='AXWebArea', AXTitle='PRIVATE'),
            'app': dict(AXMenuBar='bar', AXFrontmost=True),
            'bar': dict(children=['view', 'window']),
            'view': dict(AXRole='AXMenuBarItem', AXTitle='View', children=['menu']),
            'window': dict(AXRole='AXMenuBarItem', AXTitle='Window', children=['private']),
            'menu': dict(AXRole='AXMenu', children=['reload', 'separator']),
            'reload': dict(AXRole='AXMenuItem', AXTitle='Reload'),
            'separator': dict(AXRole='AXMenuItem'),
            'private': dict(AXRole='AXMenuItem', AXTitle='PRIVATE'),
        }
        self.add_control('AXButton', 'Reload', 'toolbar')
        ax = self.ax = Mock()
        ax.refs = []
        ax.c.c_void_p.in_dll.side_effect = lambda _, key: key == 'kCFBooleanTrue'
        ax.c.c_int.return_value = SimpleNamespace(value=0)
        ax.c.byref.side_effect = lambda obj: obj
        ax.cf.CFEqual.side_effect = lambda a, b: a == b
        ax.ax.AXUIElementCreateApplication.return_value = 'app'
        ax.ax.AXUIElementGetPid.side_effect = self.pid
        ax.string.side_effect = str
        ax.text.side_effect = lambda node, key: self.nodes[node].get(key, '')
        ax.children.side_effect = lambda node: self.nodes[node].get('children', [])
        ax.attr.side_effect = lambda node, key: (self.focus if key == 'AXFocusedWindow'
                                                 else self.nodes[node].get(key))
        ax.geometry.side_effect = lambda node: self.frames.get(node, (10, 10, 30, 30))
        self.navigate = False
        self.perform = ax.ax.AXUIElementPerformAction
        self.perform.side_effect = self.action
        ax.ax.AXUIElementSetAttributeValue.side_effect = self.write
        self.enterContext(patch.object(ui, '_chrome_ax', return_value=nullcontext((ax, self.windows))))
        self.enterContext(patch.object(ui, '_same_process', return_value=True))
        self.enterContext(patch.object(ui.sys, 'platform', 'darwin'))
        self.frame_read = self.enterContext(patch.object(ui, '_frame', return_value=(144, self.frame)))

    def pid(self, node, dest):
        dest.value = self.owner
        return 0

    def action(self, node, action):
        if action == 'AXRaise':
            self.focus = node
        elif self.navigate and action == 'AXPress':
            self.engine.upstream.return_value['output'] += 1
        return 0

    def write(self, node, key, value):
        self.nodes[node][key] = value
        return 0

    def invoke(self, action='press', label='Reload'):
        return self.router.run(Intent.parse({'surface': 'chrome', 'action': action, 'label': label}))

    def test_read_does_not_return_page_values_or_ids(self):
        result = self.invoke('read_controls', '')
        self.assertEqual(result['buttons'], ['Reload'])
        self.assertEqual(result['menus'], ['View', 'Window'])
        self.assertEqual(result['items'], [])
        self.assertNotIn('PRIVATE', repr(result))
        self.assertNotIn('toolbar', repr(result))
        self.engine.relay.wire.call.assert_not_called()
        self.ax.ax.AXUIElementCreateApplication.assert_called_once_with(89)
        self.perform.assert_not_called()

    def test_only_requested_menu_items_are_returned(self):
        self.assertEqual(self.invoke('read_controls', 'View')['items'], ['Reload'])

    def add_control(self, role, label, identifier):
        self.nodes['task']['children'].append(identifier)
        self.nodes[identifier] = dict(AXRole=role, AXTitle=label, AXValue='PRIVATE')
        return self.nodes[identifier]

    def move(self, old, new):
        self.nodes[new] = self.nodes.pop(old)
        children = self.nodes['task']['children']
        children[children.index(old)] = new

    def test_field_shortcut_uses_fresh_value_and_element_without_storing_input(self):
        self.add_control('AXTextField', 'Search', 'field')
        self.add_control('AXButton', 'Search', 'other')
        result = self.invoke('read_controls', '')
        self.assertEqual(result['fields'], ['Search'])
        self.assertNotIn('PRIVATE', repr(result))
        for doc, label, value in [(1, 'Search', 'first text'), (2, '', 'next text')]:
            self.engine.upstream.return_value['output'] = doc
            self.move('field' if doc == 1 else 'field-1', f'field-{doc}')
            request = Intent.parse(dict(surface='chrome', action='fill', label=label, name='search',
                                        parameters={'value': value}))
            reply = self.router.run(request)
            self.ax.ax.AXUIElementSetAttributeValue.assert_called_with(f'field-{doc}', 'AXValue', value)
            self.assertNotIn(value, repr(reply))
        exported = self.router.manage('export', 'application:chrome')['controls']
        self.assertEqual([row['action'] for row in exported], ['fill.search'])
        self.assertNotIn('text', repr(exported))

    def test_scroll_uses_one_current_area_and_no_global_pointer(self):
        area = self.add_control('AXScrollArea', 'Panel', 'scroller')
        area['AXHorizontalScrollBar'] = 'bar-x'
        self.nodes['bar-x'] = dict(AXValue=0)
        self.assertEqual(self.invoke('read_controls', '')['scroll_areas'], ['Panel'])
        request = Intent.parse(dict(surface='chrome', action='scroll', label='Panel',
                                    parameters={'direction': 'left', 'amount': 3}))
        self.assertFalse(self.router.run(request)['verified'])
        self.assertEqual(self.perform.call_args_list, [call('bar-x', 'AXDecrement')] * 3)
        self.add_control('AXScrollArea', 'Panel', 'another')
        with self.assertRaisesRegex(EngineError, 'chrome_control_ambiguous'):
            self.router.run(request)

    def test_unnamed_area_and_disabled_field_do_not_expose_snapshot_values(self):
        self.add_control('AXScrollArea', '', 'area')
        self.add_control('AXTextField', 'Search', 'locked')['AXEnabled'] = False
        result = self.invoke('read_controls', '')
        self.assertEqual(result['scroll_areas'], ['AXScrollArea'])
        self.assertEqual(result['fields'], [])
        self.assertNotIn('PRIVATE', repr(result))

    def test_app_arguments_belong_only_to_the_matching_operation(self):
        for action, params in [('press', {'value': 'x'}), ('fill', {}), ('fill', {'value': None}),
                               ('scroll', {'direction': 'down', 'amount': False}),
                               ('scroll', {'direction': 'left', 'window_id': 6})]:
            with self.assertRaisesRegex(EngineError, 'invalid_intent'):
                Intent.parse(dict(surface='chrome', action=action, label='Panel', parameters=params))

    def test_confirmed_shortcut_resolves_fresh_toolbar_ids_and_stays_separate_from_menu(self):
        args = dict(surface='chrome', action='press', name='reload')
        self.navigate = True
        first = self.router.run(Intent.parse(dict(args, label='Reload')))
        self.assertEqual(first['learning'], 'candidate')
        self.engine.upstream.return_value['output'] = 2
        self.move('toolbar', 'new-node')
        again = self.router.run(Intent.parse(args))
        self.assertEqual((again['control'], again['learning']), ('press.reload', 'active'))
        self.perform.assert_called_with('new-node', 'AXPress')
        data = self.router.manage('export', 'application:chrome')['controls']
        self.assertEqual(len(data), 1)
        self.assertNotIn('new-node', repr(data))
        self.assertNotIn('Reload', repr(data))
        with self.assertRaisesRegex(EngineError, 'chrome_control_missing'):
            self.router.run(Intent.parse(dict(args, action='menu')))

    def test_confirmed_menu_shortcut_uses_current_menu_path_only(self):
        args = dict(surface='chrome', action='menu', name='reload')
        self.navigate = True
        self.router.run(Intent.parse(dict(args, label='View>Reload')))
        self.navigate = False
        reply = self.router.run(Intent.parse(args))
        self.assertEqual(reply['control'], 'menu.reload')
        self.assertNotIn('learning', reply)
        self.perform.assert_called_with('reload', 'AXPress')

    def learn_reload(self):
        steps = [dict(surface='chrome', action=a, name='reload') for a in ('press', 'menu')]
        for task, doc in [('one', 1), ('two', 2)]:
            identity = Identity(self.router.identity.workspace, 'chat', task, 'local', 'Default')
            router = Router(identity, self.engine)
            self.engine.upstream.return_value['output'] = doc
            self.navigate = True
            for step, label in zip(steps, ('Reload', 'View > Reload')):
                router.run(Intent.parse(dict(step, label=label)))
        return steps

    def test_repeated_chrome_steps_become_a_recipe_and_stop_at_an_uncertain_result(self):
        steps = self.learn_reload()
        self.engine.ui.return_value = dict(status='page', page=dict(origin='https://example.org', path='/', frame='main'))
        recipe, = self.router.capabilities()['chrome_recipes']
        self.assertEqual(recipe['steps'], ['press.reload', 'menu.reload'])
        self.navigate = False
        request = Intent.parse(dict(surface='chrome', recipe=recipe['id'], steps=steps))
        result = self.router.run(request)
        self.assertEqual((result['status'], result['completed']), ('unconfirmed', 0))

    def test_chrome_steps_can_select_the_matching_recipe_without_an_id(self):
        steps = self.learn_reload()
        result = self.router.run(Intent.parse(dict(surface='chrome', steps=steps)))
        self.assertEqual(result, dict(status='verified', completed=2, route='recipe'))

    def test_menu_navigation_requires_a_fresh_document_receipt(self):
        page = dict(origin='https://example.org', path='/', frame='main', document='1')
        request = Intent.parse(dict(surface='chrome', action='menu', label='View > Reload',
                                    name='refresh', expect='Example Domain'))
        for status in ('ready', 'verified'):
            self.engine.ui.side_effect = [dict(status='page', page=page), dict(status=status)]
            reply = self.router.run(request)
            self.engine.ui.assert_called_with(dict(mode='proof', page=page, destination='https://example.org/',
                                                   expect='Example Domain'))
            self.assertEqual('learning' in reply, status == 'verified')

    def test_menu_must_belong_to_chrome(self):
        self.owner = 90
        with self.assertRaisesRegex(EngineError, 'chrome_snapshot_changed'):
            self.invoke('read_controls', 'View')

    def test_uses_window_ax_button_not_cdp_and_never_claims_success_from_press(self):
        result = self.invoke()
        self.assertEqual(result['status'], 'executed')
        self.assertFalse(result['verified'])
        self.perform.assert_called_once_with('toolbar', 'AXPress')

    def test_same_geometry_in_two_windows_is_not_ownership(self):
        self.windows.append('other')
        self.frames['other'] = self.frame
        with self.assertRaisesRegex(EngineError, 'chrome_window_unconfirmed'):
            self.invoke()
        self.perform.assert_not_called()

    def test_resize_before_press_needs_fresh_view(self):
        self.frame_read.side_effect = [
            (144, self.frame),
            (144, self.frame),
            (144, (0, 0, 1000, 900)),
        ]
        with self.assertRaisesRegex(EngineError, 'chrome_snapshot_changed'):
            self.invoke()
        self.perform.assert_not_called()

    def test_minimized_window_restores_before_a_single_toolbar_press(self):
        wire = self.engine.relay.wire
        minimized = {'windowId': 144, 'bounds': {'windowState': 'minimized'}}
        wire.call.side_effect = [minimized, {}, self.normal]
        self.assertEqual(self.invoke()['status'], 'executed')
        wire.call.assert_any_call('Browser.setWindowBounds', {'windowId': 144, 'bounds': {'windowState': 'normal'}})
        self.perform.assert_called_once_with('toolbar', 'AXPress')

    def test_background_tab_cannot_press_another_tabs_toolbar(self):
        self.engine.upstream.return_value['output'] = None
        with self.assertRaisesRegex(EngineError, 'chrome_tab_not_visible'):
            self.invoke()
        self.engine.relay.wire.call.assert_called_once_with('Browser.getWindowForTarget', {'targetId': 'tab'})
        self.perform.assert_not_called()

    def test_unsupported_action_is_not_a_lost_reply(self):
        self.perform.side_effect = [-25206, 0]
        with self.assertRaisesRegex(EngineError, 'chrome_control_unsupported'):
            self.invoke()
        self.assertTrue(self.invoke()['dispatched'])
        self.assertEqual(self.perform.call_count, 2)

    def test_unknown_effect_never_retries(self):
        self.perform.side_effect = None
        self.perform.return_value = -25204
        with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
            self.invoke('menu', 'View > Reload')
        self.perform.assert_called_once_with('reload', 'AXPress')

    def test_lost_menu_reply_can_only_be_reconciled_by_fresh_evidence(self):
        page = dict(origin='https://example.org', path='/', frame='main', document='1')
        request = Intent.parse(dict(surface='chrome', action='menu', label='View > Reload',
                                    name='refresh', expect='Example Domain'))
        for status in ('ready', 'verified'):
            self.perform.reset_mock()
            self.perform.side_effect = None
            self.perform.return_value = -25204
            self.engine.ui.side_effect = [dict(status='page', page=page), dict(status=status)]
            if status == 'ready':
                with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
                    self.router.run(request)
            else:
                self.assertTrue(self.router.run(request)['verified'])
            self.perform.assert_called_once_with('reload', 'AXPress')

    def test_menu_rechecks_window_without_scanning_toolbar(self):
        self.frame_read.side_effect = [(144, self.frame), (144, (0, 0, 1000, 900))]
        with self.assertRaisesRegex(EngineError, 'chrome_snapshot_changed'):
            self.invoke('menu', 'View > Reload')
        self.perform.assert_not_called()

    def test_menu_returns_temporary_focus_only_if_still_on_task(self):
        self.windows.append('previous')
        self.frames['previous'] = (125, 90, 850, 700)
        for after, minimized, document, restore in [
            ('task', False, 2, True), ('other', False, 2, False),
            ('task', True, 2, False), ('task', False, 1, False),
        ]:
            with self.subTest(after=after, minimized=minimized, document=document):
                self.nodes['previous'] = dict(AXMinimized=minimized)
                self.focus = 'previous'
                self.perform.reset_mock()
                def perform(node, action):
                    self.focus = node if action == 'AXRaise' else after
                    return 0
                self.perform.side_effect = perform
                self.engine.upstream.side_effect = [{'output': 1}, {'output': 1}, {'output': document}]
                self.assertTrue(self.invoke('menu', 'View > Reload')['dispatched'])
                calls = [call('task', 'AXRaise'), call('reload', 'AXPress')]
                if restore:
                    calls.append(call('previous', 'AXRaise'))
                self.assertEqual(self.perform.call_args_list, calls)

    def test_no_mixed_page_command_or_external_window_selector(self):
        for other in (
            {'cli': {'code': 'print(1)'}},
            {'target': 'other'},
            {'window_id': 700},
        ):
            with self.assertRaisesRegex(EngineError, 'invalid_intent'):
                Intent.parse(dict(surface='chrome', action='press', label='Reload', **other))
