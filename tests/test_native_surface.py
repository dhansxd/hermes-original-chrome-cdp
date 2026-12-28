import sys
import unittest
from operator import eq
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import native_surface as native


class Surface(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(native.sys, 'platform', 'darwin'))
        self.reader = self.enterContext(patch.object(native, '_reader'))
        self.alive = self.enterContext(patch.object(native, '_same_process', return_value=True))
        self.relay = SimpleNamespace(
            closed=False,
            disconnected=False,
            desktop=None,
            identity=dict(pid=8, started=42),
            owned_pages={'tab', 'other'},
            wire=Mock(),
        )
        self.frame = dict(windowId=2, bounds=dict(left=10, top=20, width=500, height=700))
        self.relay.wire.call.return_value = self.frame
        self.observer = native.NativeSurface(self.relay)
        self.ax = self.reader.return_value
        self.ax.trusted.return_value = True
        self.ax.control_pid.return_value = 8
        self.ax.roots.return_value = ['root', 'peer']
        self.ax.cf.CFEqual.side_effect = eq
        self.ax.geometry.side_effect = lambda node: (10 if node == 'root' else 30, 20, 500, 700)
        self.roles = {
            'root': 'AXWindow',
            'peer': 'AXWindow',
            'web': 'AXWebArea',
            'passive': 'AXStaticText',
            'group': 'AXGroup',
            'dialog': 'AXPopover',
        }
        self.tree = {'root': ['group', 'web'], 'group': ['passive']}
        self.ax.children.side_effect = self.tree.__getitem__
        self.attrs = []

        def read(node, attr):
            self.attrs.append((node, attr))
            if attr == 'AXSubrole':
                return 'AXStandardWindow' if node in ('root', 'peer') else ''
            if attr == 'AXRole':
                return self.roles[node]
            raise AssertionError('unexpected AX string access')

        self.ax.text.side_effect = read
        self.ax.attr.return_value = None

    def probe(self):
        return self.observer.check('tab')

    def test_restore_offer_requires_the_specific_chrome_alert_and_both_buttons(self):
        self.tree['group'] = ['notice']
        self.tree['notice'] = ['dismiss', 'message', 'restore']
        self.roles.update(notice='AXGroup', dismiss='AXButton', message='AXStaticText', restore='AXButton')
        labels = {'notice': 'Pulihkan halaman?', 'dismiss': 'Tutup',
                  'message': 'Chrome tidak dinonaktifkan dengan benar.', 'restore': 'Pulihkan'}
        self.ax.nodes.return_value = ['notice', *self.tree['notice']]
        self.ax.text.side_effect = lambda node, key: (
            self.roles[node] if key == 'AXRole' else
            ('AXApplicationAlertDialog' if node == 'notice' else '') if key == 'AXSubrole' else labels[node])
        self.assertEqual(native._restore_close(self.ax, 'root', 8), 'dismiss')
        for key in labels:
            with patch.dict(labels, {key: 'unrelated'}):
                self.assertIsNone(native._restore_close(self.ax, 'root', 8))
        self.tree['root'].append('dialog')
        self.assertIsNone(native._restore_close(self.ax, 'root', 8))

    def test_only_blank_replacement_can_dismiss_and_never_press_twice(self):
        self.relay.main_window = 2
        self.relay.manual_window = False
        self.relay.initial_target = 'tab'
        self.relay.context = 'ctx'
        self.relay.owned_pages = {'tab'}
        self.relay.check_device = Mock()
        self.observer.held = (8, 42, 'tab', 2)
        info = dict(url='about:blank', browserContextId='ctx')
        self.relay.wire.call.side_effect = lambda method, *args, **kw: (
            {'targetInfo': info} if method == 'Target.getTargetInfo' else self.frame)
        with patch.object(self.observer, 'check', return_value='native_dialog_pending') as check, \
             patch.object(native, '_restore_close', return_value='dismiss') as close:
            for change in (dict(url='https://example.org'), dict(browserContextId='other')):
                with patch.dict(info, change):
                    self.observer.dismiss_restore_offer('tab')
            self.relay.manual_window = True
            self.observer.dismiss_restore_offer('tab')
            self.relay.manual_window = False
            close.side_effect = ['dismiss', 'changed']
            self.observer.dismiss_restore_offer('tab')
            self.ax.press_button.assert_not_called()
            close.side_effect = None
            check.side_effect = ['native_dialog_pending', None]
            self.observer.dismiss_restore_offer('tab')
            self.ax.press_button.assert_called_once_with('dismiss', 8)

    def test_minimized_matching_window_remains_usable(self):
        self.frame['bounds']['windowState'] = 'minimized'
        self.assertIsNone(self.probe())
        self.assertTrue(all(c.args[0] == 'Browser.getWindowForTarget' for c in self.relay.wire.call.call_args_list))

    def test_only_structural_attributes_of_own_window(self):
        self.assertIsNone(self.probe())
        self.assertEqual({call.args[0] for call in self.ax.children.call_args_list}, {'root', 'group'})
        self.assertEqual({name for node, name in self.attrs if node == 'peer'}, {'AXSubrole'})
        self.assertEqual({name for node, name in self.attrs if node == 'web'}, {'AXRole'})
        self.assertEqual(
            {call.args for call in self.ax.attr.call_args_list}, {('root', 'AXFocused'), ('root', 'AXMain')}
        )
        self.assertEqual(
            {call.args[0] for call in self.relay.wire.call.call_args_list}, {'Browser.getWindowForTarget'}
        )
        self.ax.clear.assert_called_once()

    def notification(self, bounds=(12, 50, 300, 120), role='AXApplicationAlertDialog'):
        self.ax.roots.return_value.append('bubble')
        self.roles.update(bubble='AXWindow', alert='AXGroup')
        self.tree['bubble'] = ['alert']
        original = self.ax.text.side_effect

        def read(node, name):
            if name == 'AXSubrole' and node in ('bubble', 'alert'):
                return 'AXUnknown' if node == 'bubble' else role
            return original(node, name)

        geometry = self.ax.geometry.side_effect
        self.ax.text.side_effect = read
        self.ax.geometry.side_effect = lambda n: bounds if n == 'bubble' else geometry(n)

    def test_notification_is_a_separate_chrome_window(self):
        self.notification()
        self.assertEqual(self.probe(), 'native_dialog_pending')
        self.assertNotIn('alert', {call.args[0] for call in self.ax.children.call_args_list})
        self.assertEqual(self.observer.check('other'), 'native_surface_unverified')
        self.ax.roots.return_value.remove('bubble')
        self.assertIsNone(self.probe())
        self.assertIsNone(self.observer.held)

    def test_notification_is_not_inherited_from_a_peer(self):
        self.notification(bounds=(1000, 50, 300, 120))
        self.assertIsNone(self.probe())
        self.assertNotIn('bubble', {call.args[0] for call in self.ax.children.call_args_list})

    def test_alert_only_inside_peer_even_if_it_overlaps_the_task(self):
        self.notification(bounds=(200, 50, 320, 120))
        self.assertIsNone(self.probe())
        self.assertNotIn('bubble', {call.args[0] for call in self.ax.children.call_args_list})

    def test_clipped_alert_cannot_be_claimed(self):
        self.notification(bounds=(5, 50, 320, 120))
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.assertIsNone(self.observer.held)

    def test_passive_bubble_is_not_a_decision(self):
        self.notification(role='AXApplicationAlert')
        self.assertIsNone(self.probe())

    def test_alert_with_ambiguous_host_does_not_claim_a_window(self):
        self.notification(bounds=(100, 50, 300, 120))
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.assertIsNone(self.observer.held)

    def test_overlapping_windows_same_alert_in_task_toolbar_and_bubble(self):
        self.notification(bounds=(100, 50, 300, 120))
        self.roles['toolbar'] = 'AXToolbar'
        self.tree.update(root=['toolbar', 'web'], toolbar=['group'], group=['alert'])
        self.assertEqual(self.probe(), 'native_dialog_pending')
        self.assertEqual(self.observer.held, (8, 42, 'tab', 2))
        visited = {call.args[0] for call in self.ax.children.call_args_list}
        self.assertTrue(visited.isdisjoint({'peer', 'web', 'alert'}))
        self.assertEqual({name for _, name in self.attrs}, {'AXRole', 'AXSubrole'})

    def test_overlapping_windows_unrelated_alert_or_sheet_is_not_ownership(self):
        self.notification(bounds=(100, 50, 300, 120))
        self.roles['different'] = 'AXGroup'
        read = self.ax.text.side_effect
        self.ax.text.side_effect = lambda n, a: (
            'AXApplicationAlertDialog' if (n, a) == ('different', 'AXSubrole') else read(n, a)
        )
        for node in ('different', 'dialog'):
            with self.subTest(node=node):
                self.tree['group'] = [node]
                self.assertEqual(self.probe(), 'native_surface_unverified')
                self.assertIsNone(self.observer.held)
        self.ax.cf.CFEqual.assert_any_call('different', 'alert')

    def test_overlapping_windows_link_lost_during_second_check(self):
        self.notification(bounds=(100, 50, 300, 120))
        alerts = iter([['alert'], []])
        self.ax.children.side_effect = lambda node: next(alerts) if node == 'group' else self.tree[node]
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.assertIsNone(self.observer.held)
        self.assertEqual(self.ax.roots.call_count, 2)

    def test_alert_from_different_pid_cannot_be_claimed(self):
        self.notification()
        self.ax.control_pid.side_effect = lambda node: 9 if node == 'alert' else 8
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.assertIsNone(self.observer.held)

    def test_new_bubble_during_check_cannot_be_missed(self):
        self.notification()
        self.ax.roots.side_effect = [['root', 'peer'], ['bubble', 'root', 'peer']]
        self.assertEqual(self.probe(), 'native_surface_unverified')

    def toolbar(self):
        self.roles.update(bar='AXToolbar', address='AXGroup', url='AXTextField', chip='AXButton')
        self.tree.update(root=['bar', 'web'], bar=['address'], address=['url', 'chip'])
        read = self.ax.text.side_effect
        self.ax.text.side_effect = lambda n, a: (
            'AXApplicationGroup' if (n, a) == ('address', 'AXSubrole') else read(n, a)
        )

    def test_toolbar_expansion_cannot_be_mistaken_for_a_clear_window(self):
        self.toolbar()
        geometry = self.ax.geometry.side_effect
        sizes = iter([30, 65])
        self.ax.geometry.side_effect = lambda n: (5, 5, next(sizes), 24) if n == 'chip' else geometry(n)
        with patch.object(native.time, 'sleep') as sample:
            self.assertEqual(self.probe(), 'native_surface_unverified')
        sample.assert_called_once()
        self.assertIsNone(self.observer.held)
        self.assertEqual({name for node, name in self.attrs if node == 'url'}, {'AXRole'})

    def test_stable_button_is_not_proof_of_a_permission_request(self):
        self.toolbar()
        with patch.object(native.time, 'sleep') as sample:
            self.assertIsNone(self.probe())
            sample.assert_called_once()
            self.tree['address'].remove('chip')
            self.assertIsNone(self.probe())
            sample.assert_called_once()

    def test_inline_chrome_alert_does_not_require_a_sibling_window(self):
        read = self.ax.text.side_effect
        self.ax.text.side_effect = lambda n, a: (
            'AXApplicationAlertDialog' if (n, a) == ('group', 'AXSubrole') else read(n, a)
        )
        self.assertEqual(self.probe(), 'native_dialog_pending')

    def test_hold_does_not_follow_a_tab_or_process(self):
        self.tree['group'] = ['dialog']
        self.assertEqual(self.probe(), 'native_dialog_pending')
        self.tree['group'] = []
        self.assertEqual(self.observer.check('other'), 'native_surface_unverified')
        self.relay.identity['started'] = 22
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.relay.identity['started'] = 42
        self.frame['windowId'] = 6
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.frame['windowId'] = 2
        self.assertIsNone(self.probe())
        self.assertIsNone(self.observer.held)

    def test_changed_focus_geometry_and_pid_are_not_clean(self):
        self.ax.attr.side_effect = [True, True, True, False]
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.ax.attr.side_effect = None
        self.relay.wire.call.side_effect = [self.frame, dict(self.frame, windowId=4)]
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.relay.wire.call.side_effect = None
        self.ax.control_pid.return_value = 9
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.assertEqual(self.ax.clear.call_count, 3)

    def test_malformed_and_unavailable_tree_never_clears_a_hold(self):
        self.tree['group'] = ['dialog']
        self.assertEqual(self.probe(), 'native_dialog_pending')
        self.ax.trusted.return_value = False
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.ax.trusted.return_value = True
        self.tree['group'] = ['group']
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.tree['group'] = ['passive'] * 200
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.ax.children.side_effect = RuntimeError('private diagnostics')
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.assertIsNotNone(self.observer.held)
        self.assertEqual(self.ax.clear.call_count, 5)

    def test_out_of_scope_and_stale_process_never_read_accessibility(self):
        self.relay.desktop = object()
        self.assertIsNone(self.probe())
        self.relay.desktop = None
        self.assertEqual(self.observer.check('unowned'), 'native_surface_unverified')
        self.alive.return_value = False
        self.assertEqual(self.probe(), 'native_surface_unverified')
        self.reader.assert_not_called()
        self.relay.wire.call.assert_not_called()

    def test_in_flight_result_cannot_be_borrowed(self):
        with self.observer.lock:
            self.assertEqual(self.probe(), 'native_surface_unverified')
            self.reader.assert_not_called()
        self.assertIsNone(self.probe())
