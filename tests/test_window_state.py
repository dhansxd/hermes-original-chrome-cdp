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

    def test_early_timer_failures_leave_window_available(self):
        self.book.checkpoint(self.relay, keep=True, release=True)
        with self.book.transaction() as rows:
            rows['first']['deadline'] = 2000
        with (patch('original_engine.windows.time.time', return_value=1000),
              patch('original_engine.windows.time.sleep'),
              patch('original_engine.windows.subprocess.run', side_effect=OSError)):
            self.book.watch_deadline(['timer'], 'first', 7, [22, 10])
        row = self.book.lookup('first')[1]
        self.assertEqual((row['deadline'], row['progress']), (None, 'countdown_unconfirmed'))

    def test_retire_only_dead_scheduled_writer(self):
        from original_engine.window_wire import retire_job

        with self.book.transaction() as rows:
            row = rows['first']
        with patch('original_engine.windows._active', return_value=False):
            self.assertFalse(retire_job(self.book.root, row))
            with self.book.transaction() as rows:
                rows['first']['scheduled'] = True
                row = rows['first']
            self.assertFalse(retire_job(self.book.root, dict(row, writer='old')))
            self.assertTrue(retire_job(self.book.root, row))
        with self.book.transaction() as rows:
            self.assertNotIn('first', rows)

    def test_interrupted_title_is_not_disclosed_by_inventory(self):
        self.relay.public_title = ('agent', None)
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        self.wire.call.return_value = dict(targetInfos=[
            dict(type='page', targetId='agent', browserContextId='ctx', title='Private marker')])
        with (patch('relay.startup.endpoint_identity', return_value=self.relay.identity),
              patch('relay.consent_guard')):
            self.assertNotIn('title', self.book.inventory(self.book.root, current=self.relay)[0])

    def test_live_tabs_exclude_borrowed_and_manual_tabs_and_lost_leases(self):
        self.relay.manual_window = False
        self.relay.borrowed_pages = {'manual'}
        self.relay.owned_pages.add('manual')
        self.assertEqual(self.book.live_tabs(self.relay), ('agent',))
        self.relay.manual_window = True
        self.assertEqual(self.book.live_tabs(self.relay), ())
        self.relay.manual_window = False
        self.relay.window_key = ('first', 'other')
        self.assertEqual(self.book.live_tabs(self.relay), ())

    def test_resume_only_same_interrupted_conversation_after_owner_exit(self):
        self.book.checkpoint(self.relay, progress='inspect')
        self.book.mark(self.relay, 'pending')
        self.assertEqual(self.book.interrupted('session', 'chat'), [])
        with patch('original_engine.windows._active', return_value=False):
            self.assertEqual(self.book.interrupted('session', 'chat'), [('first','inspect',True)])
            self.assertEqual(self.book.interrupted('new', 'chat'), [])
            self.assertIsNone(self.book.lookup('first', owner=('task', 'other', 'chat'))[0])
            self.assertIsNone(self.book.lookup('first')[0])
            self.assertEqual(self.book.lookup('first', owner=('task','session','chat'))[0], 'first')
            self.book.mark(self.relay, 'private')
            self.assertEqual(self.book.interrupted('session', 'chat'), [])
            self.assertIsNone(self.book.lookup('first', owner=self.owner)[0])

    def test_gateway_wakes_only_after_writer_loss_and_only_once(self):
        self.book.discard(self.relay)
        self.book.claim(self.relay, 'first', self.owner, 'reading', recover=True)
        self.book.checkpoint(self.relay, progress='inspect')
        schedule = Mock(side_effect=[False, True])
        self.assertFalse(self.book.request_recovery(schedule))
        schedule.assert_not_called()
        with patch('original_engine.windows._active', return_value=False):
            self.assertTrue(self.book.request_recovery(schedule))
            self.assertFalse(self.book.request_recovery(schedule))
            self.assertFalse(self.book.request_recovery(schedule))
            self.assertEqual(schedule.call_count, 2)
            schedule.assert_called_with('session', 'chat')
            self.assertEqual(self.book.interrupted('session', 'chat'), [('first', 'inspect', False)])
            self.assertIsNone(self.book.lookup('first', owner=('other', 'user', 'chat'))[0])

    def test_gateway_never_schedules_parked_private_manual_or_expired_work(self):
        schedule = Mock()
        for case in ('parked', 'private', 'manual', 'expired', 'unbound'):
            with self.subTest(case=case):
                with self.book.transaction() as rows:
                    rows.clear()
                self.book.claim(self.relay, 'first', self.owner, 'reading',
                                recover=case != 'unbound', manual=case == 'manual')
                self.book.checkpoint(self.relay, progress='inspect', release=True, keep=True,
                                     interrupted=case != 'parked')
                if case in ('private', 'expired'):
                    with self.book.transaction() as rows:
                        if case == 'private':
                            rows['first']['operation'] = 'private'
                        else:
                            rows['first']['deadline'] = 1
                self.assertFalse(self.book.request_recovery(schedule))
                schedule.assert_not_called()

    def test_unload_without_keep_is_not_park_cancel_or_completion(self):
        self.book.checkpoint(self.relay, progress='act', release=True, interrupted=True)
        self.assertEqual(self.book.interrupted('session','chat'), [('first','act',False)])
        self.assertIsNone(self.book.lookup('first')[0])
        _, row = self.book.lookup('first', owner=self.owner)
        self.book.claim(self.relay, 'first', self.owner, 'reading', expected=row)
        self.book.discard(self.relay)
        self.assertFalse(self.book.interrupted('session', 'chat'))

    def test_resumed_keep_is_not_idle_if_writer_exits_during_work(self):
        self.book.checkpoint(self.relay, keep=True, release=True, progress='open')
        _, saved = self.book.lookup('first')
        owner = ('second', 'new', 'chat')
        self.book.claim(self.relay, 'first', owner, 'continue', expected=saved)
        self.book.mark(self.relay, 'pending')
        with patch('original_engine.windows._active', return_value=False):
            self.assertIsNone(self.book.lookup('first')[0])
            self.assertIsNone(self.book.lookup('first', owner=self.owner)[0])
            self.assertEqual(self.book.lookup('first', owner=owner)[0], 'first')
            self.assertEqual(self.book.interrupted('new', 'chat'), [('first', 'open', True)])
        self.book.checkpoint(self.relay, release=True, interrupted=True)
        self.assertIsNone(self.book.lookup('first', owner=self.owner)[0])
        self.assertEqual(self.book.lookup('first', owner=owner)[0], 'first')

    def _detach_after_switching_tabs(self, interrupted):
        import relay

        session = relay.ChromeSession(self.book.root, 'Default')
        self.addCleanup(session.close)
        session.detach_only = True
        session.interrupted_on_close = interrupted
        session.release_on_close = not interrupted
        session.window_key = self.relay.window_key
        session.ledger = self.book
        session.kept_target = 'agent'
        session.owned_pages.update(('agent', 'latest'))
        session.owned.update(session.owned_pages)
        self.relay.owned_pages.update(session.owned_pages)
        self.wire.call.return_value = dict(windowId=7, bounds={'windowState': 'normal'})
        self.book.checkpoint(self.relay, target='agent', keep=True)
        self.book.checkpoint(self.relay, target='latest', progress='inspect')
        if interrupted:
            self.book.mark(self.relay, 'pending')
        self.assertTrue(session.close())
        _, saved = self.book.lookup('first', owner=self.owner)
        return saved

    def test_unload_preserves_latest_checkpoint_not_old_keep_target(self):
        saved = self._detach_after_switching_tabs(True)
        self.assertEqual(saved['target'], 'latest')
        self.assertEqual(saved['tabs'], ['agent', 'latest'])
        self.assertEqual(self.book.interrupted('session', 'chat'), [('first', 'inspect', True)])

    def test_ordinary_park_respects_explicit_keep_target(self):
        saved = self._detach_after_switching_tabs(False)
        self.assertEqual(saved['target'], 'agent')
        self.assertEqual(saved['tabs'], ['agent', 'latest'])
        self.assertFalse(self.book.interrupted('session', 'chat'))

    def test_restart_hook_only_offers_matching_session_and_known_progress(self):
        from plugin import ChromeProvider

        provider = ChromeProvider()
        self.addCleanup(provider.unload)
        provider.windows = self.book
        name = 'hc-' + '1' * 20 + '-' + '2' * 20
        self.book.checkpoint(self.relay, progress='inspect', interrupted=True, release=True)
        with self.book.transaction() as rows:
            rows[name] = rows.pop('first')
        env = {'HERMES_SESSION_ID':'session','HERMES_SESSION_KEY':'chat'}
        with patch('gateway.session_context.get_session_env', side_effect=env.get):
            self.assertIn(name, provider.recovery_context(session_id='session')['context'])
            self.assertIsNone(provider.recovery_context(session_id='another'))
            self.assertIsNone(provider.recovery_context(session_id='session', parent_session_id='parent'))
            env['HERMES_SESSION_KEY'] = 'different'
            self.assertIsNone(provider.recovery_context(session_id='session'))
        self.wire.call.assert_called_once()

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

    def test_reconnect_reserves_before_probe_and_restores_owner_on_failure(self):
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        _, saved = self.book.lookup('first')
        self.relay.window_request = ('first', ('new','other','chat'), 'other')
        self.relay.window_key = None
        with self.assertRaisesRegex(RuntimeError, 'probe_failed'):
            with self.book.reattach(self.relay, saved):
                self.assertTrue(self.relay.window_key)
                self.assertIsNone(self.book.lookup('first')[0])
                raise RuntimeError('probe_failed')
        self.assertIsNone(self.relay.window_key)
        self.assertEqual(self.book.lookup('first')[1], saved)
        with self.book.reattach(self.relay, saved):
            self.assertIsNone(self.book.lookup('first')[0])
        with self.assertRaises(RuntimeError):
            with self.book.reattach(self.relay, saved):
                self.fail('another agent probed a claimed window')

    def test_resume_binds_origins_and_explicit_open_replaces_the_old_address(self):
        from original_engine.task import Identity, Task

        urls = {'agent': 'https://example.org/', 'other': 'https://example.net/doc'}
        self.relay.owned_pages.update(urls)
        self.book.checkpoint(self.relay, keep=True, release=True, progress='open', navigation=urls)
        self.relay._inventory = Mock(return_value=[
            dict(targetId=t, browserContextId='ctx', url=u) for t, u in urls.items()])
        task = Task(Identity(self.book.root, 'new', 'first', 'local', 'Default'), sys.executable, self.relay)
        task.resume_pages(self.book.lookup('first')[1])
        self.assertEqual(task._origins['other'], 'https://example.net')
        task._link_proofs['other'] = ('old', '')
        task.opened('other', 'https://example.org/new')
        self.assertEqual(task.recovery_addresses()['other'], 'https://example.org/new')
        self.assertEqual(task._origins['other'], 'https://example.org')

    def test_resume_only_remembers_matching_public_navigation_without_saving_url(self):
        from original_engine.task import Identity, Task

        urls = {'agent': 'https://example.org/', 'changed': 'https://example.net/',
                'query': 'https://example.com/?a=1', 'fragment': 'https://example.com/#a'}
        self.relay.owned_pages.update(urls)
        self.book.checkpoint(self.relay, keep=True, release=True, progress='open', navigation=urls)
        _, saved = self.book.lookup('first')
        self.assertEqual(set(saved['navigation']), {'agent', 'changed'})
        self.assertNotIn('example.', str(saved))
        self.relay._inventory = Mock(return_value=[
            dict(targetId=t, browserContextId='ctx', url=u) for t, u in dict(urls, changed=urls['agent']).items()
        ])
        identity = Identity(self.book.root, 'new', 'first', 'local', 'Default')
        for row in (dict(saved, operation='pending'), dict(saved, manual=True), saved):
            task = Task(identity, sys.executable, self.relay)
            task.resume_pages(row)
            self.assertEqual(task.recovery_addresses(), {'agent': urls['agent']} if row == saved else {})

    def test_keep_manual_window_releases_grant_without_closing_or_implicit_resume(self):
        self.book.discard(self.relay)
        self.book.claim(self.relay, 'manual', self.owner, 'reading', manual=True)
        self.book.checkpoint(self.relay, progress='inspect', keep=True)
        with self.book.transaction() as rows:
            self.assertEqual(rows['manual']['writer'], self.relay.window_key[1])
        self.wire.reset_mock()
        self.book.checkpoint(self.relay, release=True, keep=True)
        self.wire.call.assert_not_called()
        self.assertIsNone(self.book.lookup('manual')[0])
        self.assertIsNone(self.book.lookup(owner=self.owner, alias='reading')[0])
        self.book.claim(self.relay, 'explicit', ('new', 'other', 'chat'), 'reading', manual=True)

    def test_dead_manual_grant_and_former_kept_grant_do_not_block_explicit_selection(self):
        self.book.discard(self.relay)
        self.book.claim(self.relay, 'manual', self.owner, 'reading', manual=True)
        with self.book.transaction() as rows:
            rows['manual']['host'][1] -= 1
            rows['old'] = dict(rows['manual'], kept=True, writer=None)
        self.book.claim(self.relay, 'again', self.owner, 'selected', manual=True)
        with self.book.transaction() as rows:
            self.assertEqual(set(rows), {'again'})

    @patch('original_engine.windows.subprocess.Popen')
    def test_detach_keeps_explicit_manual_countdown_but_not_automatic_alias(self, spawn):
        self.book.discard(self.relay)
        self.book.claim(self.relay, 'manual', self.owner, 'reading', manual=True)
        self.book.checkpoint(self.relay, keep=True, progress='inspect')
        end = self.book.change_deadline(*self.relay.window_key, 'set', 90, self.book.root)
        self.book.checkpoint(self.relay, release=True, keep=True)
        self.assertIsNone(self.book.lookup(owner=self.owner, alias='reading')[0])
        self.assertEqual(self.book.lookup('manual')[1]['deadline'], end)
        self.book.change_deadline('manual', None, 'cancel', None, self.book.root)
        self.assertIsNone(self.book.lookup('manual')[0])

    def test_manual_reconnect_validates_window_and_profile_before_probe(self):
        self.book.discard(self.relay)
        self.relay.window_request = ('manual', self.owner, 'requested')
        self.relay.verify_manual_profile = Mock(side_effect=RuntimeError('wrong_profile'))
        for window, message in [(9, 'changed windows'), (7, 'wrong_profile')]:
            with self.assertRaisesRegex(RuntimeError, message):
                with self.book.reattach(self.relay, dict(window=window, manual=True)):
                    self.fail('probe on wrong window')
            with self.book.transaction() as rows:
                self.assertFalse(rows)
        self.relay.verify_manual_profile.assert_called_once()

    def test_expired_window_is_not_lent_out_before_timer_cleanup(self):
        self.book.checkpoint(self.relay, keep=True, release=True)
        with self.book.transaction() as rows:
            rows['first']['deadline'] = 1
        _, saved = self.book.lookup('first')
        with self.assertRaisesRegex(RuntimeError, 'expired'):
            self.book.claim(self.relay, 'first', self.owner, 'reading', expected=saved)
        self.assertEqual(self.book.lookup('first')[1], saved)

    def test_retained_writer_can_distinguish_timer_exit_from_handover(self):
        self.book.checkpoint(self.relay, keep=True)
        self.assertTrue(self.book.retained(self.relay))
        with self.book.transaction() as rows:
            rows['first']['writer'] = 'other'
        with self.assertRaisesRegex(RuntimeError, 'lease changed'):
            self.book.retained(self.relay)
        with self.book.transaction() as rows:
            del rows['first']
        self.assertFalse(self.book.retained(self.relay))

    def test_keep_does_not_release_an_unconfirmed_site_action(self):
        self.relay.kept_target = 'agent'
        self.book.checkpoint(self.relay, keep=True, progress='inspect')
        self.assertTrue(self.book.retained(self.relay, public_checkpoint=True))
        for state in ('pending', 'private'):
            self.book.mark(self.relay, state)
            self.assertFalse(self.book.retained(self.relay, public_checkpoint=True))

    def test_changed_window_never_receives_lease(self):
        self.book.checkpoint(self.relay, keep=True, release=True)
        _, saved = self.book.lookup('first')
        self.wire.call.return_value = dict(windowId=9)
        with self.assertRaises(RuntimeError):
            self.book.claim(self.relay, 'first', self.owner, 'reading', expected=saved)
        self.assertEqual(self.book.lookup('first')[1], saved)

    def test_move_only_a_task_tab_displaced_into_an_active_peer(self):
        from contextlib import nullcontext

        self.relay.owned_pages.add('second')
        self.book.checkpoint(self.relay, progress='inspect')
        with self.book.transaction() as rows:
            rows['other'] = dict(rows['first'], window=8, tabs=['peer'], target='peer', writer='other')
        positions = {'agent': 7, 'second': 9, 'personal': 8}
        self.wire.call.side_effect = lambda method, args: dict(windowId=positions[args['targetId']])
        with patch('original_engine.tab_window.return_tab') as move:
            def check():
                self.book.return_displaced(self.relay, set(positions), nullcontext, lambda: True)

            check()
            move.assert_not_called()
            positions['second'] = 8
            check()
            move.assert_called_once()
            self.assertEqual(move.call_args.args[:4], (self.relay, 'second', 8, 'agent'))
            self.assertTrue(move.call_args.args[4]())
            with self.book.transaction() as rows:
                rows['other'].update(kept=True, writer=None)
            check()
            move.assert_called_once()

    def test_inventory_uses_live_wire_without_second_handshake(self):
        self.relay.closed = self.relay.disconnected = False
        self.wire.call.return_value = dict(targetInfos=[dict(type='page', targetId='agent', browserContextId='ctx')])
        with patch('relay.startup.endpoint_identity', return_value=self.relay.identity), \
             patch('relay.consent_guard'), patch('relay.connect_with_consent') as connect:
            result = self.book.inventory(self.book.root, current=self.relay)
            connect.assert_not_called()
        self.assertEqual([row['state'] for row in result], ['active'])

    def test_inventory_reports_live_display_not_last_checkpoint_or_another_window(self):
        self.wire.call.return_value = dict(windowId=7, bounds={'windowState': 'normal'})
        self.book.checkpoint(self.relay, target='agent', keep=True, release=True, progress='inspect')
        _, parked = self.book.lookup('first')
        pages = dict(targetInfos=[dict(type='page', targetId='agent', browserContextId='ctx')])
        with patch('relay.startup.endpoint_identity', return_value=self.relay.identity), patch('relay.consent_guard'):
            for answer, expected in [(dict(windowId=7, bounds={'windowState': 'minimized'}), 'minimized'),
                                     (dict(windowId=7, bounds={'windowState': 'normal'}), 'normal'),
                                     (dict(windowId=8, bounds={'windowState': 'normal'}), None),
                                     (RuntimeError('target closed'), None)]:
                self.wire.call.side_effect = [pages, answer]
                item, = self.book.inventory(self.book.root, current=self.relay)
                self.assertEqual((item['state'], item.get('display')), ('parked', expected))
                self.wire.call.assert_called_with('Browser.getWindowForTarget', {'targetId': 'agent'})
        self.assertEqual(self.book.lookup('first')[1], parked)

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

    def test_isolated_worker_uses_gateway_packages_without_inheriting_pythonpath(self):
        import subprocess
        from original_engine.window_wire import worker_args

        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / 'worker.py'
            script.write_text('import psutil, sys, websockets.sync.client\n'
                              'assert sys.flags.isolated and sys.argv[1:] == ["cdp"]\n'
                              'assert "/unrelated" not in sys.path\n')
            command = worker_args(script, 'cdp')
            command.insert(1, '-S')  # no site-packages on the isolated interpreter
            subprocess.run(command, env={'PYTHONPATH': '/unrelated'}, check=True)

    def test_local_window_wire_can_queue_a_query_in_both_directions(self):
        import json
        import socket
        import struct
        from original_engine import window_wire
        from original_engine.dom import DOM

        folder = self.enterContext(tempfile.TemporaryDirectory(prefix='ocw-', dir='/tmp'))
        channel = str(Path(folder) / 'cdp')
        wire = window_wire.WindowWire(Mock())
        query = json.dumps(dict(id=1, method='Runtime.evaluate', params=dict(expression=DOM)))
        with window_wire.unix_serve(wire.serve, channel, **window_wire.OPTIONS) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with window_wire.join(channel) as client:
                self.assertTrue(wire.used.wait(2))
                peer, = wire.clients
                for sock in (client.socket, peer.socket):
                    # Both senders may hold their protocol locks before either reader runs.
                    self.assertGreater(sock.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF), len(query))
                    timeout = sock.getsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.calcsize('@ll'))
                    self.assertTrue(any(timeout))
                    self.assertIsNone(sock.gettimeout())  # idle reads must not expire
                received = threading.Event()
                wire.ws.send.side_effect = lambda raw: received.set()
                client.send(query)
                peer.send(query)
                self.assertEqual(client.recv(timeout=2), query)
                self.assertTrue(received.wait(2))
                wire.ws.send.assert_called_once_with(query)

    def test_registered_chrome_socket_routes_replies_with_repeated_local_ids(self):
        import json
        from cdp_peers import RegisteredSocket
        from original_engine.window_wire import WindowWire
        upstream = Mock()
        wire = WindowWire(RegisteredSocket(upstream, None, None))
        owner, inventory = Mock(), Mock()
        wire.clients.update((owner, inventory))
        for client in [owner, inventory]:
            wire.send(client, dict(id=1, method='Target.getTargets'))
        upstream.recv.side_effect = ['{"id":2,"result":{"count":2}}', '{"id":1,"result":{"count":1}}', OSError()]
        wire.read()
        for count, client in enumerate([owner, inventory], 1):
            self.assertEqual(json.loads(client.send.call_args.args[0]), dict(id=1, result=dict(count=count)))
            client.close.assert_called_once_with()
        self.assertFalse(wire.pending)

    def test_committed_compaction_keeps_the_gateway_alias_without_a_hook_session_key(self):
        from gateway.session_context import clear_session_vars, set_session_vars
        from plugin import ChromeProvider

        provider = ChromeProvider()
        self.addCleanup(provider.unload)
        provider.windows = self.book
        self.relay.channel = 'retained'
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        tokens = set_session_vars(session_id='session', session_key='chat')
        try:
            # Main sends the old and new IDs, not session_key, in post_compaction.
            provider.compacted(session_id='next', old_session_id='session', kind='summarize')
        finally:
            clear_session_vars(tokens)
        name, row = self.book.lookup(owner=('next-task', 'next', 'chat'), alias='reading')
        self.assertEqual(name, 'first')
        self.assertEqual((row['target'], row['writer'], row['channel']), ('agent', None, 'retained'))
        self.assertIsNone(self.book.lookup(owner=self.owner, alias='reading')[0])
        self.assertIsNone(self.book.lookup(owner=('other', 'next', 'different'), alias='reading')[0])
        self.wire.call.assert_called_once()

    def test_park_relinquishes_writer_not_wire_and_disconnect_is_explicit(self):
        self.relay.channel = 'retained'
        self.book.discard(self.relay)
        self.book.claim(self.relay, 'first', self.owner, 'reading')
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        self.book.rotate('session', 'next', 'chat')
        self.assertIsNone(self.book.lookup(owner=self.owner, alias='reading')[0])
        key, row = self.book.lookup(owner=('t', 'next', 'chat'), alias='reading')
        self.assertEqual((key, row['writer'], row['channel']), ('first', None, 'retained'))
        self.wire.call.return_value = dict(targetInfos=[
            dict(type='page', targetId='agent', browserContextId='ctx', title='Editor')])
        with patch('relay.startup.endpoint_identity', return_value=self.relay.identity), \
             patch('relay.consent_guard'), patch('relay.connect_with_consent') as connect, \
             patch('original_engine.window_wire.available', side_effect=bool), \
             patch('original_engine.window_wire.join') as join, patch('relay.Connection', return_value=self.wire):
            self.assertEqual(self.book.inventory(self.book.root)[0]['title'], 'Editor')
            self.assertEqual(self.book.disconnect('first'), 'retained')
            self.assertEqual(self.book.inventory(self.book.root)[0]['state'], 'disconnected')
            connect.assert_not_called()
            join.assert_called_once_with('retained')

    def test_worker_recovery_requires_the_same_live_window_lease(self):
        from original_engine.window_wire import can_restart
        self.relay.channel = 'retained'
        self.book.checkpoint(self.relay, keep=True, progress='inspect')

        def eligible():
            return can_restart(self.book.root, self.relay.identity, 'retained')

        self.assertTrue(eligible())
        self.assertFalse(can_restart(self.book.root, dict(self.relay.identity, started=11), 'retained'))
        self.assertFalse(can_restart(self.book.root, self.relay.identity, 'replaced'))
        self.book.checkpoint(self.relay, release=True)
        self.assertTrue(eligible())
        self.book.disconnect('first')
        self.assertFalse(eligible())

    def test_dead_socket_claimed_by_active_relay_cannot_be_restarted_twice(self):
        import socket
        from original_engine import window_wire
        with tempfile.TemporaryDirectory(prefix='ocw-', dir='/tmp') as directory:
            channel = str(Path(directory) / 'cdp')
            with socket.socket(socket.AF_UNIX) as dead:
                dead.bind(channel)
            self.assertTrue(window_wire.available(channel))
            self.assertIsNone(window_wire.join_existing(channel))
            self.assertFalse(window_wire.available(channel))

    def test_worker_recovery_stops_for_manual_or_expired_windows(self):
        from original_engine.window_wire import can_restart
        self.relay.channel = 'old'
        self.book.checkpoint(self.relay, keep=True, progress='inspect', release=True)
        for changes in (dict(deadline=1), dict(deadline=None, disconnected=True),
                        dict(disconnected=False, manual=True)):
            with self.book.transaction() as rows:
                rows['first'].update(changes)
            self.assertFalse(can_restart(self.book.root, self.relay.identity, 'old'))

    def test_recovered_channel_survives_release_but_not_a_requested_disconnect(self):
        self.relay.channel = 'new-wire'
        self.book.checkpoint(self.relay, keep=True, progress='inspect', release=True)
        _, parked = self.book.lookup('first')
        self.assertEqual(parked.get('channel'), 'new-wire')
        self.book.claim(self.relay, 'first', self.owner, 'reading', expected=parked)
        self.assertEqual(self.book.disconnect(*self.relay.window_key), 'new-wire')
        self.book.checkpoint(self.relay, release=True)
        _, row = self.book.lookup('first')
        self.assertTrue(row['disconnected'])
        self.assertNotIn('channel', row)

    def test_late_teardown_after_deadline_never_revives_a_window_or_releases_a_peer(self):
        self.relay.kept_target = 'agent'
        self.book.checkpoint(self.relay, keep=True, progress='inspect')
        with self.book.transaction() as rows:
            peer = dict(rows['first'], writer='other')
            rows['first']['deadline'] = 1
        self.book.remaining('first', 7, [22, 10], lambda row: None)
        self.relay.closed = True
        self.book.checkpoint(self.relay, release=True, keep=True)
        with self.book.transaction() as rows:
            self.assertNotIn('first', rows)
            rows['first'] = peer
        with self.assertRaisesRegex(RuntimeError, 'lease changed'):
            self.book.checkpoint(self.relay, release=True, keep=True)

    def test_timer_handles_only_confirmed_beforeunload_in_expiring_window(self):
        tabs = {'draft': 7, 'peer': 9}
        def cdp(method, params=None, sid=None, **kwargs):
            if method == 'Target.getTargets':
                return dict(targetInfos=[dict(targetId=t, type='page') for t in tabs])
            if method == 'Browser.getWindowForTarget':
                return dict(windowId=tabs[params['targetId']])
            if method == 'Target.attachToTarget':
                self.assertEqual(params['targetId'], 'draft')
                return dict(sessionId='watch')
            if method == 'Target.closeTarget':
                for session, kind in [('foreign', 'beforeunload'), ('watch', 'beforeunload')]:
                    self.wire.on_event(dict(method='Page.javascriptDialogOpening',
                                            sessionId=session, params=dict(type=kind)))
            elif method == 'Page.handleJavaScriptDialog':
                self.assertEqual((sid, params), ('watch', {'accept': True}))
                del tabs['draft']
            else:
                self.assertEqual(method, 'Page.enable')
        self.wire.call.side_effect = cdp
        close_physical(self.wire, 7, countdown=True)
        self.assertEqual(tabs, {'peer': 9})

    def test_timer_does_not_wait_for_a_blocked_reply_before_confirming_exit(self):
        for blocked in ('Page.enable', 'Target.closeTarget'):
            with self.subTest(blocked=blocked):
                tabs = ['draft']
                sent = []
                def cdp(method, params=None, sid=None, **kwargs):
                    if method == 'Target.getTargets':
                        return dict(targetInfos=[dict(targetId=t, type='page') for t in tabs])
                    if method == 'Browser.getWindowForTarget':
                        self.assertIn(params['targetId'], tabs)
                        return dict(windowId=7)
                    if method == 'Target.attachToTarget':
                        return dict(sessionId='watch')
                    sent.append(method)
                    if method == blocked:
                        self.wire.on_event(dict(method='Page.javascriptDialogOpening', sessionId='watch',
                                                params=dict(type='beforeunload')))
                        raise TimeoutError('The renderer cannot reply until the sheet closes.')
                    if method == 'Page.handleJavaScriptDialog':
                        self.assertEqual((sid, params), ('watch', {'accept': True}))
                        tabs.remove('draft')

                self.wire.call.side_effect = cdp
                close_physical(self.wire, 7, countdown=True)
                self.assertFalse(tabs)
                self.assertEqual(sent.count('Target.closeTarget'), int(blocked == 'Target.closeTarget'))
                self.assertEqual(sent.count('Page.handleJavaScriptDialog'), 1)

    def test_timer_timeout_without_exit_evidence_neither_accepts_nor_repeats(self):
        def cdp(method, params=None, sid=None, **kwargs):
            if method == 'Target.getTargets':
                return dict(targetInfos=[dict(targetId='draft', type='page')])
            if method == 'Browser.getWindowForTarget':
                return dict(windowId=7)
            if method == 'Target.attachToTarget':
                return dict(sessionId='watch')
            if method == 'Page.enable':
                self.wire.on_event(dict(method='Page.javascriptDialogOpening', sessionId='watch',
                                        params=dict(type='confirm')))
            elif method == 'Target.closeTarget':
                raise TimeoutError
            else:
                self.fail(method)

        self.wire.call.side_effect = cdp
        with patch('original_engine.windows.time.monotonic', side_effect=[1, 7]), \
             self.assertRaisesRegex(RuntimeError, 'closure is not confirmed'):
            close_physical(self.wire, 7, countdown=True)
        calls = [call.args[0] for call in self.wire.call.call_args_list]
        self.assertEqual(calls.count('Target.closeTarget'), 1)
        self.assertNotIn('Page.handleJavaScriptDialog', calls)

    def test_resume_moved_tab_does_not_transfer_the_timer(self):
        self.relay.owned_pages.add('anchor')
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        _, old = self.book.lookup('first')
        self.wire.call.side_effect = lambda _, p: dict(windowId=7 if p['targetId']=='anchor' else 11)
        self.book.claim(self.relay, 'first', self.owner, 'reading', expected=old)
        self.assertEqual(self.relay.main_window, 7)

    def test_windowless_inventory_retires_only_idle_public_windows_without_connecting(self):
        self.book.checkpoint(self.relay, keep=True, progress='inspect', release=True)
        with self.book.transaction() as rows:
            rows['working'] = dict(rows['first'], writer='busy', window=8)
            rows['interrupted'] = dict(rows['first'], interrupted=True, window=9)
            rows['pending'] = dict(rows['first'], operation='pending', window=10)
            rows['other'] = dict(rows['first'], chrome=[23, 11])
        with patch('original_engine.windows.sys.platform', 'darwin'), patch('relay.consent_guard'), \
             patch('relay.startup.endpoint_identity', return_value=self.relay.identity), \
             patch('relay.startup.process_alive', return_value=True), \
             patch('original_engine.windows._windowless', return_value=True), \
             patch('relay.connect_with_consent') as connect:
            self.assertEqual(self.book.inventory(self.book.root), [])
            self.assertEqual(self.book.inventory(self.book.root, manual=True), [])
            connect.assert_not_called()
        with self.book.transaction() as rows:
            self.assertEqual(set(rows), {'working', 'interrupted', 'pending', 'other'})

    def test_changed_or_unreadable_window_inventory_never_retires_on_http_error(self):
        self.book.checkpoint(self.relay, keep=True, progress='inspect', release=True)
        with patch('original_engine.windows.sys.platform', 'darwin'), patch('relay.consent_guard'), \
             patch('relay.startup.endpoint_identity', return_value=dict(self.relay.identity, endpoint='ws://unit')), \
             patch('relay.startup.process_alive', return_value=True), \
             patch('original_engine.windows._windowless', side_effect=[True, False]), \
             patch('relay.connect_with_consent', side_effect=RuntimeError('HTTP 403')) as connect:
            with self.assertRaisesRegex(RuntimeError, 'HTTP 403'):
                self.book.inventory(self.book.root)
            connect.assert_called_once()
        self.assertIsNotNone(self.book.lookup('first')[1])

    def test_minimized_inventory_does_not_restore_or_claim_until_reconnecting(self):
        self.wire.call.return_value = dict(windowId=7, bounds=dict(windowState='normal'))
        with patch('original_engine.windows._bind_window', return_value='native-7'):
            self.book.checkpoint(self.relay, target='agent', keep=True, progress='inspect', release=True)
        _, saved = self.book.lookup('first')
        self.assertEqual(saved['ax_key'], 'native-7')
        with self.book.transaction() as rows:
            rows['other'] = dict(saved, window=8, ax_key='different')
        with patch('relay.consent_guard'), patch('relay.connect_with_consent') as connect, \
             patch('relay.startup.endpoint_identity', return_value=self.relay.identity), \
             patch('original_engine.windows._windowless', return_value=False), \
             patch('original_engine.windows._minimized_windows', return_value={'native-7'}) as scan:
            item, = self.book.inventory(self.book.root)
            self.assertEqual((item['session'], item['state'], item['target']), ('first', 'parked', 'agent'))
            self.assertEqual(item.get('display'), 'minimized')
            connect.assert_not_called()
            scan.assert_called_once_with(self.relay.identity)
            self.assertEqual(self.book.lookup('first')[1], saved)
            self.book.prepare_reconnect(self.relay.identity, saved)
            scan.assert_called_with(self.relay.identity, restore='native-7')

    def test_reconnect_never_restores_manual_private_busy_expired_or_replaced_window(self):
        self.book.checkpoint(self.relay, keep=True, progress='inspect', release=True)
        _, old = self.book.lookup('first')
        saved = dict(old, ax_key='native-7')
        with patch('original_engine.windows._minimized_windows') as scan:
            for change in [dict(manual=True, deadline=10**12), dict(operation='private'),
                           dict(writer='other'), dict(deadline=1), dict(chrome=[22,11])]:
                row = dict(saved, **change)
                with self.book.transaction() as rows:
                    rows['first'] = row
                self.book.prepare_reconnect(self.relay.identity, row)
                self.book.prepare_reconnect(self.relay.identity, saved)
            scan.assert_not_called()

    def test_native_binding_requires_unique_geometry_and_two_matching_window_handles(self):
        from original_engine.windows import _bind_window, _minimized_windows
        ax = Mock()
        ax.attr.side_effect = lambda w, key: w+100 if key == 'AXMinimizeButton' else (w in minimized)
        ax.geometry.return_value = (5, 10, 800, 600)
        ax.cf.CFHash.side_effect = int
        ax.cf.CFEqual.side_effect = lambda a,b: a == b
        ax.string.side_effect = str
        identity = dict(self.relay.identity, endpoint='ws://unit')
        bounds = dict(left=5, top=10, width=800, height=600)
        minimized = {7}
        with patch('original_engine.windows.sys.platform', 'darwin'), \
             patch('original_engine.windows._chrome_ax') as reader, patch('ctypes.c_void_p') as ptr:
            ptr.in_dll.side_effect = lambda lib, name: name == 'kCFBooleanTrue'
            reader.return_value.__enter__.return_value = (ax, [7])
            key = _bind_window(identity, bounds)
            self.assertTrue(key)
            reader.return_value.__enter__.return_value = (ax, [7,8])
            self.assertIsNone(_bind_window(identity, bounds))
            write = ax.ax.AXUIElementSetAttributeValue
            self.assertFalse(_minimized_windows(identity, restore=key))
            minimized.add(8)
            self.assertIn(key, _minimized_windows(identity))
            _minimized_windows(identity, restore='different')
            write.assert_not_called()
            write.side_effect = lambda w, *_: minimized.discard(w)
            _minimized_windows(identity, restore=key)
            write.assert_called_once_with(7, 'AXMinimized', False)
            self.assertEqual(minimized, {8})

    def test_missing_ax_or_minimized_window_is_not_an_empty_inventory(self):
        from original_engine.windows import _windowless
        from consent import ConsentError

        with patch('consent.AX') as factory:
            ax = factory.return_value
            ax.attr.return_value = None
            self.assertFalse(_windowless(22))
            ax.attr.return_value = 1
            ax.cf.CFArrayGetCount.return_value = 1
            for role in ('AXStandardWindow', '', 'AXUnknown'):
                ax.text.return_value = role
                self.assertFalse(_windowless(22))
            ax.text.return_value = 'AXDialog'
            self.assertTrue(_windowless(22))
            ax.attr.side_effect = ConsentError('consent_ax_read:-25204')
            self.assertFalse(_windowless(22))

    def test_only_dedicated_profile_picker_is_windowless(self):
        from original_engine.windows import _windowless

        with patch('consent.AX') as factory:
            ax = factory.return_value
            roots = ['picker']
            roles = {'picker': 'AXWindow', 'content': 'AXGroup', 'scroll': 'AXScrollArea',
                     'page': 'AXWebArea', 'tabs': 'AXTabGroup', 'browser': 'AXWindow'}
            tree = {'picker': ['content'], 'content': ['scroll'], 'scroll': ['page']}
            ax.cf.CFArrayGetCount.side_effect = len
            ax.cf.CFArrayGetValueAtIndex.side_effect = lambda items, index: items[index]
            ax.text.side_effect = lambda node, key: 'AXStandardWindow' if key == 'AXSubrole' else roles[node]
            ax.children.side_effect = tree.__getitem__
            docs = {'picker': '', 'browser': 'https://example.org/'}
            ax.attr.side_effect = lambda node, key: {'AXWindows': roots, 'AXDocument': docs.get(node),
                                                     'AXURL': 8}.get(key)
            ax.string.side_effect = str
            ax.cf.CFEqual.side_effect = lambda a, b: a == b
            ax.cf.CFGetTypeID.return_value = ax.cf.CFURLGetTypeID.return_value = 3
            ax.cf.CFURLGetString.return_value = 'chrome://profile-picker/'
            self.assertTrue(_windowless(22))
            roots.append('browser')
            self.assertFalse(_windowless(22))
            roots.pop()
            tree['content'].append('tabs')
            self.assertFalse(_windowless(22))
            tree['content'].pop()
            ax.cf.CFURLGetString.return_value = 'chrome://profile-picker.invalid/'
            self.assertFalse(_windowless(22))
            ax.cf.CFURLGetString.return_value = 'chrome://profile-picker/'
            ax.cf.CFGetTypeID.return_value = 4
            self.assertFalse(_windowless(22))

    def test_idle_inventory_reports_survivors_without_selecting_another_tab(self):
        self.relay.owned_pages.update(('remaining', 'moved', 'different-profile'))
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        _, before = self.book.lookup('first')
        pages = [dict(type='page', targetId=t, browserContextId='other' if t=='different-profile' else 'ctx')
                 for t in ('remaining', 'moved', 'different-profile', 'personal')]

        def live(method, params=None):
            if method == 'Target.getTargets':
                return dict(targetInfos=pages)
            self.assertEqual(method, 'Browser.getWindowForTarget')
            self.assertIn(params['targetId'], ('remaining', 'moved'))
            return dict(windowId=7 if params['targetId']=='remaining' else 8)

        self.wire.call.side_effect = live
        with patch('relay.startup.endpoint_identity', return_value=self.relay.identity), patch('relay.consent_guard'):
            item, = self.book.inventory(self.book.root, current=self.relay)
            self.assertEqual((item['window'], item['state'], item['target'], item['targets']),
                             (7, 'parked', None, ['remaining']))
            self.assertEqual(self.book.lookup('first')[1], before)
            for fields in (dict(writer='live'), dict(operation='pending'), dict(operation='private'),
                           dict(interrupted=True), dict(manual=True)):
                with self.book.transaction() as rows:
                    rows['first'] = dict(before, **fields)
                self.assertFalse(self.book.inventory(self.book.root, current=self.relay))

    def test_closed_selection_does_not_hide_an_owned_popup_in_its_original_window(self):
        self.relay.owned_pages.update(('popup', 'moved'))
        self.relay.children = {'popup': 'agent', 'moved': 'agent'}
        self.wire.call.return_value = dict(windowId=8)
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        pages = [dict(type='page', targetId=t, browserContextId='ctx') for t in ('popup', 'moved', 'manual')]

        def live(method, params=None):
            if method == 'Target.getTargets':
                return dict(targetInfos=pages)
            return dict(windowId=9 if params['targetId'] == 'moved' else 8)

        self.wire.call.side_effect = live
        with patch('relay.startup.endpoint_identity', return_value=self.relay.identity), patch('relay.consent_guard'):
            item, = self.book.inventory(self.book.root, current=self.relay)
        self.assertEqual((item['window'], item['target'], item['targets']), (7, None, ['popup']))
        self.assertEqual(self.book.lookup('first')[1]['target'], 'agent')

    def test_only_requested_surviving_tab_can_replace_a_closed_idle_selection(self):
        import relay

        self.relay.owned_pages.add('remaining')
        self.book.checkpoint(self.relay, keep=True, release=True, progress='inspect')
        _, saved = self.book.lookup('first')
        session = self.relay
        session.window_key = None
        session.owned_pages.clear()
        session.owned = set()
        session.ledger = self.book
        session.window_request = ('first', ('next', 'new', 'chat'), 'reading')
        session.start_lock = threading.Lock()
        session.data = self.book.root
        session._identity = Mock(return_value=dict(session.identity, endpoint='ws://unit'))
        session._connect_mac = Mock()
        session._event = Mock()
        pages = [dict(type='page', targetId=t, browserContextId='ctx') for t in ('remaining', 'personal')]
        self.wire.call.side_effect = lambda method, *args: (
            dict(targetInfos=pages) if method=='Target.getTargets' else dict(windowId=7))
        with patch('relay.consent_guard'), patch('relay.Connection', return_value=self.wire):
            for choice in (None, 'personal', 'agent'):
                with self.assertRaisesRegex(relay.RetainedTargetLost, 'no longer open'):
                    relay.ChromeSession.reconnect(session, saved, selected=choice)
            relay.ChromeSession.reconnect(session, saved, selected='remaining')
            self.assertEqual(session.owned_pages, {'remaining'})
            self.assertEqual(session.kept_target, 'remaining')
            self.assertEqual(saved['target'], 'agent')
            with self.book.reattach(session, saved):
                self.assertIsNone(self.book.lookup('first')[0])
            self.book.checkpoint(session, release=True, progress='inspect')
            self.assertEqual(self.book.lookup('first')[1]['target'], 'remaining')

    def test_close_of_idle_session_uses_only_survivors_in_the_saved_window(self):
        import relay

        session = self.relay
        session.owned_pages.update(('survivor', 'moved', 'foreign'))
        self.book.checkpoint(session, keep=True, release=True, progress='inspect')
        _, saved = self.book.lookup('first')
        session.window_key = None
        session.owned_pages.clear()
        session.owned = set()
        session.ledger = self.book
        session.start_lock = threading.Lock()
        session.data = self.book.root
        session._identity = Mock(return_value=dict(session.identity, endpoint='ws://unit'))
        session._connect_mac = Mock()
        session._event = Mock()
        locations = {'survivor': 7, 'personal': 7, 'moved': 8, 'foreign': 7}

        def live(method, params=None):
            if method == 'Target.getTargets':
                return dict(targetInfos=[dict(type='page', targetId=t,
                            browserContextId='peer' if t == 'foreign' else 'ctx') for t in locations])
            if method == 'Browser.getWindowForTarget':
                return dict(windowId=locations[params['targetId']])
            self.assertEqual(method, 'Target.setDiscoverTargets')

        self.wire.call.side_effect = live
        with patch('relay.consent_guard'), patch('relay.Connection', return_value=self.wire):
            for fields in (dict(manual=True), dict(operation='pending'), dict(interrupted=True)):
                with self.assertRaisesRegex(RuntimeError, 'no longer open'):
                    relay.ChromeSession.reconnect(session, dict(saved, **fields), closing=True)
            relay.ChromeSession.reconnect(session, saved, closing=True)
            self.assertEqual(session.owned_pages, {'survivor'})
            self.assertEqual(session.kept_target, 'survivor')
            self.assertTrue(session.detach_only)
            self.book.claim(session, 'first', ('next', 'new', 'chat'), 'reading', expected=saved)
            self.assertEqual(session.main_window, 7)

    def test_manual_tab_in_agent_window_needs_an_explicit_grant_from_its_writer(self):
        import plugin
        from contextlib import contextmanager, nullcontext
        from original_engine.task import Identity, Task

        session = self.relay
        session.owned = {'agent'}
        session.borrowed_pages = set()
        session.private_phase = session.private_residue = False
        session.main_window = 7
        session.manual_window = False
        session.ledger = self.book
        p = plugin.ChromeProvider(data=self.book.root)
        p.windows = self.book
        p.owners['first'] = self.owner
        p.profile_choices['first'] = plugin.SessionProfile(
            self.owner, profile=plugin.ChromeProfile('Default', 'Lab', (1, 2, 3)),
            browser_name='first', writer='original_chrome')
        task = Task(Identity(self.book.root, 'session', 'first', 'local', 'Default'), sys.executable, session)
        task.engine.target = 'agent'
        task._tabs.add('agent')
        p.independent['first'] = task
        for d in (p.independent, p.owners, p.profile_choices):
            self.addCleanup(d.clear)
        locations = {'agent': 7, 'requested': 7, 'personal': 7, 'peer': 8, 'other': 9}

        def live(method, params=None):
            if method == 'Target.getTargets':
                return dict(targetInfos=[dict(type='page', targetId=t, browserContextId='ctx') for t in locations])
            self.assertEqual(method, 'Browser.getWindowForTarget')
            return dict(windowId=locations[params['targetId']], bounds={'windowState': 'normal'})

        self.wire.call.side_effect = live
        self.book.checkpoint(session, progress='inspect')
        with self.book.transaction() as rows:
            rows['second'] = dict(rows['first'], window=8, target='peer', tabs=['peer'], writer='different')

        def attach(target, **kw):
            return p.profiles(dict(action='attach_window', session='first', target=target, **kw),
                              task_id='owner', session_id='session', session_key='chat')

        with patch('relay.startup.endpoint_identity', return_value=session.identity), patch('relay.consent_guard'), \
             patch('original_engine.windows._connection', return_value=nullcontext(self.wire)):
            tabs = p.window_control('list_manual_windows', None, 'owner', 'session', session_key='chat')['tabs']
            self.assertEqual({t['target'] for t in tabs}, {'requested', 'personal', 'other'})
            self.assertEqual(session.owned, {'agent'})
            self.assertEqual([r['target'] for r in self.book.inventory(self.book.root, manual=True)], ['other'])
            locations['peer'] = 9
            self.assertEqual(self.book.inventory(self.book.root, manual=True), [])
            attempted = SimpleNamespace(**vars(session))
            attempted.initial_target = 'other'
            with self.assertRaisesRegex(RuntimeError, 'in use by another task'):
                self.book.claim(attempted, 'third', ('third', 'new', 'chat'), 'manual', manual=True)
            locations['peer'] = 8
            for target in ('agent', 'peer', 'other', 'missing'):
                self.assertFalse(attach(target)['success'])
            self.assertFalse(attach('requested', profile='Wrong')['success'])
            with patch.object(session, 'private_phase', True):
                self.assertFalse(attach('requested')['success'])
            transaction = self.book.transaction

            @contextmanager
            def failed_commit():
                with transaction() as rows:
                    yield rows
                    raise RuntimeError('commit failed')

            with patch.object(self.book, 'transaction', failed_commit):
                with self.assertRaisesRegex(RuntimeError, 'commit failed'):
                    self.book.borrow_tab(session, 'requested')
            self.assertEqual(session.owned, {'agent'})
            self.assertFalse(session.borrowed_pages)
            self.assertEqual(attach('requested')['next_action'], 'inspect')
            self.assertEqual(session.owned, {'agent', 'requested'})
            self.assertEqual(session.borrowed_pages, {'requested'})
            self.assertEqual(task._tabs, {'agent', 'requested'})
            self.assertEqual(task.engine.target, 'agent')
            locations['requested'] = 10
            other = SimpleNamespace(**vars(session))
            other.initial_target = 'requested'
            with self.assertRaisesRegex(RuntimeError, 'another task'):
                self.book.claim(other, 'third', ('third', 'new', 'chat'), 'manual', manual=True)
            self.book.checkpoint(session, target='requested', progress='inspect', keep=True, release=True)
            _, saved = self.book.lookup('first')
            self.assertEqual(saved['tabs'], ['agent'])
            self.assertEqual(saved['target'], 'agent')
            self.assertNotIn('requested', str(saved))

    def test_inventory_retires_only_an_absent_idle_window(self):
        self.book.checkpoint(self.relay, keep=True, release=True)
        with self.book.transaction() as rows:
            rows['first']['deadline'] = 1
            rows['working'] = dict(rows['first'], writer='busy', window=10)
            rows['pending'] = dict(rows['first'], interrupted=True, window=11)
        def inventory(method, params=None):
            if method == 'Target.getTargets':
                return dict(targetInfos=[dict(type='page', targetId=live)])
            self.assertEqual(method, 'Browser.getWindowForTarget')
            return dict(windowId=7 if params['targetId'] == 'human' else 8)

        self.wire.call.side_effect = inventory
        with patch('relay.startup.endpoint_identity', return_value=self.relay.identity), patch('relay.consent_guard'):
            live = 'human'
            self.assertEqual(self.book.inventory(self.book.root, current=self.relay), [])
            self.assertIsNotNone(self.book.lookup('first')[1])
            live = 'other'
            self.assertEqual(self.book.inventory(self.book.root, current=self.relay), [])
        with self.book.transaction() as rows:
            self.assertEqual(set(rows), {'working', 'pending'})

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

    @patch('original_engine.windows.time.sleep')
    @patch('original_engine.windows.subprocess.run')
    def test_countdown_restarts_a_lost_worker_and_rechecks_the_ledger(self, run, sleep):
        with self.book.transaction() as rows:
            rows['first']['deadline'] = 1
        close = Mock()
        def restarted(*args, **kwargs):
            if run.call_count == 1:
                return SimpleNamespace(returncode=-9, stdout=b'')
            self.book.remaining('first', 7, [22, 10], close)
            return SimpleNamespace(returncode=0)
        run.side_effect = restarted
        self.book.watch_deadline(['timer'], 'first', 7, [22, 10])
        self.assertEqual(run.call_count, 2)
        close.assert_called_once()
        with self.book.transaction() as rows:
            self.assertNotIn('first', rows)

    @patch('original_engine.windows.subprocess.run')
    def test_countdown_never_replays_an_uncertain_close_or_locks_out_the_window(self, run):
        self.book.checkpoint(self.relay, keep=True, release=True)
        with self.book.transaction() as rows:
            rows['first']['deadline'] = 1
        run.return_value = SimpleNamespace(returncode=1, stdout=b'closing')
        self.book.watch_deadline(['timer'], 'first', 7, [22, 10])
        run.assert_called_once()
        row = self.book.lookup('first')[1]
        self.assertIsNone(row['deadline'])
        self.assertEqual(row['progress'], 'countdown_unconfirmed')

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

    def test_session_close_rechecks_location_without_closing_personal_tabs(self):
        places = {'survivor': 7, 'moved': 7, 'personal': 7, 'peer': 8}
        closed = []

        def live(method, params=None):
            if method == 'Target.getTargets':
                return dict(targetInfos=[dict(type='page', targetId=t) for t in places])
            target = params['targetId']
            self.assertIn(target, ('survivor', 'moved'))
            if method == 'Browser.getWindowForTarget':
                return dict(windowId=places[target])
            self.assertEqual(method, 'Target.closeTarget')
            closed.append(target)
            del places[target]
            places['moved'] = 8

        self.wire.call.side_effect = live
        close_physical(self.wire, 7, only={'survivor', 'moved'})
        self.assertEqual(closed, ['survivor'])
        self.assertEqual(places, {'moved': 8, 'personal': 7, 'peer': 8})

    def test_countdown_confirms_destroyed_target_without_closing_twice(self):
        listed = dict(targetInfos=[dict(type='page', targetId='agent')])
        window = dict(windowId=7)
        self.wire.call.side_effect = [listed, window, window, {}, listed,
                                     RuntimeError('No window for target'), dict(targetInfos=[])]
        close_physical(self.wire, 7)
        self.assertEqual([a.args[0] for a in self.wire.call.call_args_list].count('Target.closeTarget'), 1)

    def test_window_read_error_is_not_evidence_of_closure(self):
        listed = dict(targetInfos=[dict(type='page', targetId='agent')])
        self.wire.call.side_effect = [listed, RuntimeError('window lookup failed'), listed]
        with self.assertRaisesRegex(RuntimeError, 'window lookup failed'):
            close_physical(self.wire, 7)
        self.assertNotIn('Target.closeTarget', [a.args[0] for a in self.wire.call.call_args_list])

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

    def test_thaw_and_recheck_only_the_claimed_public_document(self):
        from original_engine.harness import BrowserUse

        engine = BrowserUse(sys.executable, self.relay)
        engine._check = Mock()
        engine.surface.check = Mock(return_value=None)
        self.relay.dialog_sessions = set()
        self.relay.private_phase = self.relay.private_residue = False
        self.relay.ledger = self.book
        self.relay.kept_target = 'agent'
        url = 'https://example.org/'
        self.book.checkpoint(self.relay, progress='inspect', keep=True, navigation={'agent': url})
        page = dict(frameTree={'frame':dict(url=url, id='f', loaderId='d')})
        changed = dict(frameTree={'frame':dict(url=url, id='f', loaderId='next')})
        window = dict(windowId=7, bounds={'windowState':'normal'})
        ready = dict(result={'value':True})
        start = [dict(sessionId='attached'), page, dict(executionContextId=9)]
        for operation, steps, thaw, success in [
            ('public', [window, page, {}, ready, page], 1, True),
            ('public', [window, page, {}, ready, changed], 1, False),
            ('public', [window, changed], 0, False),
            ('public', [window, page, {}, TimeoutError()], 1, False),
            ('private', [window], 0, False),
            ('pending', [window], 0, False),
        ]:
            with self.subTest(operation=operation, success=success):
                self.book.mark(self.relay, operation)
                self.wire.reset_mock()
                self.wire.call.side_effect = start + [TimeoutError()] + steps + [{}]
                self.assertEqual(engine.resumable('agent'), success)
                calls = self.wire.call.call_args_list
                self.assertEqual([c.args[1:] for c in calls if c.args[0]=='Page.setWebLifecycleState'],
                                 [({'state':'active'}, 'attached')] * thaw)
                self.assertEqual(calls[-1].args[0], 'Target.detachFromTarget')
                self.assertFalse({'Target.activateTarget','Page.navigate','Page.reload','Browser.setWindowBounds'}
                                 .intersection(c.args[0] for c in calls))

    def test_discarded_document_needs_fresh_inspection_and_original_public_address(self):
        from original_engine.harness import BrowserUse
        from original_engine.windows import fingerprint

        engine = BrowserUse(sys.executable, self.relay)
        engine._check = Mock()
        engine.surface.check = Mock(return_value=None)
        self.relay.dialog_sessions = set()
        self.relay.private_phase = self.relay.private_residue = False
        self.relay.ledger = self.book
        self.relay.kept_target = 'agent'
        url = 'https://example.org/'
        self.book.checkpoint(self.relay, progress='inspect', keep=True, navigation={'agent': url})
        page = dict(frameTree={'frame':dict(url=url, id='f', loaderId='reloaded')})
        binding = {'navigation':{'agent':fingerprint('agent', url)}}
        for record, operation, expected in [
            (binding, 'public', True), (binding, 'pending', False), (binding, 'private', False),
            (None, 'public', False), ({'navigation':{}}, 'public', False),
            ({'navigation':{'agent':fingerprint('other', url)}}, 'public', False),
            ({'navigation':{'agent':fingerprint('agent', url+'changed')}}, 'public', False),
        ]:
            self.book.mark(self.relay, operation)
            self.wire.reset_mock()
            self.wire.call.side_effect = [dict(sessionId='s'), page, dict(executionContextId=9),
                                         dict(result={'value':'discarded'}), page, {}]
            self.assertEqual(engine.resumable('agent', reconnect=record), expected)
            self.assertEqual(self.wire.call.call_args_list[-1].args[0], 'Target.detachFromTarget')
            self.assertEqual(self.wire.call.call_count, 6)

    def test_running_job_continues_on_the_same_pipe_after_minimize(self):
        import subprocess
        from original_engine.harness import BrowserUse

        engine = BrowserUse(sys.executable, self.relay)
        engine.target = 'agent'
        engine._check = Mock()
        engine.surface.check = Mock(return_value=None)
        self.relay.dialog_sessions = set()
        self.relay.private_phase = self.relay.private_residue = False
        mini = dict(windowId=7, bounds={'windowState': 'minimized'})
        opened = dict(windowId=7, bounds={'windowState': 'normal'})
        page = dict(frameTree={'frame': dict(url='https://example.org/', id='f', loaderId='d')})
        ready = dict(result={'value': True})
        for steps, restored in (([ready, page], 0),
                                ([TimeoutError(), mini, page, mini, {}, opened, page, ready, page], 1)):
            self.wire.reset_mock()
            self.wire.call.side_effect = [mini, dict(sessionId='attached'), page,
                                          dict(executionContextId=9)] + steps + [{}]
            client = Mock()
            client.poll.return_value = None
            client.communicate.side_effect = [subprocess.TimeoutExpired('job', .25), (b'done', None)]
            with patch('original_engine.harness.time.monotonic', return_value=2) as clock:
                clock.side_effect = [0] + [2] * 10
                self.assertEqual(engine._exchange(client, b'job', 180, job_target='agent'), b'done')
            self.assertEqual([c.args[0] for c in client.communicate.call_args_list], [b'job', None])
            self.assertEqual(sum(c.args[0] == 'Browser.setWindowBounds' for c in self.wire.call.call_args_list),
                             restored)

    def test_only_a_stalled_background_callback_restores_its_own_minimized_window(self):
        from original_engine.harness import BrowserUse

        engine = object.__new__(BrowserUse)
        engine._check = Mock()
        engine.relay = self.relay
        engine.aborted = threading.Event()
        engine.surface = Mock()
        engine.surface.check.return_value = None
        self.relay.dialog_sessions = set()
        self.relay.private_phase = False
        page = dict(frameTree={'frame':dict(url='https://example.org/', id='f', loaderId='d')})
        opened = dict(windowId=7, bounds={'windowState':'normal'})
        mini = dict(windowId=7, bounds={'windowState':'minimized'})
        ready = dict(result={'value':True})
        start = [dict(sessionId='attached'), page, dict(executionContextId=9)]
        for steps, restored, success in [
            ([ready,page],0,True),
            ([TimeoutError(),opened],0,False),
            ([TimeoutError(),dict(mini,windowId=9)],0,False),
            ([TimeoutError(),mini,mini,{},opened,page,ready,page],1,True),
            ([TimeoutError(),mini,mini,{},opened,page,TimeoutError()],1,False),
        ]:
            self.wire.reset_mock()
            self.wire.call.side_effect = start + steps + [{}]
            self.assertEqual(engine.resumable('agent'), success)
            calls = [c.args[0] for c in self.wire.call.call_args_list]
            self.assertEqual(calls.count('Browser.setWindowBounds'),restored)
            self.assertEqual(calls[-1],'Target.detachFromTarget')
            self.assertNotIn('Page.navigate',calls)
