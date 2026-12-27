"""Only the live, signed panel may read a fresh protected layout."""

import json
import sys
import unittest
from pathlib import Path
from threading import Event, RLock
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.harness import EngineError
from original_engine.preview import LABELS, display_origin, validated
from original_engine.task import Identity, Task
from original_engine.panel import Panel
from original_engine.channels import Channels

ORIGIN = 'https://reports.example.org'
LAYOUT = dict(aspect=125, boxes=[[3, 1, 1, 128, 28, 0, 0]])


class ViewTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.relay = Mock(
            lock=RLock(),
            dialog_sessions=set(),
            closed=False,
            disconnected=False,
            identity=None,
            desktop=None,
            private_phase=False,
            private_residue=False,
            owned_pages={'A', 'B'},
        )
        self.task = Task(
            Identity(Path.cwd(), 'session', 'task', 'local', 'Default'),
            sys.executable,
            self.relay,
            clock=lambda: self.now,
        )
        self.task.engine.target = 'A'
        self.task._tabs = {'A', 'B'}
        self.task._origins = {'A': ORIGIN, 'B': ORIGIN}
        self.revoke = Mock()
        self.panel = Panel(self.task, '42', revoke=self.revoke)
        self.client = self.panel.bind(120, 120)
        self.addCleanup(self.task.stop)

    def frame(self, client=None, revision=0):
        return (client or self.client).receive('42', 'preview', dict(revision=revision))

    def test_form_notice_requires_current_controller_and_exact_pending_destination(self):
        from dataclasses import replace
        from original_engine.private import Destination, Request
        from original_engine.telegram_private import Launches

        launches = Launches('123456')
        watch = launches.add(self.panel)
        launches.pending[watch].controller = self.client
        self.relay.private_phase = True
        raw = self.client.receive('42', 'status')
        self.assertTrue(json.loads(raw)['private'])
        d = Destination('42', 'task', 'Default', 'A', 'document', ORIGIN, 'document', 'passphrase')

        def publish(destination):
            request = Request(destination, Mock(), Mock(), clock=lambda: self.now, ttl=5)
            self.task.pending = request
            start = launches.add(request)
            link = 'https://t.me/test_bot?startapp=' + start
            launches.pending[start].notice = link
            return link

        def notice():
            return json.loads(launches.form_status(self.client, raw)).get('form_link')

        for field in ('owner', 'task', 'profile', 'target'):
            with self.subTest(field=field):
                publish(replace(d, **{field: 'other'}))
                self.assertIsNone(notice())
        link = publish(d)
        self.assertEqual(notice(), link)
        self.assertNotIn(link, raw)
        self.panel.seq += 1
        self.assertIsNone(notice())
        raw = self.client.receive('42', 'resync')
        self.assertEqual(notice(), link)
        self.relay.private_phase = False
        self.assertIsNone(notice())
        self.relay.private_phase = True
        self.now = 5
        self.assertIsNone(notice())
        self.assertEqual(self.task.pending.status, 'expired')
        current = publish(d)
        self.assertEqual(notice(), current)
        self.client.receive('42', 'cancel')
        self.assertIsNone(notice())

    def test_geometry_has_no_string_or_extra_channels(self):
        self.assertEqual(validated([125, LAYOUT['boxes']]), LAYOUT)
        for value in (
            None,
            [125, []],
            [125, LAYOUT['boxes'], 'field'],
            [True, LAYOUT['boxes']],
            [125, LAYOUT['boxes'] * 241],
            [125, [[0, 0, 0, 40, 30, 2, 0]]],
        ):
            self.assertIsNone(validated(value))
        for index, bad in enumerate((7, -1, True, 257, 1, len(LABELS), 'text')):
            box = LAYOUT['boxes'][0].copy()
            box[index] = bad
            self.assertIsNone(validated([125, [box]]))
        self.assertEqual(display_origin(ORIGIN + ':443/path?x=test#field'), ORIGIN)
        for url in (
            'http://example.org',
            'https://test@reports.example.org',
            'file:///tmp',
            'https://example.org:invalid',
            'https://[bad',
            'about:blank',
        ):
            self.assertIsNone(display_origin(url))

    def test_status_has_no_view_and_preview_requires_the_bound_controller(self):
        with patch('original_engine.preview.read_layout', return_value=LAYOUT) as read:
            self.assertNotIn(ORIGIN, self.client.receive('42', 'status'))
            self.assertEqual(self.client.receive('43', 'preview', dict(revision=0)), 'not_authorized')
            for invalid in (
                None,
                {},
                dict(revision=False),
                dict(revision=0, slot=1),
                dict(revision=0, target='B'),
                {'revision': 0, 'notice': 1},
                {'revision': 0, 'notice': True, 'target': 'B'},
            ):
                self.assertEqual(self.client.receive('42', 'preview', invalid), 'stale')
            self.assertEqual(self.frame(revision=1), 'hidden')
            read.assert_not_called()
            self.assertEqual(json.loads(self.frame()), dict(LAYOUT, site=ORIGIN, revision=0))
            self.assertEqual(self.client.receive('42', 'cancel'), 'closed')
            self.assertEqual(self.frame(), 'hidden')
            new = self.panel.bind(121, 121)
            self.assertEqual(self.frame(revision=1), 'hidden')
            self.assertEqual(json.loads(self.frame(new, 1))['revision'], 1)
            self.now = 15
            self.assertEqual(self.frame(new, 1), 'hidden')
            self.assertEqual(read.call_count, 2)

    def test_native_block_only_reports_a_fixed_reason_on_a_current_live_panel(self):
        def reason(revision=0):
            return self.client.receive('42', 'preview', {'revision': revision, 'notice': True})

        with patch('original_engine.preview.NativeSurface') as probe:
            probe.return_value.check.return_value = 'native_dialog_pending'
            self.assertEqual(self.frame(), 'hidden')
            self.assertEqual(reason(), 'native_dialog_pending')
            probe.return_value.check.return_value = 'unexpected private text'
            self.assertEqual(reason(), 'native_surface_unverified')
            self.relay.wire.call.assert_not_called()

            def private_phase(target):
                self.relay.private_phase = True
                return 'native_dialog_pending'

            probe.return_value.check.side_effect = private_phase
            self.assertEqual(reason(), 'hidden')
            self.relay.private_phase = False
            probe.return_value.check.side_effect = None
            self.client.receive('42', 'select', {'revision': 0, 'slot': self.panel.view()['tabs'][1]['slot']})
            probe.return_value.check.side_effect = [None, 'native_dialog_pending']
            self.assertEqual(reason(1), 'native_dialog_pending')
            self.relay.wire.call.assert_not_called()

    def test_known_native_attention_hides_the_view_and_never_interpolates_diagnostics(self):
        for reason in ('native_dialog_pending', 'native_surface_unverified'):
            self.task.engine.surface.status = reason
            view = self.panel.view()
            self.assertEqual(view['attention'], reason)
            self.assertTrue(view['private'])
            self.assertEqual(self.frame(), 'hidden')
        self.task.engine.surface.status = 'unexpected private text'
        self.assertNotIn('unexpected private text', self.client.receive('42', 'status'))

    def blocked_surface(self):
        self.relay.identity = {'pid': 3, 'started': 42}
        surface = self.task.engine.surface
        surface.status = 'native_dialog_pending'
        surface.held = (3, 42, 'A', 7)
        return surface

    def test_status_rechecks_only_known_writer_notice_without_resuming(self):
        self.assertEqual(self.client.receive('42', 'pause', {'revision': 0}), 'paused')
        calls_after_pause = self.relay.wire.call.call_count
        surface = self.blocked_surface()
        self.client.offer = object()

        def clear(probe, target):
            self.assertIsNot(probe, surface)
            self.assertEqual(probe.held, surface.held)
            self.assertEqual(target, 'A')
            probe.held = None

        with patch('original_engine.preview.NativeSurface.check', autospec=True, side_effect=clear) as check:
            state = json.loads(self.client.receive('42', 'status'))
            self.assertFalse(state['private'])
            self.assertEqual(state['phase'], 'paused')
            self.assertEqual(state['attention'], 'paused')
            self.assertIsNone(self.client.offer)
            self.assertIsNone(surface.held)
            self.assertIsNone(surface.status)
            self.client.receive('42', 'status')
            self.assertEqual(check.call_count, 1)
        self.assertEqual(self.relay.wire.call.call_count, calls_after_pause)

    def test_notice_never_scans_for_a_private_or_inactive_viewer(self):
        surface = self.blocked_surface()
        with patch('original_engine.preview.NativeSurface.check') as check:
            self.assertEqual(self.client.receive('99', 'status'), 'not_authorized')
            for obj, name, value in (
                (self.relay, 'private_phase', True),
                (self.relay, 'private_residue', True),
                (self.relay, 'disconnected', True),
                (self.relay, 'owned_pages', {'B'}),
                (self.task, '_private_binding', object()),
                (self.task, 'pending', object()),
                (self.relay, 'dialog_sessions', {'dialog'}),
                (self.relay, 'identity', None),
            ):
                with self.subTest(field=name), patch.object(obj, name, value):
                    self.assertTrue(json.loads(self.client.receive('42', 'status'))['private'])
            with self.task.writer():
                self.assertTrue(json.loads(self.client.receive('42', 'status'))['private'])
            self.now = 16
            self.assertEqual(self.client.receive('42', 'status'), 'inactive')
            check.assert_not_called()
        self.assertEqual(surface.status, 'native_dialog_pending')

    def test_late_status_cannot_clear_changed_binding(self):
        surface = self.blocked_surface()
        original = surface.held

        def changed(probe, target):
            probe.held = None
            self.relay.identity = {'pid': 3, 'started': 99}

        with patch('original_engine.preview.NativeSurface.check', autospec=True, side_effect=changed) as check:
            self.assertTrue(json.loads(self.client.receive('42', 'status'))['private'])
            check.assert_called_once()
            self.assertEqual(surface.held, original)

    def test_changed_profile_or_concurrent_writer_cannot_clear_the_notice(self):
        surface = self.blocked_surface()

        def write(probe, target):
            probe.held = None
            with self.task.writer():
                pass

        with patch('original_engine.preview.NativeSurface.check', autospec=True, side_effect=write) as check:
            self.assertTrue(json.loads(self.client.receive('42', 'status'))['private'])
            check.assert_called_once()
        self.relay.check_device.side_effect = [None, RuntimeError('changed'), None]
        with patch('original_engine.preview.NativeSurface.check', return_value=None) as check:
            self.assertTrue(json.loads(self.client.receive('42', 'status'))['private'])
            check.assert_called_once()
        self.assertEqual(surface.held, (3, 42, 'A', 7))

    def test_delayed_status_or_tab_choice_cannot_revive_a_lost_controller(self):
        self.assertEqual(self.client.receive('42', 'pause', {'revision': 0}), 'paused')
        slot = next(t['slot'] for t in self.panel.view()['tabs'] if not t['current'])
        for action in ('status', 'select', 'resync'):
            with self.subTest(action=action):
                issued = self.client.issued
                seen = self.client.seen
                value = {'slot': slot, 'revision': self.panel.seq} if action == 'select' else None
                self.now = seen + 14

                def slow(expiry=seen + 15):
                    self.now = expiry

                with patch.object(self.relay, 'check_device', side_effect=slow):
                    result = self.client.receive('42', action, value)
                self.assertEqual(result, 'inactive')
                self.assertEqual(self.client.seen, seen)
                self.assertEqual(self.panel.selected, 0)
                self.assertEqual(self.client.receive('42', 'resume', {'revision': self.panel.seq}), 'inactive')
                self.assertEqual(self.task.phase, 'paused')
                self.client = self.panel.bind(issued + 15, issued + 15)
                self.assertTrue(json.loads(self.client.receive('42', 'status'))['connected'])

    def test_panel_description_uses_original_deadline_on_reclaim(self):
        self.panel.deadline = 24
        self.now = 1.25
        self.assertEqual(self.panel.describe()['remaining_ms'], 22750)
        self.assertEqual(self.client.receive('42', 'cancel'), 'closed')
        self.now = 22.875
        next_client = self.panel.bind(142, 142)
        self.assertEqual(self.panel.describe()['remaining_ms'], 1125)
        self.assertEqual(json.loads(next_client.receive('42', 'resync'))['remaining'], 2)
        self.now = 24
        self.assertEqual(self.panel.describe()['remaining_ms'], 0)
        self.assertEqual(next_client.receive('42', 'status'), 'inactive')
        self.assertEqual(self.panel.deadline, 24)

    def test_panel_deadline_during_profile_check_with_live_controller(self):
        self.panel.deadline = 3
        self.now = 2
        with patch.object(self.relay, 'check_device', side_effect=lambda: setattr(self, 'now', 3)):
            self.assertEqual(self.client.receive('42', 'status'), 'inactive')
        self.assertEqual(self.client.seen, 0)
        self.assertEqual(self.task.phase, 'active')

    def test_slow_pause_applies_but_does_not_restore_expired_control(self):
        def slow(*args, **kwargs):
            self.now = 15
            return ('account',)

        self.now = 14
        with patch('original_engine.preview.checkpoint', side_effect=slow):
            self.assertEqual(self.client.receive('42', 'pause', {'revision': 0}), 'paused')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.client.seen, 0)
        self.assertEqual(self.client.receive('42', 'status'), 'inactive')

    def test_resync_does_not_renew_the_lease_or_auto_resume(self):
        self.assertEqual(self.client.receive('42', 'pause', {'revision': 0}), 'paused')
        surface = self.blocked_surface()
        self.now = 8
        with patch('original_engine.preview.NativeSurface.check', return_value='native_surface_unverified'):
            view = json.loads(self.client.receive('42', 'resync'))
        self.assertEqual(view['attention'], 'native_surface_unverified')
        self.assertTrue(view['private'])
        self.assertEqual(view['phase'], 'paused')
        self.assertEqual(surface.held, (3, 42, 'A', 7))
        self.assertEqual(self.client.seen, 0)
        self.now = 16
        self.assertEqual(self.client.receive('42', 'status'), 'inactive')

    def test_slow_notice_does_not_delay_stop_or_release_the_hold(self):
        surface = self.blocked_surface()
        entered, release = Event(), Event()

        def slow(probe, target):
            entered.set()
            release.wait(3)
            probe.held = None

        with ThreadPoolExecutor(1) as pool, patch(
            'original_engine.preview.NativeSurface.check', autospec=True, side_effect=slow
        ):
            result = pool.submit(self.client.receive, '42', 'status')
            try:
                self.assertTrue(entered.wait(1))
                self.assertEqual(self.client.receive('42', 'stop', {'revision': 0}), 'stopped')
                self.assertFalse(result.done())
            finally:
                release.set()
            self.assertEqual(result.result(1), 'inactive')
            self.assertEqual(surface.status, 'native_dialog_pending')
            self.assertEqual(self.task.phase, 'stopped')

    def test_stop_retires_inflight_profile_read_before_it_finishes(self):
        entered, release = Event(), Event()

        def delay():
            entered.set()
            release.wait(3)
            raise RuntimeError('unavailable')

        with ThreadPoolExecutor(2) as pool, patch.object(self.relay, 'check_device', delay):
            result = pool.submit(self.client.receive, '42', 'status')
            try:
                self.assertTrue(entered.wait(1))
                stop = pool.submit(self.client.receive, '42', 'stop', {'revision': 0})
                self.assertEqual(stop.result(1), 'stopped')
                self.assertFalse(result.done())
            finally:
                release.set()
            self.assertEqual(result.result(1), 'inactive')
        self.assertFalse(self.panel.binding_lost)
        self.assertEqual(self.panel.seq, 1)
        self.revoke.assert_called_once_with(self.panel)

    def test_older_profile_sample_cannot_undo_newer_status(self):
        entered, release = Event(), Event()

        def delay():
            if not entered.is_set():
                entered.set()
                release.wait(3)
            else:
                raise RuntimeError('unavailable')

        with ThreadPoolExecutor(2) as pool, patch.object(self.relay, 'check_device', delay):
            slow = pool.submit(self.client.receive, '42', 'status')
            try:
                self.assertTrue(entered.wait(1))
                self.now = 2
                recent = pool.submit(self.client.receive, '42', 'status')
                self.assertFalse(json.loads(recent.result(1))['connected'])
            finally:
                release.set()
            late = json.loads(slow.result(1))
        self.assertTrue(self.panel.binding_lost and late['private'])
        self.assertFalse(late['tabs'] or late['connected'])
        self.assertEqual(self.panel.seq, 1)
        self.assertEqual(self.client.seen, 2)

    def test_resync_loses_authority_if_controller_replaced_during_profile_read(self):
        self.assertEqual(self.client.receive('42', 'pause', {'revision': 0}), 'paused')
        entered, release = Event(), Event()

        def delay():
            entered.set()
            release.wait(3)
            raise RuntimeError('unavailable')

        with ThreadPoolExecutor(1) as pool, patch.object(self.relay, 'check_device', delay):
            slow = pool.submit(self.client.receive, '42', 'resync')
            try:
                self.assertTrue(entered.wait(1))
                self.assertEqual(self.panel.seq, 2)
                self.assertEqual(self.client.receive('42', 'cancel'), 'closed')
                fresh = self.panel.bind(121, 121)
            finally:
                release.set()
            self.assertEqual(slow.result(1), 'inactive')
        self.assertEqual(self.panel.seq, 3)
        self.assertFalse(self.panel.binding_lost)
        state = json.loads(fresh.receive('42', 'status'))
        self.assertTrue(state['connected'])
        self.assertEqual(state['phase'], 'paused')

    def test_layout_not_read_with_privacy_popup_or_writer(self):
        with patch('original_engine.preview.read_layout') as read:
            for obj, name, value in (
                (self.task, 'pending', object()),
                (self.task, '_private_binding', object()),
                (self.relay, 'owned_pages', {'A', 'B', 'child'}),
                (self.relay, 'owned_pages', {'B'}),
                (self.relay, 'private_phase', True),
                (self.relay, 'private_residue', True),
                (self.relay, 'dialog_sessions', {'dialog'}),
                (self.relay, 'closed', True),
                (self.relay, 'disconnected', True),
                (self.task.engine.surface, 'status', 'native_dialog_pending'),
                (self.task.engine, 'target', 'B'),
                (self.task, '_origins', {}),
            ):
                with self.subTest(field=name), patch.object(obj, name, value):
                    self.assertEqual(self.frame(), 'hidden')
            with self.task.writer():
                self.assertEqual(self.frame(), 'hidden')
            read.assert_not_called()

    def test_sample_invalidated_even_if_short_action_already_finished(self):
        def write(*args):
            with self.task.writer():
                pass
            return LAYOUT

        with patch('original_engine.preview.read_layout', side_effect=write):
            self.assertEqual(self.frame(), 'hidden')

    def test_pause_revokes_read_without_waiting_for_browser(self):
        ready = Event()
        release = Event()

        def slow(*args):
            ready.set()
            release.wait(3)
            return LAYOUT

        with ThreadPoolExecutor(1) as pool, patch('original_engine.preview.read_layout', side_effect=slow):
            future = pool.submit(self.frame)
            try:
                self.assertTrue(ready.wait(1))
                self.assertEqual(self.frame(), 'hidden')
                self.assertEqual(self.client.receive('42', 'pause', dict(revision=0)), 'paused')
                self.assertFalse(future.done())
            finally:
                release.set()
            self.assertEqual(future.result(timeout=1), 'hidden')
            self.assertEqual(self.task.phase, 'paused')

    def test_stop_retires_reader_before_private_action_can_begin(self):
        gate = Event()
        ready = Event()

        def slow(*args):
            ready.set()
            gate.wait(3)
            return LAYOUT

        def private():
            with self.task.writer(private=True):
                self.fail('private access should not be granted')

        with ThreadPoolExecutor(2) as pool, patch('original_engine.preview.read_layout', side_effect=slow):
            future = pool.submit(self.frame)
            try:
                self.assertTrue(ready.wait(1))
                action = pool.submit(private)
                for _ in range(100):
                    if self.task.lock.locked():
                        break
                    gate.wait(0.005)
                self.assertTrue(self.task.lock.locked())
                self.assertFalse(action.done())
                self.task.stop()
                self.revoke.assert_called_once_with(self.panel)
            finally:
                gate.set()
            self.assertEqual(future.result(timeout=1), 'hidden')
            with self.assertRaisesRegex(EngineError, 'task_cancelled'):
                action.result(timeout=1)

    def test_park_and_reopen_does_not_transfer_monitor(self):
        self.assertTrue(self.task.hold('parked'))
        self.assertTrue(self.panel.closed)
        self.revoke.assert_called_once_with(self.panel)
        self.assertIsNone(self.task.panel)
        self.task.engine.resumable = Mock(return_value=True)
        self.assertTrue(self.task.resume('session', 'parked'))
        self.assertEqual(self.frame(), 'hidden')

    def test_navigation_during_sample_is_not_sent(self):
        tree = dict(id='frame', loaderId='first', url=ORIGIN + '/home', securityOrigin=ORIGIN)
        for change in (
            dict(loaderId='second'),
            dict(url=ORIGIN + '/other'),
            dict(securityOrigin='null'),
            dict(unreachableUrl=ORIGIN),
            dict(id='new'),
        ):
            with self.subTest(keys=list(change)):
                self.relay.wire.call.side_effect = [
                    dict(sessionId='owned'),
                    dict(frameTree=dict(frame=tree)),
                    dict(executionContextId=12),
                    dict(result=dict(value=[125, LAYOUT['boxes']])),
                    dict(frameTree=dict(frame=dict(tree, **change))),
                    {},
                ]
                self.assertEqual(self.frame(), 'hidden')
                self.assertEqual(self.relay.wire.call.call_args.args[0], 'Target.detachFromTarget')

    def test_offline_announcement_releases_the_panel(self):
        self.panel.close()
        owner = dict(platform='telegram', actor='42', chat_id='42', chat_type='dm')
        app = Mock()
        app.announce.side_effect = EngineError('channel_offline')
        channels = Channels(lambda: dict(owner_id='42'), Mock())
        with (
            patch('original_engine.channels.MiniApp', return_value=app),
            self.assertRaisesRegex(EngineError, 'channel_offline'),
        ):
            channels.monitor(self.task, **owner)
        self.assertIsNone(self.task.panel)
        app.launches.revoke.assert_called_once()
        channels.close()

    def _action(self, action):
        return self.client.receive('42', action, {'revision': self.panel.seq})

    def test_live_pause_during_inspect_uses_pause_evidence_not_first_resume(self):
        def inspect(target):
            self.assertEqual(self._action('pause'), 'paused')
            self.assertFalse(self.panel.view()['may_take'])
            self.assertEqual(self._action('resume'), 'reconcile')
            self.assertEqual(self.frame(revision=self.panel.seq), 'hidden')
            return {'target': 'A', 'state': {}}

        self.relay._inventory.return_value = [
            {'targetId': 'A', 'type': 'page'},
            {'targetId': 'B', 'type': 'page'},
        ]
        original = ('account', 'original')
        with (
            patch.object(self.task.engine, 'proc', Mock()),
            patch.object(self.task.engine, 'inspect', side_effect=inspect),
            patch.object(self.task.engine.surface, 'check', return_value=None),
            patch(
                'original_engine.preview._observe', side_effect=[original, ('account', 'peer'), original]
            ) as observe,
        ):
            self.task.perform('inspect', target='A')
            self.assertIsNone(self.task._inspection_target)
            self.assertTrue(self.panel.view()['may_take'])
            self.assertEqual(self._action('resume'), 'reconcile')
            self.assertEqual(self.task.phase, 'paused')
            self.assertEqual(self._action('resume'), 'resumed')
            self.assertEqual([c.kwargs['pause'][1] for c in observe.call_args_list], [False, True, True])
            self.assertEqual(len({c.kwargs['pause'][0] for c in observe.call_args_list}), 1)

    def test_pause_during_capabilities_preserves_handback_until_inspect(self):
        def listing():
            self.assertEqual(self._action('pause'), 'paused')
            self.assertEqual(self._action('resume'), 'reconcile')
            self.assertFalse(self.panel.view()['may_take'])
            return {'status': 'available'}

        self.task._handback = {'changed': True}
        self.relay._inventory.return_value = [
            {'targetId': key, 'type': 'page'} for key in ('A', 'B')
        ]
        with (
            patch.object(self.task.engine, 'proc', Mock()),
            patch.object(self.task.engine.surface, 'check', return_value=None),
            patch.object(self.task.router, 'capabilities', side_effect=listing) as read,
            patch('original_engine.preview._observe', return_value=('account', 'same')) as observe,
        ):
            self.assertEqual(self.task.perform('capabilities')['status'], 'available')
            self.assertIsNone(self.task._inspection_target)
            self.assertEqual(self.task.phase, 'paused')
            self.assertEqual(self._action('resume'), 'resumed')
            self.assertEqual([c.kwargs['pause'][1] for c in observe.call_args_list], [False, True])
            read.assert_called_once_with()
            with self.assertRaisesRegex(EngineError, 'inspect_after_takeover'):
                self.task.perform('new_tab', url=ORIGIN)
            with patch.object(self.task.engine, 'inspect', return_value={'target': 'A', 'state': {}}):
                self.assertEqual(self.task.perform('inspect')['handback'], {'changed': True})
            self.assertIsNone(self.task._handback)

    def test_no_checkpoint_for_switching_tabs_or_ordinary_read_or_private_writer(self):
        for kwargs in (
            {},
            {'read': True},
            {'read': True, 'private': True},
            {'read': True, 'inspect_target': 'B'},
        ):
            with (
                self.subTest(kwargs=kwargs),
                patch.object(self.task, '_phase', 'active'),
                patch('original_engine.preview._observe') as observe,
            ):
                with self.task.writer(**kwargs):
                    self.assertEqual(self._action('pause'), 'paused')
                    self.assertIsNone(self.task._pause_identity)
                    self.assertFalse(self.panel.view()['may_take'])
                observe.assert_not_called()
                self.assertIsNone(self.task._inspection_target)
                self.assertEqual(self.task.phase, 'paused')

    def test_failed_inspection_never_leaves_permission_for_the_next_writer(self):
        with (
            patch.object(self.task.engine, 'proc', Mock()),
            patch.object(self.task.engine, 'inspect', side_effect=EngineError('dialog_pending')),
            self.assertRaisesRegex(EngineError, 'dialog_pending'),
        ):
            self.task.perform('inspect')
        self.assertIsNone(self.task._inspection_target)
        with patch('original_engine.preview._observe') as observe, self.task.writer():
            self.assertEqual(self._action('pause'), 'paused')
            observe.assert_not_called()
            self.assertIsNone(self.task._pause_identity)
