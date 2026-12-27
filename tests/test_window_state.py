import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.windows import Windows, visibility, close_physical


class WindowState(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.book = Windows(Path(root))
        self.wire = Mock()
        self.wire.call.return_value = dict(windowId=7)
        self.relay = SimpleNamespace(
            identity={'pid': 22, 'started': 10}, profile='Default', profile_identity=(1, 2, 3),
            initial_target='agent', kept_target=None, context='ctx', wire=self.wire, owned_pages={'agent'},
            lock=threading.Lock(), check_device=Mock(), closed=False, disconnected=False)
        self.owner = ('owner', 'session', 'chat')
        self.book.claim(self.relay, 'first', self.owner, 'reading')

    def test_one_writer_per_physical_window_even_with_a_different_tab(self):
        self.relay.initial_target = 'different'
        with self.assertRaises(RuntimeError):
            self.book.claim(self.relay, 'second', ('task', 'other', 'chat'), 'own')
        self.wire.call.return_value = dict(windowId=8)
        self.book.claim(self.relay, 'second', ('task', 'other', 'chat'), 'own')

    def test_durable_idle_cross_chat_and_stale_owner(self):
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        previous = self.relay.window_key
        other = Windows(self.book.root)
        _, saved = other.lookup('first')
        self.assertEqual(saved['progress'], 'inspect')
        self.assertIsNone(saved['deadline'])
        self.assertEqual(other.lookup(owner=self.owner, alias='reading')[0], 'first')
        self.assertNotIn('reading', str(saved))
        self.assertIsNone(other.lookup(owner=('task', 'other', 'chat'), alias='reading')[0])
        other.claim(self.relay, 'first', ('task', 'other', 'chat'), 'continue', expected=saved)
        self.assertIsNone(self.book.lookup('first')[0])
        self.relay.window_key = previous
        self.book.discard(self.relay)
        with self.assertRaises(RuntimeError):
            self.book.claim(self.relay, 'first', self.owner, 'reading', expected=saved)

    def test_changed_window_never_receives_lease(self):
        self.book.checkpoint(self.relay, keep=True, release=True)
        _, saved = self.book.lookup('first')
        self.wire.call.return_value = dict(windowId=9)
        with self.assertRaises(RuntimeError):
            self.book.claim(self.relay, 'first', self.owner, 'reading', expected=saved)
        self.assertEqual(self.book.lookup('first')[1], saved)

    def test_inventory_uses_live_wire_without_second_handshake(self):
        self.relay.closed = self.relay.disconnected = False
        self.wire.call.return_value = dict(targetInfos=[dict(type='page', targetId='agent', browserContextId='ctx')])
        with patch('relay.startup.endpoint_identity', return_value=self.relay.identity), \
             patch('relay.consent_guard'), patch('relay.connect_with_consent') as connect:
            result = self.book.inventory(self.book.root, current=self.relay)
            connect.assert_not_called()
        self.assertEqual([row['state'] for row in result], ['active'])

    def test_detached_window_uses_the_original_consent_path(self):
        self.book.checkpoint(self.relay, keep=True, release=True)
        with patch('relay.startup.endpoint_identity', return_value=dict(self.relay.identity, endpoint='ws://unit')), \
             patch('relay.consent_guard'), patch('relay.connect_with_consent') as connect, \
             patch('relay.Connection', return_value=self.wire):
            self.wire.call.return_value = dict(targetInfos=[dict(type='page', targetId='agent', browserContextId='ctx')])
            result = self.book.inventory(self.book.root)
            connect.assert_called_once()
        self.assertEqual([row['state'] for row in result], ['parked'])
        self.wire.close.assert_called_once()

    @patch('original_engine.windows.subprocess.Popen')
    @patch('original_engine.windows.time.time', return_value=50)
    def test_optional_deadlines_are_per_window_and_rechecked(self, now, spawn):
        self.book.checkpoint(self.relay, keep=True)
        def timer(op, seconds=None):
            return self.book.change_deadline(*self.relay.window_key, op, seconds, '/unused')
        close = Mock()
        key = ('first', 7, [22, 10], close)
        self.assertIsNone(self.book.remaining(*key))
        self.assertEqual(timer('set', 10), 60)
        self.assertEqual(timer('extend', 20), 80)
        now.return_value = 62
        self.assertEqual(self.book.remaining(*key), 18)
        self.assertEqual(timer('set', 5), 67)
        self.assertIsNone(timer('cancel'))
        now.return_value = 70
        self.assertIsNone(self.book.remaining(*key))
        close.assert_not_called()
        timer('set', 1)
        self.assertEqual(spawn.call_count, 2)
        now.return_value = 71
        self.assertIsNone(self.book.remaining('first', 8, [22, 10], close))
        self.assertIsNone(self.book.remaining('first', 7, [22, 11], close))
        close.assert_not_called()
        self.assertIsNone(self.book.remaining(*key))
        self.assertIsNone(self.book.remaining(*key))
        close.assert_called_once()
        self.assertEqual(close.call_args.args[0]['window'], 7)

    def test_timer_closes_only_current_tabs_in_that_window(self):
        tabs = {'agent': 7, 'human': 7, 'other': 8, 'moved': 9}
        def command(method, args=None):
            if method == 'Target.getTargets':
                return {'targetInfos': [dict(type='page', targetId=t) for t in tabs]}
            if method == 'Browser.getWindowForTarget':
                return dict(windowId=tabs[args['targetId']])
            self.assertEqual(method, 'Target.closeTarget')
            tabs.pop(args['targetId'])
        self.wire.call.side_effect = command
        close_physical(self.wire, 7)
        self.assertEqual(tabs, {'other': 8, 'moved': 9})

    def test_visibility_requires_original_window_and_observed_result(self):
        self.wire.reset_mock()
        first = dict(windowId=7, bounds={'windowState': 'normal'})
        second = dict(windowId=7, bounds={'windowState': 'minimized'})
        self.wire.call.side_effect = [first, {}, second, second, {}, first, dict(first, windowId=8)]
        self.assertEqual(visibility(self.relay, 'agent', 'minimized'), 'minimized')
        self.assertEqual(visibility(self.relay, 'agent', 'normal'), 'normal')
        with self.assertRaises(RuntimeError):
            visibility(self.relay, 'agent', 'minimized')
        self.assertEqual(self.wire.call.call_count, 7)
