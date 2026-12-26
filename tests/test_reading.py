"""The owner admits a single presentation change. A disconnected agent stays paused."""

import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, RLock
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import reading
from original_engine.panel import Panel
from original_engine.harness import EngineError
from original_engine.task import Identity, Task


class ReadingTests(unittest.TestCase):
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
        self.relay._inventory.return_value = [dict(targetId=k, type='page') for k in ('A', 'B')]
        self.task = Task(
            Identity(Path.cwd(), 'session', 'task', 'local', 'Default'),
            sys.executable,
            self.relay,
            clock=lambda: self.now,
        )
        self.addCleanup(self.task.stop)
        self.task.engine.target = 'A'
        self.task._tabs = {'A', 'B'}
        self.task._origins = dict.fromkeys(('A', 'B'), 'https://reports.example.org')
        self.panel = Panel(self.task, '42', revoke=Mock())
        self.ctl = self.panel.bind(101, 101)
        self.panel.view()
        for module in ('preview', 'reading'):
            self.enterContext(patch('original_engine.' + module + '.checkpoint', return_value=('account',)))
        self.seen = []
        self.loader = 'doc'
        self.before = lambda: None
        self.enterContext(patch('original_engine.reading._observe', side_effect=self.observe))

    def observe(self, engine, target, origin, *, reading, report=False):
        if hasattr(reading, 'receipt'):
            return reading.result('d' * 64, self.loader)
        if not reading.offer:
            return reading.result(
                [[125, [[3, 1, 1, 128, 28, 0, 0]]], [['down', 0]], 'a' * 64, [{'view': 'd' * 64}]],
                self.loader,
            )
        self.before()
        with reading.dispatch(self.loader):
            self.seen.append((target, reading.index))
            return reading.result(True, self.loader)

    def command(self, action, **args):
        return self.ctl.receive('42', action, dict(revision=self.panel.seq, **args))

    def take(self):
        self.guard = self.enterContext(patch('original_engine.reading._native_ready', return_value=True))
        self.assertEqual(self.command('pause'), 'paused')
        self.assertEqual(self.command('takeover'), 'taken')

    def offer(self):
        data = json.loads(self.command('preview'))
        self.assertEqual(set(data), {'aspect', 'boxes', 'choices', 'serial', 'site', 'revision'})
        self.assertEqual(data['choices'], [['down', 0]])
        return dict(revision=data['revision'], serial=data['serial'], index=0)

    def step(self, data):
        return self.ctl.receive('42', 'read_step', data)

    def test_resync_retires_old_commands_without_resuming_or_extending_the_lease(self):
        self.take()
        self.assertEqual(self.command('select', slot=self.panel.slots['B']), 'selected')
        old = self.offer()
        last = self.ctl.seen
        self.now += 1
        self.assertEqual(self.ctl.receive('43', 'resync'), 'not_authorized')
        self.assertEqual(self.ctl.receive('42', 'resync', old), 'unavailable')
        self.assertEqual(self.panel.seq, old['revision'])
        status = json.loads(self.ctl.receive('42', 'resync'))
        self.assertTrue(status['takeover'])
        self.assertEqual(status['phase'], 'paused')
        self.assertEqual(status['revision'], old['revision'] + 1)
        self.assertTrue(any(t['view'] and not t['current'] for t in status['tabs']))
        self.assertEqual(self.task.engine.target, 'A')
        self.assertEqual(self.step(old), 'stale')
        for action in ('resume', 'stop', 'pause'):
            self.assertEqual(self.ctl.receive('42', action, {'revision': old['revision']}), 'stale')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.ctl.seen, last)
        self.assertIsNone(self.ctl.offer)
        self.now += 14
        self.assertEqual(self.ctl.receive('42', 'resync'), 'inactive')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.seen, [])

    def test_resync_while_page_check_pending_retires_the_uncommitted_step(self):
        self.take()
        old = self.offer()
        self.before = lambda: self.ctl.receive('42', 'resync')
        self.assertEqual(self.step(old), 'reconcile')
        self.assertEqual(self.seen, [])
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.step(old), 'stale')
        self.before = lambda: None
        self.assertEqual(self.step(self.offer()), 'view_changed')
        self.assertEqual(self.seen, [('A', 0)])

    def test_takeover_requires_signed_owner_pause_and_proven_local_window(self):
        self.assertEqual(self.command('pause'), 'paused')
        self.assertEqual(self.panel.receive('42', 'takeover', dict(revision=self.panel.seq)), 'unavailable')
        self.assertEqual(self.command('takeover', target='A'), 'unavailable')
        with (
            patch.object(reading.sys, 'platform', 'darwin'),
            patch.object(reading, 'NativeSurface') as observer,
        ):
            observer.return_value.check.return_value = None
            self.assertEqual(self.command('takeover'), 'reconcile')
            self.relay.identity = {'pid': 1}
            self.relay.desktop = Mock()
            self.assertEqual(self.command('takeover'), 'reconcile')
            observer.assert_not_called()
            self.relay.desktop = None
            observer.return_value.check.return_value = 'native_dialog_pending'
            self.assertEqual(self.command('takeover'), 'reconcile')
            observer.return_value.check.return_value = None
            observer.return_value.check.side_effect = lambda _: setattr(self.relay, 'identity', None)
            self.assertEqual(self.command('takeover'), 'reconcile')
            observer.return_value.check.side_effect = None
            self.relay.identity = {'pid': 1}
            self.assertEqual(self.command('takeover'), 'taken')
        self.assertEqual(self.task.phase, 'paused')

    def test_client_cannot_supply_a_command_or_another_destination(self):
        self.take()
        data = self.offer()
        for fields in (
            dict(revision=False),
            dict(index=True),
            dict(index=-1),
            dict(index=1),
            dict(index='0'),
            dict(serial=0),
            dict(serial=[]),
            dict(target='B'),
            dict(url='https://else.example.org'),
            dict(label=3),
            dict(verb='click'),
            dict(x=1, y=2),
        ):
            self.assertEqual(self.step(dict(data, **fields)), 'stale')
        self.assertEqual(self.ctl.receive('43', 'read_step', data), 'not_authorized')
        self.assertEqual(self.step(data), 'view_changed')
        self.assertEqual(self.step(data), 'stale')
        self.assertEqual(self.seen, [('A', 0)])
        self.assertEqual(self.panel.view()['change_slot'], self.panel.slots['A'])

    def test_no_private_values_or_unbounded_labels_in_owner_frame(self):
        self.take()
        self.offer()
        op = reading.Reading(self.ctl, self.ctl.offer.ticket, self.panel.seq)
        layout = [125, [[3, 1, 1, 128, 28, 0, 0]]]
        for choices in (
            [['expand', False]],
            [['collapse', 0]],
            [['expand', len(reading.LABELS)]],
            [['up', 1]],
            [['click', 0]],
            [['down', 0, 'raw']],
            [['down', 0]] * 15,
            [None],
            'raw',
        ):
            self.assertIsNone(op.result([layout, choices, 'a' * 64], 'doc'))
        for stamp in ('raw', None, 'a' * 65, True):
            self.assertIsNone(op.result([layout, [], stamp], 'doc'))
        status = self.ctl.receive('42', 'status')
        self.assertNotIn(self.ctl.offer.salt, status)
        self.assertNotIn(self.ctl.offer.stamp, status)
        self.assertNotIn(str(self.ctl.offer.serial), status)

    def test_preview_anchor_binds_one_offered_label_and_role_not_coordinates(self):
        self.take()
        self.offer()
        op = reading.Reading(self.ctl, self.ctl.offer.ticket, self.panel.seq)
        label = reading.LABELS.index('Help')
        boxes = [
            [6, 1, 1, 128, 28, label, 0],
            [4, 2, 40, 60, 51, label, 0],
            [6, 2, 65, 99, 88, label, 1],
            [6, 1, 90, 100, 121, reading.LABELS.index('Detail'), 0],
        ]
        choices = [['expand', label], ['follow', label], ['down', 0]]
        view = {'view': 'd' * 64}
        prefix = [[125, boxes], choices, 'a' * 64, [view, 'b' * 64, view]]
        anchors = [0, 1, None]
        frame = op.result([*prefix, anchors], 'doc')[0]
        self.assertEqual(frame, {'aspect': 125, 'boxes': boxes, 'anchors': anchors})
        self.assertNotIn('anchors', op.result([*prefix, [None] * 3], 'doc')[0])
        for bad in (
            None, {}, 'raw', [], [0, 1], [0, 1, 2, 3], [True, 1, None], [0, -1, None],
            [[2, 3], 1, None], [4, 1, None], [1, 0, None], [2, 1, None], [3, 1, None],
            [0, 1, 3], [0, 'url', None],
        ):
            self.assertIsNone(op.result([*prefix, bad], 'doc'))
        twice = [['expand', label], ['collapse', label]]
        self.assertIsNone(op.result([[125, boxes], twice, 'a' * 64, [view, view], [0, 0]], 'doc'))

    def test_same_serial_from_preview_and_list_can_only_apply_once(self):
        self.take()
        offer = self.offer()
        for extra in ({'x': 1, 'y': 2}, {'box': 0}, {'anchors': [1]}, {'selector': 'details'}):
            self.assertEqual(self.step({**offer, **extra}), 'stale')
        self.assertEqual(self.step(offer), 'view_changed')
        self.assertEqual(self.step(offer.copy()), 'stale')
        self.assertEqual(len(self.seen), 1)

    def test_view_receipt_is_required_scoped_to_view_and_private(self):
        self.take()
        self.offer()
        op = reading.Reading(self.ctl, self.ctl.offer.ticket, self.panel.seq)
        label = reading.LABELS.index('Help')
        layout = [125, [[4, 1, 1, 128, 28, label, 0]]]
        view = {'view': 'd' * 64}
        for bad in (None, {}, 'a' * 64, {'view': False}, {'view': 'raw'}, {**view, 'url': 'hidden'}):
            self.assertIsNone(op.result([layout, [['down', 0]], 'a' * 64, [bad]], 'doc'))
        self.assertIsNone(op.result([layout, [['follow', label]], 'a' * 64, [view]], 'doc'))
        self.assertNotIn(view['view'], self.command('preview'))
        self.assertNotIn(view['view'], repr(self.ctl.offer))

    def test_lost_view_reply_still_protects_the_other_tab(self):
        self.take()
        self.assertEqual(self.command('select', slot=self.panel.slots['B']), 'selected')
        command = self.offer()

        def lost(engine, target, origin, *, reading, report=False):
            with reading.dispatch(self.loader):
                self.seen.append((target, reading.index))
                raise TimeoutError()

        with patch('original_engine.reading._observe', side_effect=lost):
            self.assertEqual(self.step(command), 'reconcile')
        self.assertEqual(self.command('select', slot=self.panel.slots['A']), 'selected')
        self.loader = 'replacement'
        self.assertEqual(self.command('resume'), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.step(command), 'stale')
        self.loader = 'doc'
        self.assertEqual(self.command('resume'), 'resumed')
        self.assertEqual(self.task._handback, {'other_tabs': 'view_requested'})
        self.assertEqual(self.seen, [('B', 0)])

    def test_view_receipt_cannot_replace_a_navigation_proof(self):
        self.take()
        self.assertEqual(self.step(self.offer()), 'view_changed')
        proof = self.task._handoff.views['A']
        self.assertTrue(proof.view)
        self.assertNotIn(proof.receipt, repr(proof))
        self.assertNotIn(proof.salt, self.command('status'))
        self.task._pause_identity = ('A', 'origin', 'nonce', ('same_document', 'before'))
        current = ('A', 'origin', 'nonce', ('same_document', self.loader))
        with patch('original_engine.reading.checkpoint', return_value=current):
            self.assertEqual(self.command('resume'), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')
        self.assertIsNone(self.task._handback)

    def test_only_fixed_link_labels_with_matching_local_receipts(self):
        self.take()
        self.offer()
        op = reading.Reading(self.ctl, self.ctl.offer.ticket, self.panel.seq)
        layout = [125, [[4, 1, 1, 128, 28, 0, 0]]]
        label = reading.LABELS.index('Help')
        receipt = 'a' * 64
        good = [layout, [['follow', label]], 'b' * 64, [receipt]]
        self.assertEqual(op.result(good, 'doc')[-1], (receipt,))
        self.assertIsNone(op.result(good[:3], 'doc'))
        for bad in ('https://example.com', [None], ['1' * 63], [receipt, receipt], [True], ['Z' * 64]):
            self.assertIsNone(op.result([*good[:3], bad], 'doc'))
        for verb, n in [
            ('follow', reading.LABELS.index('Cancel')),
            ('follow', 0),
            ('open', label),
            ('down', 0),
            ('expand', label),
        ]:
            self.assertIsNone(op.result([layout, [[verb, n]], good[2], good[3]], 'doc'))

    def test_lost_reply_never_replays_click_and_new_panel_must_verify_with_same_owner(self):
        self.take()
        label = reading.LABELS.index('Help')
        count = 0
        receipt = 'a' * 64
        arrived = False

        def navigate(engine, target, origin, *, reading, report=False):
            nonlocal count
            if hasattr(reading, 'receipt'):
                return reading.result(receipt if arrived else 'c' * 64, 'dest')
            if not reading.offer:
                return reading.result(
                    [[125, [[4, 1, 1, 128, 28, label, 0]]], [['follow', label]], 'b' * 64, [receipt]], 'doc'
                )
            with reading.dispatch('doc'):
                count += 1
                raise TimeoutError()

        with patch('original_engine.reading._observe', side_effect=navigate):
            frame = json.loads(self.command('preview'))
            self.assertNotIn(receipt, str(frame))
            self.assertNotIn(self.ctl.offer.salt, str(frame))
            req = dict(revision=self.panel.seq, index=0, serial=frame['serial'])
            with patch('original_engine.reading.time.monotonic', side_effect=[1, 3]):
                self.assertEqual(self.step(req), 'reconcile')
            self.assertEqual(self.step(req), 'stale')
            self.assertEqual(count, 1)
        self.assertTrue(self.task._handoff.visits)
        self.panel.close()
        with self.assertRaises(EngineError):
            Panel(self.task, 'intruder', revoke=Mock())
        self.panel = Panel(self.task, '42', revoke=Mock())
        self.ctl = self.panel.bind(102, 102)
        with patch('original_engine.reading._observe', side_effect=navigate):
            self.assertEqual(self.command('resume'), 'reconcile')
            self.assertEqual(self.task.phase, 'paused')
            self.assertEqual(self.command('takeover'), 'reconcile')
            arrived = True
            self.assertEqual(self.panel.receive('42', 'resume', dict(revision=self.panel.seq)), 'reconcile')
            self.assertEqual(self.command('resume'), 'resumed')
        self.assertEqual(count, 1)
        self.assertIsNone(self.task._handoff)

    def wait_for_handback(self, pool):
        self.panel.announced = True
        self.task.engine.dialog_wait = 3
        waiter = pool.submit(self.panel.monitor, '42')
        for _ in range(100):
            if self.panel._waiter is not None or waiter.done():
                break
            Event().wait(0.005)
        self.assertIsNotNone(self.panel._waiter)
        return waiter

    def test_monitor_reclaim_does_not_resume_until_owner_returns(self):
        self.take()
        self.assertEqual(self.step(self.offer()), 'view_changed')
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiter = self.wait_for_handback(pool)
            self.assertFalse(self.task.lock.locked())
            for other in ('42', '43'):
                with self.assertRaisesRegex(EngineError, 'controller_busy'):
                    self.panel.monitor(other)
            self.assertEqual(self.ctl.receive('42', 'cancel'), 'closed')
            self.assertFalse(waiter.done())
            self.ctl = self.panel.bind(102, 102)
            self.guard.return_value = False
            self.assertEqual(self.command('resume'), 'reconcile')
            self.assertFalse(waiter.done())
            self.guard.return_value = True
            self.assertEqual(self.command('resume'), 'resumed')
            result = waiter.result(1)
        self.assertEqual(self.panel.monitor('42'), result)
        self.assertIn('action=inspect', result.pop('guidance'))
        self.assertEqual(result, {
            'success': True, 'executor': 'independent', 'status': 'control_returned',
            'next_action': 'inspect', 'handback': {'agent_tab': 'view_requested'},
        })
        self.assertIsNone(self.panel._waiter)
        result['handback'].clear()
        self.assertEqual(self.task._handback, {'agent_tab': 'view_requested'})

    def test_only_owner_stop_releases_once_without_blocking_other_callbacks(self):
        entered, finish = Event(), Event()
        released = []

        def release(task):
            released.append((task, task.phase, task.panel))
            entered.set()
            finish.wait(3)

        self.task.on_owner_stop = release
        self.assertEqual(self.ctl.receive('43', 'stop', {'revision': 0}), 'not_authorized')
        self.assertEqual(self.ctl.receive('42', 'stop', {'revision': 1}), 'stale')
        self.assertFalse(released)
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(self.command, 'stop')
            try:
                self.assertTrue(entered.wait(1))
                again = pool.submit(self.ctl.receive, '42', 'stop', {'revision': 0})
                self.assertEqual(again.result(1), 'inactive')
                self.assertFalse(first.done())
            finally:
                finish.set()
            self.assertEqual(first.result(1), 'stopped')
        self.task.stop()
        self.assertEqual(released, [(self.task, 'stopped', None)])

    def test_stop_wakes_monitor_and_does_not_report_a_return(self):
        self.take()
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiter = self.wait_for_handback(pool)
            self.assertEqual(self.command('stop'), 'stopped')
            with self.assertRaisesRegex(EngineError, 'control_not_returned'):
                waiter.result(1)
        self.assertIsNone(self.panel._waiter)
        self.assertIsNone(self.task._handback)
        self.assertEqual(self.task.phase, 'stopped')

    def test_new_pause_overtakes_monitor_wakeup(self):
        self.take()
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiter = self.wait_for_handback(pool)
            with self.panel.lock:
                self.assertEqual(self.command('resume'), 'resumed')
                self.assertEqual(self.command('pause'), 'paused')
                self.assertEqual(self.command('resume'), 'resumed')
            with self.assertRaisesRegex(EngineError, 'control_not_returned'):
                waiter.result(1)
        self.assertIsNone(self.panel._waiter)

    def test_panel_retirement_does_not_wake_new_task_or_clear_manual_pause(self):
        self.take()
        self.assertEqual(self.step(self.offer()), 'view_changed')
        previous = self.panel
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiter = self.wait_for_handback(pool)
            previous.close()
            self.assertEqual(self.task.phase, 'paused')
            self.panel = Panel(self.task, '42', revoke=Mock())
            self.ctl = self.panel.bind(102, 102)
            with self.assertRaisesRegex(EngineError, 'control_not_returned'):
                waiter.result(1)
        self.assertIsNone(previous._waiter)
        self.assertEqual(self.command('resume'), 'resumed')
        self.assertEqual(self.task._handback, {'agent_tab': 'view_requested'})

    def test_monitor_timeout_has_no_implicit_resume_or_lease_extension(self):
        self.take()
        self.panel.announced = True
        started = self.ctl.seen
        self.panel.deadline = self.now + 0.04
        deadline = self.panel.deadline
        for invalid in (False, 601, 0, -1):
            self.task.engine.dialog_wait = invalid
            with self.assertRaisesRegex(EngineError, 'invalid_wait_limit'):
                self.panel.monitor('42')
        self.task.engine.dialog_wait = 30
        with self.assertRaisesRegex(EngineError, 'monitor_wait_expired'):
            self.panel.monitor('42')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.panel.deadline, deadline)
        self.assertEqual(self.ctl.seen, started)
        self.assertIsNone(self.panel._waiter)
        self.assertIsNone(self.task._handback)

    def test_repeated_takeover_preserves_changes_until_successful_inspection(self):
        self.take()
        self.assertEqual(self.step(self.offer()), 'view_changed')
        self.assertEqual(self.command('resume'), 'resumed')
        self.assertEqual(self.command('pause'), 'paused')
        self.assertEqual(self.command('takeover'), 'taken')
        self.assertEqual(self.command('select', slot=self.panel.slots['B']), 'selected')
        self.assertEqual(self.step(self.offer()), 'view_changed')
        self.assertEqual(self.command('resume'), 'resumed')
        self.assertEqual(self.task._handback, {'agent_tab': 'view_requested', 'other_tabs': 'view_requested'})
        with self.assertRaisesRegex(EngineError, 'inspect_after_takeover'), self.task.writer(private=True):
            self.fail('unexpected private writer')
        for action in ('open', 'new_tab', 'act', 'catalog'):
            with self.assertRaisesRegex(EngineError, 'inspect_after_takeover'):
                self.task.perform(action)
        with patch.object(self.task.engine, 'proc', Mock()), patch.object(self.task.engine, 'inspect') as inspect:
            inspect.side_effect = EngineError('dialog_pending')
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                self.task.perform('inspect')
            self.assertTrue(self.task._handback)
            inspect.side_effect = None
            inspect.return_value = {'target': 'A', 'state': {}}
            expected = self.task._handback
            self.assertEqual(self.task.perform('inspect')['handback'], expected)
            self.assertIsNone(self.task._handback)
            inspect.return_value = {'target': 'A', 'state': {}}
            self.assertNotIn('handback', self.task.perform('inspect'))
        with self.task.writer():
            pass

    def test_switch_cannot_consume_a_handback_for_the_agent_tab(self):
        self.take()
        self.assertEqual(self.step(self.offer()), 'view_changed')
        self.assertEqual(self.command('resume'), 'resumed')
        task = self.task

        def inspect(target):
            task.engine.target = target or task.engine.target
            return {'target': task.engine.target, 'state': {}}

        with (
            patch.object(task.engine, 'proc', Mock()),
            patch.object(task.engine, 'inspect', side_effect=inspect) as read,
        ):
            for selected in ('B', 'unknown'):
                with self.assertRaisesRegex(EngineError, 'inspect_after_takeover'):
                    task.perform('inspect', target=selected)
            read.assert_not_called()
            self.assertEqual((task.engine.target, self.panel.target), ('A', 'A'))
            self.assertEqual(task.perform('inspect', target='A')['handback'], {'agent_tab': 'view_requested'})
            self.assertIsNone(task._handback)
            self.assertEqual(task.perform('inspect', target='B')['target'], 'B')
            self.assertEqual(self.panel.target, 'B')

    def test_kept_target_does_not_replace_pending_handback_on_resume(self):
        self.take()
        self.assertEqual(self.step(self.offer()), 'view_changed')
        self.assertEqual(self.command('resume'), 'resumed')
        task = self.task
        self.assertTrue(task.hold('parked', target='B'))
        with patch.object(task.engine, 'resumable', side_effect=lambda t: t == 'B'):
            self.assertFalse(task.resume(task.identity.conversation, 'parked'))
        self.assertEqual(task.phase, 'parked')
        with patch.object(task.engine, 'resumable', return_value=True) as ready:
            self.assertTrue(task.resume(task.identity.conversation, 'parked'))
        self.assertEqual([c.args for c in ready.call_args_list], [('B',), ('A',)])
        self.assertEqual(task.engine.target, 'A')
        self.assertEqual(task._handback, {'agent_tab': 'view_requested'})
        with (
            patch.object(task.engine, 'proc', Mock()),
            patch.object(task.engine, 'inspect', return_value={'target': 'A', 'state': {}}),
        ):
            self.assertIn('handback', task.perform('inspect'))
        self.assertTrue(task.hold('parked', target='B'))
        with patch.object(task.engine, 'resumable', return_value=True):
            self.assertTrue(task.resume(task.identity.conversation, 'parked'))
        self.assertEqual(task.engine.target, 'B')

    def test_pause_and_view_only_do_not_force_extra_inspection(self):
        self.take()
        self.offer()
        self.assertEqual(self.command('resume'), 'resumed')
        self.assertIsNone(self.task._handback)
        with self.task.writer():
            pass

    def test_renewed_panel_still_needs_the_native_interlock(self):
        self.assertFalse(self.panel.handoff)
        self.take()
        self.assertTrue(self.panel.handoff)
        self.panel.close()
        self.assertFalse(self.panel.handoff)
        self.panel = Panel(self.task, '42', revoke=Mock())
        self.ctl = self.panel.bind(102, 102)
        self.assertTrue(self.panel.handoff)
        self.guard.return_value = False
        self.assertEqual(self.command('resume'), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.command('stop'), 'stopped')
        self.assertIsNone(self.task._handoff)

    def test_slow_preview_never_issues_a_hidden_offer(self):
        self.take()
        previous = self.offer()
        with patch('original_engine.preview.time.monotonic', side_effect=(0, 1.2)):
            self.assertEqual(self.command('preview'), 'hidden')
        self.assertIsNone(self.ctl.offer)
        self.assertEqual(self.step(previous), 'stale')
        self.assertFalse(self.seen)

    def test_new_frame_expiry_and_request_do_not_refresh_owner(self):
        self.take()
        old = self.offer()
        fresh = self.offer()
        self.assertEqual(self.step(old), 'stale')
        self.now = 1.85
        self.assertEqual(self.step(fresh), 'stale')
        self.now = 14.9
        last = self.offer()
        self.now = 15
        self.assertEqual(self.step(last), 'stale')
        self.assertEqual(self.command('resume'), 'inactive')
        self.assertEqual(self.task.phase, 'paused')
        self.assertFalse(self.seen)

    def test_fresh_heartbeat_does_not_prolong_an_old_step(self):
        self.take()
        self.now = 14.9
        old = self.offer()
        self.assertEqual(self.ctl.offer.expires, 15)
        self.ctl.receive('42', 'status')
        self.now = 15
        self.assertFalse(self.ctl.expired)
        self.assertEqual(self.step(old), 'stale')
        self.panel.deadline = 15.1
        self.offer()
        self.assertEqual(self.ctl.offer.expires, 15.1)
        self.assertFalse(self.seen)

    def test_document_or_child_changed_before_dispatch(self):
        self.take()
        first = self.offer()
        self.loader = 'different'
        self.assertEqual(self.step(first), 'reconcile')
        second = self.offer()
        self.relay._inventory.return_value.append(dict(type='page', targetId='unknown'))
        self.assertEqual(self.step(second), 'reconcile')
        self.assertFalse(self.seen)
        self.assertEqual(self.task.phase, 'paused')

    def test_lost_selection_on_return_needs_explicit_selection_after_reclaim(self):
        self.take()
        self.assertEqual(self.command('select', slot=self.panel.slots['B']), 'selected')
        self.assertEqual(self.step(self.offer()), 'view_changed')
        self.ctl.receive('42', 'cancel')
        self.ctl = self.panel.bind(102, 102)
        self.relay.owned_pages.remove('B')
        self.assertEqual(self.command('resume'), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.command('select', slot=self.panel.slots['A']), 'selected')
        self.guard.return_value = False
        self.assertEqual(self.command('resume'), 'reconcile')
        self.guard.return_value = True
        self.assertEqual(self.command('resume'), 'resumed')
        self.assertEqual(self.seen, [('B', 0)])

    def test_closed_during_final_check_cannot_restore_writer(self):
        self.take()
        self.command('select', slot=self.panel.slots['B'])
        self.relay._inventory.side_effect = lambda: (
            self.relay.owned_pages.discard('B') or [dict(type='page', targetId='A')]
        )
        self.assertEqual(self.command('resume'), 'reconcile')
        self.assertTrue(self.panel.view()['selection_lost'])
        self.assertEqual(self.task.phase, 'paused')

    def test_lost_binding_retires_tabs_and_offer_until_a_new_verified_status(self):
        self.take()
        data = self.offer()
        self.relay.check_device.side_effect = RuntimeError('unavailable /sensitive/location')
        status = self.command('status')
        self.assertNotIn('sensitive', status)
        lost = json.loads(status)
        self.assertFalse(lost['connected'] or lost['tabs'] or lost['may_take'])
        self.assertTrue(lost['private'])
        self.assertEqual(lost['attention'], 'disconnected')
        self.assertGreater(lost['revision'], data['revision'])
        self.assertEqual(self.command('status'), status)
        self.assertIsNone(self.ctl.offer)
        self.relay.check_device.side_effect = None
        self.assertEqual(self.command('preview'), 'hidden')
        self.assertEqual(self.command('resume'), 'reconcile')
        fresh = json.loads(self.command('status'))
        self.assertTrue(fresh['connected'] and fresh['tabs'])
        self.assertEqual(fresh['phase'], 'paused')
        self.assertEqual(self.step(data), 'stale')
        self.assertEqual(self.ctl.receive('42', 'resume', {'revision': lost['revision']}), 'stale')
        self.assertFalse(self.seen)
        self.assertEqual(self.command('resume'), 'resumed')

    def test_binding_lost_at_surface_probe_cannot_return_writer(self):
        self.take()

        def drift(_target):
            self.relay.check_device.side_effect = RuntimeError('location changed')

        with patch.object(self.task.engine.surface, 'check', side_effect=drift):
            self.assertEqual(self.command('resume'), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')
        self.assertTrue(self.ctl.reading)
        self.assertEqual(self.command('stop'), 'stopped')

    def test_final_binding_change_does_not_record_or_dispatch_a_view(self):
        self.take()
        data = self.offer()
        self.relay.check_device.side_effect = RuntimeError('profile unavailable')
        self.assertEqual(self.step(data), 'reconcile')
        self.assertEqual(self.step(data), 'stale')
        self.assertFalse(self.seen)
        self.assertFalse(self.task._handoff.views)
        self.assertFalse(self.task._handoff.visits)
        self.assertEqual(self.task.phase, 'paused')

    def test_dispatch_rechecks_receipt_and_dialog(self):
        self.take()
        self.before = lambda: setattr(self, 'now', 3)
        self.assertEqual(self.step(self.offer()), 'reconcile')
        self.before = lambda: self.relay.dialog_sessions.add('active')
        self.assertEqual(self.step(self.offer()), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')
        self.assertFalse(self.seen)

    def stalled(self, interrupt, expected):
        self.take()
        data = self.offer()
        arrived, release = Event(), Event()

        def delay():
            arrived.set()
            self.assertTrue(release.wait(3))

        self.before = delay
        with ThreadPoolExecutor(max_workers=1) as pool:
            action = pool.submit(self.step, data)
            try:
                self.assertTrue(arrived.wait(2))
                self.assertEqual(self.command('resume'), 'unavailable')
                self.assertEqual(self.command('select', slot=2), 'unavailable')
                self.assertEqual(self.command('preview'), 'hidden')
                self.assertEqual(self.step(data), 'stale')
                self.assertEqual(interrupt(), expected)
            finally:
                release.set()
            self.assertEqual(action.result(3), 'reconcile')
        self.assertFalse(self.seen)
        self.assertFalse(self.panel.moving)
        self.assertFalse(self.task._viewer.locked())

    def test_passive_frame_cannot_prevent_handback_or_publish_an_old_offer(self):
        self.take()
        previous = self.offer()
        entered, release = Event(), Event()

        def slow(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(3))
            return self.observe(*args, **kwargs)

        with (
            patch('original_engine.reading._observe', side_effect=slow),
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            preview = pool.submit(self.command, 'preview')
            try:
                self.assertTrue(entered.wait(2))
                self.assertTrue(self.task._viewer.locked())
                self.assertFalse(self.panel.moving)
                self.assertEqual(self.command('resume'), 'resumed')
                self.assertFalse(preview.done())
                self.assertEqual(self.step(previous), 'stale')
            finally:
                release.set()
            self.assertEqual(preview.result(2), 'hidden')
        self.assertIsNone(self.ctl.offer)
        self.assertFalse(self.seen)
        self.assertFalse(self.task._viewer.locked())

    def test_replacement_panel_does_not_lose_the_inflight_manual_step(self):
        def replace():
            self.panel.close()
            self.panel = Panel(self.task, '42', revoke=Mock())
            self.ctl = self.panel.bind(102, 102)
            self.assertTrue(self.panel.moving)
            self.assertEqual(self.command('takeover'), 'unavailable')
            return self.command('resume')

        self.stalled(replace, 'unavailable')
        self.assertEqual(self.command('resume'), 'resumed')
        self.assertFalse(self.seen)

    def test_stop_wins_before_queued_dispatch(self):
        self.stalled(lambda: self.command('stop'), 'stopped')
        self.assertTrue(self.task.engine.aborted.is_set())
        self.assertEqual(self.task.phase, 'stopped')

    def test_release_invalidates_pending_step(self):
        self.stalled(lambda: self.ctl.receive('42', 'cancel'), 'closed')
        self.assertEqual(self.task.phase, 'paused')
        new = self.panel.bind(102, 102)
        self.assertFalse(new.reading)
        self.assertIsNone(new.offer)


if __name__ == '__main__':
    unittest.main()
