import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from contextlib import contextmanager

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.harness import EngineError
from original_engine.task import Identity, Task
from original_engine.continuity import wait_for
from original_engine.panel import Panel


class Controls(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.relay = Mock(
            owned_pages={'tab'},
            dialog_sessions=set(),
            closed=False,
            disconnected=False,
            private_phase=False,
            lock=threading.RLock(),
        )
        self.relay._inventory.return_value = [dict(targetId='tab', type='page')]
        self.now = 0
        self.task = Task(
            Identity(root, 'chat', 'task', 'local', 'test'),
            sys.executable,
            self.relay,
            clock=lambda: self.now,
        )
        self.task.engine.target = 'tab'
        self.task._tabs.add('tab')
        self.panel = Panel(self.task, 'owner', ttl=30)

    def action(self, name, n):
        return self.panel.receive('owner', name, dict(revision=n))

    def test_disconnect_does_not_resume_or_reassign(self):
        self.assertEqual(self.action('pause', 0), 'paused')
        self.relay.disconnected = True
        self.assertEqual(self.action('resume', 1), 'reconcile')
        self.assertFalse(json.loads(self.panel.receive('owner', 'status'))['connected'])
        self.panel.close()
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.action('resume', 2), 'inactive')
        self.task.stop()

    def protect(self):
        from original_engine.private_session import _protect

        self.relay.private_phase = True
        _protect(
            self.task,
            self.relay,
            'tab',
            dict(origin='https://example.com', account='Example', field='Primary'),
        )
        return dict(origin='https://example.com', account='Example', expect='Ready')

    def test_private_hold_survives_detachment_and_blocks_general_writers(self):
        self.protect()
        self.relay.private_phase = False
        self.assertTrue(self.panel.view()['private'])
        self.assertFalse(self.task.hold('parked', target='substitute'))
        self.assertTrue(self.task.hold('parked'))
        self.task.engine.resumable = Mock(return_value=True)
        self.assertTrue(self.task.resume('chat', 'parked'))
        self.assertTrue(self.relay.private_residue)
        for context in (self.task.writer(), self.task.writer(read=True), self.task.native_focus()):
            with self.assertRaisesRegex(EngineError, 'private_pending'), context:
                self.fail()
        self.assertIsNone(self.task.engine.proc)

    def test_incomplete_proof_or_different_account_does_not_release_private_hold(self):
        from original_engine.continuity import observe_attached

        proof = self.protect()
        for invalid in (
            dict(proof, origin='https://wrong.example'),
            dict(proof, account='Other'),
            dict(origin=proof['origin'], expect='Ready'),
        ):
            with self.assertRaisesRegex(EngineError, 'private_destination_changed'):
                observe_attached(self.task, self.relay, 'sid', invalid)
        with patch('original_engine.continuity.page_status', return_value=('account_mismatch', None)):
            outcome = observe_attached(self.task, self.relay, 'sid', proof)
        self.assertEqual(outcome['site_result'], 'account_mismatch')
        self.assertTrue(self.relay.private_residue)
        with patch('original_engine.continuity.page_status', return_value=('verified', 'doc')):
            outcome = observe_attached(self.task, self.relay, 'sid', proof, interval=0.001)
        self.assertTrue(outcome['success'])
        self.assertFalse(self.relay.private_residue)
        self.assertIsNone(self.task._private_binding)

    def test_child_appearing_at_final_proof_retains_privacy(self):
        from original_engine.continuity import observe_attached

        proof = self.protect()

        def late_child():
            self.relay.owned_pages.add('popup')
            return False

        with (
            patch.object(self.task, 'popup', side_effect=late_child),
            patch('original_engine.continuity.page_status', return_value=('verified', 'doc')),
        ):
            outcome = observe_attached(self.task, self.relay, 'sid', proof, interval=0.001)
        self.assertFalse(outcome['success'])
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.assertTrue(self.relay.private_residue)

    def test_pause_during_action_cancels_pending_request_not_the_task(self):
        req = self.task.pending = Mock()
        with self.task.writer():
            self.assertEqual(self.action('pause', 0), 'paused')
            self.assertEqual(self.action('resume', 1), 'reconcile')
        req.receive.assert_called_once_with('owner', 'cancel')
        self.assertEqual(self.action('resume', 2), 'resumed')
        self.assertEqual(self.action('resume', 2), 'stale')
        self.assertEqual(self.action('stop', 3), 'stopped')
        self.assertEqual(self.action('resume', 4), 'inactive')

    def test_pause_during_uncertain_result_is_not_overwritten(self):
        with self.assertRaisesRegex(EngineError, 'outcome_unknown'), self.task.writer():
            self.assertEqual(self.action('pause', 0), 'paused')
            raise EngineError('outcome_unknown')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.action('resume', 1), 'resumed')
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.assertEqual(self.panel.view()['attention'], 'unconfirmed')
        with self.assertRaisesRegex(EngineError, 'task_unconfirmed'), self.task.writer():
            self.fail('An unresolved write must not enable another action')

    def test_cli_dispatch_and_replacement_decline_before_sending(self):
        self.assertEqual(self.action('pause', 0), 'paused')
        client = Mock()
        for engine in (self.task.engine, self.task.engine.replacement('tab')):
            with self.assertRaisesRegex(EngineError, 'task_paused'):
                engine._exchange(client, b'not sent', 1)
            client.communicate.assert_not_called()
            self.assertFalse(engine.aborted.is_set())

    def test_already_sent_cli_exchange_can_only_collect_its_reply(self):
        client = Mock()
        sent = []

        def command(payload, *, timeout):
            sent.append(payload)
            if payload:
                import subprocess

                self.assertEqual(self.action('pause', 0), 'paused')
                raise subprocess.TimeoutExpired('one', timeout)
            return b'ack', None

        client.communicate.side_effect = command
        self.assertEqual(self.task.engine._exchange(client, b'one', 1), b'ack')
        self.assertEqual(sent, [b'one', None])
        self.assertEqual(self.task.phase, 'paused')

    def test_expired_control_cannot_start_task(self):
        self.assertEqual(self.action('pause', 0), 'paused')
        self.now = 30
        self.assertEqual(self.action('resume', 1), 'inactive')
        self.assertEqual(self.task.phase, 'paused')

    def test_no_redirect_to_another_target_or_action_through_native_modal(self):
        self.action('pause', 0)
        self.relay.dialog_sessions.add('dialog')
        self.assertEqual(self.action('resume', 1), 'reconcile')
        self.relay.dialog_sessions.clear()
        self.relay._inventory.return_value = [dict(targetId='substitute', type='page')]
        self.assertEqual(self.action('resume', 2), 'reconcile')
        self.assertEqual(self.task.phase, 'paused')

    def test_new_modal_or_popup_while_rechecking_keeps_pause(self):
        self.assertEqual(self.action('pause', 0), 'paused')
        for revision, mutation in enumerate(
            (
                lambda: self.relay.dialog_sessions.add('late'),
                lambda: self.relay.owned_pages.add('late'),
                lambda: self.relay.owned_pages.discard('tab'),
                lambda: setattr(self.relay, 'disconnected', True),
                lambda: setattr(self.relay, 'private_phase', True),
            ),
            1,
        ):

            def check():
                mutation()
                return [dict(targetId='tab', type='page')]

            self.relay._inventory.side_effect = check
            self.assertEqual(self.action('resume', revision), 'reconcile')
            self.assertEqual(self.task.phase, 'paused')
            self.relay.dialog_sessions.clear()
            self.relay.owned_pages = {'tab'}
            self.relay.disconnected = self.relay.private_phase = False
        self.relay._inventory.side_effect = None
        self.assertEqual(self.action('resume', 6), 'resumed')

    def test_missing_selected_tab_is_not_replaced_by_a_new_tab(self):
        self.relay.owned_pages.add('child')
        before = self.panel.view()
        self.assertEqual(before['attention'], 'child_pending')
        slot = next(t['slot'] for t in before['tabs'] if t['child'])
        self.assertEqual(self.panel.receive('owner', 'select', dict(revision=0, slot=slot)), 'selected')
        self.relay.owned_pages = {'tab', 'new'}
        after = self.panel.view()
        self.assertTrue(after['selection_lost'])
        self.assertFalse(any(t['view'] or t['slot'] == slot for t in after['tabs']))
        self.assertEqual(self.task.engine.target, 'tab')
        self.task.engine.target = 'new'
        self.assertFalse(self.panel.view()['connected'])
        self.assertEqual(self.panel.view()['tabs'], [])

    def test_progress_does_not_export_site_content_or_stale_evidence(self):
        self.task._phase = 'observing'
        self.relay.private_phase = True
        self.task.observation_signal = 'private page title'
        self.assertNotIn('private page title', self.panel.receive('owner', 'status'))
        self.task.observation_signal = 'verification_pending'
        self.assertEqual(self.panel.view()['attention'], 'verification_pending')
        self.assertEqual(self.action('pause', 0), 'paused')
        self.assertEqual(self.panel.view()['attention'], 'paused')
        self.assertEqual(self.action('resume', 1), 'resumed')
        self.assertEqual(self.panel.view()['attention'], 'checking')

    def test_wait_success_requires_two_checks_of_same_document(self):
        @contextmanager
        def scope(task):
            yield self.relay, 'sid', 'tab'

        results = [('not_ready', None), ('verified', 'one'), ('verified', 'two'), ('verified', 'two')]
        notify = Mock()
        with (
            patch('original_engine.continuity.private_page', scope),
            patch('original_engine.continuity.page_status', side_effect=results) as check,
        ):
            out = wait_for(
                self.task, dict(origin='https://example.com', expect='Ready'), announce=notify, interval=0.001
            )
        self.assertEqual(check.call_count, 4)
        notify.assert_called_once()
        self.assertTrue(out['success'])
        self.assertEqual(out['submits'], 0)

    def test_wait_expiry_never_replays(self):
        @contextmanager
        def scope(task):
            yield self.relay, 'sid', 'tab'

        def expire(*args):
            self.now = 601
            return 'verified', 'tab'

        with (
            patch('original_engine.continuity.private_page', scope),
            patch('original_engine.continuity.page_status', side_effect=expire),
        ):
            out = wait_for(self.task, dict(origin='https://example.com', expect='Ready'))
        self.assertEqual(out['status'], 'expired')
        self.assertEqual(self.task.phase, 'unconfirmed')
        with self.assertRaisesRegex(EngineError, 'task_unconfirmed'), self.task.writer():
            self.fail()

    def test_private_proof_rejected_before_launch(self):
        from original_engine.private_session import prompt

        present = Mock()
        spec = dict(origin='https://example.org', kind='password', purpose='login', field='Password')
        proof = dict(origin=spec['origin'], expect='Home', account='Example')
        for request, receipt in [
            (spec, proof),
            (dict(spec, account='Another'), proof),
            (dict(spec, account='Example'), dict(proof, origin='https://wrong.example')),
        ]:
            with self.assertRaisesRegex(EngineError, 'private_proof_mismatch'):
                prompt(self.task, 'owner', request, present, proof=receipt)
        present.assert_not_called()
        self.relay._inventory.assert_not_called()

    def test_otp_account_conflict_is_not_replaced_by_result_account(self):
        from original_engine.private_session import prompt

        present = Mock()
        spec = dict(origin='https://example.org', kind='otp', purpose='verification',
                    field='Code', account='Example')
        proof = dict(origin=spec['origin'], expect='Ready', account='Other')
        with self.assertRaisesRegex(EngineError, 'private_proof_mismatch'):
            prompt(self.task, 'owner', spec, present, proof=proof)
        self.assertEqual(spec['account'], 'Example')
        present.assert_not_called()
        self.relay._inventory.assert_not_called()

    def test_channel_passes_proof_through_without_chat_fallback(self):
        from original_engine.channels import Channels, desktop

        channels = Channels(lambda: {}, Mock())
        spec = dict(origin='https://example.org', kind='password', purpose='document', field='Document')
        proof = dict(origin=spec['origin'], expect='Open')
        with patch('original_engine.channels.prompt', return_value={'site_result': 'verified'}) as submit:
            out = channels.run(
                self.task, spec, platform='desktop', actor='', chat_id='', chat_type='', proof=proof
            )
        self.assertEqual(out['site_result'], 'verified')
        self.assertIs(submit.call_args.args[3], desktop)
        self.assertEqual(submit.call_args.kwargs['proof'], proof)
        channels.post.assert_not_called()

    def test_interruption_invalidates_prior_success_sample(self):
        from original_engine.continuity import observe_attached

        for cause in ('pause', 'dialog'):
            attempts = []

            def probe(*_):
                attempts.append(True)
                if len(attempts) == 2:
                    if cause == 'pause':
                        self.assertEqual(self.action('pause', 0), 'paused')
                        self.assertEqual(self.action('resume', 1), 'resumed')
                    else:
                        self.relay.dialog_sessions.add('sid')
                if len(attempts) == 3:
                    self.relay.dialog_sessions.clear()
                return 'verified', 'same'

            with patch('original_engine.continuity.page_status', side_effect=probe):
                result = observe_attached(self.task, self.relay, 'sid', {'seconds': 1}, interval=0)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual(len(attempts), 4)

    def test_cancelled_probe_cannot_end_the_new_observation_or_emit_an_alert(self):
        from original_engine.continuity import observe_attached

        for stale in ('wrong_origin', 'account_mismatch', 'ambiguous', 'verification_pending'):
            with self.subTest(stale=stale):
                probes = []

                def probe(*_):
                    probes.append(self.task.pause_epoch)
                    if len(probes) == 1:
                        self.assertEqual(self.action('pause', self.panel.seq), 'paused')
                        self.assertEqual(self.action('resume', self.panel.seq), 'resumed')
                        return stale, 'old'
                    return 'verified', 'current'

                announced = Mock()
                with patch('original_engine.continuity.page_status', side_effect=probe):
                    result = observe_attached(
                        self.task, self.relay, 'sid', {'seconds': 1}, announce=announced, interval=0
                    )
                self.assertTrue(result['success'], result['status'])
                self.assertEqual(len(probes), 3)
                announced.assert_not_called()

    def test_private_modal_without_general_clients_and_engine_removal(self):
        import relay
        from original_engine.private_session import private_page

        self.relay.clients = {}
        self.relay.wire.call.return_value = dict(sessionId='sid')
        self.relay.owned = {'tab'}

        def event(sid, verb):
            relay.ChromeSession._event(self.relay, dict(method='Page.javascriptDialog' + verb, sessionId=sid))

        with self.assertRaisesRegex(EngineError, 'engine_not_installed'):
            with private_page(self.task):
                self.assertTrue(self.relay.private_phase)
                event('peer', 'Opening')
                self.assertFalse(self.relay.dialog_sessions)
                event('sid', 'Opening')
                self.assertEqual(self.relay.dialog_sessions, {'sid'})
                event('sid', 'Closed')
                self.assertFalse(self.relay.dialog_sessions)
                event('sid', 'Opening')
                self.task.engine.python = self.task.identity.workspace / 'removed'
        self.assertFalse(self.relay.dialog_sessions)
        self.assertIsNone(self.relay.private_observer)
        self.assertFalse(self.relay.private_phase)
        self.assertEqual(self.task.phase, 'stopped')

    def test_wait_is_capped_separately_and_paused_timeout_is_final(self):
        from original_engine.continuity import bound_wait, observe_attached

        base = dict(origin='https://example.com', expect='Done')
        self.assertEqual(bound_wait(base, None)['seconds'], 600)
        self.assertEqual(bound_wait(base, 33)['seconds'], 33)
        self.assertEqual(bound_wait(dict(base, seconds=60), 33)['seconds'], 33)
        self.assertEqual(bound_wait(dict(base, seconds=15), 33)['seconds'], 15)
        for bad in (0, -1, 601, False, 1.2, '20'):
            with self.assertRaises(EngineError):
                bound_wait(base, bad)
            with self.assertRaises(EngineError):
                bound_wait(dict(base, seconds=bad), 33)
        self.panel.close()

        def announced(_):
            self.panel = Panel(self.task, 'owner')
            self.assertEqual(self.panel.view()['remaining'], 33)
            self.assertEqual(self.action('pause', 0), 'paused')
            self.now = 32
            self.assertEqual(self.panel.view()['remaining'], 1)
            self.now = 33

        with patch('original_engine.continuity.page_status', return_value=('not_ready', None)):
            result = observe_attached(self.task, self.relay, 'sid', bound_wait(base, 33), announce=announced)
        self.assertEqual(result['status'], 'expired')
        self.assertEqual(self.action('resume', 1), 'inactive')
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.assertIsNone(self.task.observation_end)

    def test_late_heartbeat_or_command_cannot_revive_a_paused_controller(self):
        first = self.panel.bind(200, 200)
        self.assertEqual(first.receive('owner', 'pause', dict(revision=0)), 'paused')
        self.now = 15
        for op in ('status', 'resume', 'select', 'stop', 'cancel'):
            self.assertEqual(first.receive('owner', op, dict(revision=1)), 'inactive')
        self.assertEqual((self.task.phase, self.panel.seq), ('paused', 1))
        later = self.panel.bind(215, 215)
        self.assertEqual(later.receive('owner', 'resume', dict(revision=2)), 'resumed')
        self.assertEqual(self.panel.deadline, 30)

    def test_stale_or_unauthorized_commands_do_not_extend_controller_lifetime(self):
        first = self.panel.bind(10, 10)
        self.assertEqual(first.receive('owner', 'pause', dict(revision=0)), 'paused')
        self.now = 14
        self.assertEqual(first.receive('owner', 'resume', dict(revision=0)), 'stale')
        self.assertEqual(first.receive('other', 'status'), 'not_authorized')
        self.now = 15
        self.assertEqual(first.receive('owner', 'resume', dict(revision=1)), 'inactive')
        self.assertEqual(self.task.phase, 'paused')

    def test_slow_resume_cannot_outlive_the_last_heartbeat(self):
        first = self.panel.bind(10, 10)
        self.assertEqual(first.receive('owner', 'pause', dict(revision=0)), 'paused')

        def slow():
            self.now = 16
            return [dict(targetId='tab', type='page')]

        self.now = 13
        self.relay._inventory.side_effect = slow
        self.assertEqual(first.receive('owner', 'resume', dict(revision=1)), 'inactive')
        self.assertEqual(self.task.phase, 'paused')
        self.assertEqual(self.panel.seq, 2)
        second = self.panel.bind(26, 26)
        self.assertEqual(second.receive('owner', 'resume', dict(revision=3)), 'resumed')

    def test_live_heartbeat_preserves_a_control_but_not_past_the_wait_deadline(self):
        first = self.panel.bind(100, 100)
        for now in (13, 26):
            self.now = now
            self.assertTrue(json.loads(first.receive('owner', 'status'))['connected'])
            with self.assertRaises(ValueError):
                self.panel.bind(100 + now, 100 + now)
        self.now = 30
        self.assertEqual(first.receive('owner', 'status'), 'inactive')

    def test_fresh_signed_view_can_recover_after_unannounced_idle_without_resuming(self):
        first = self.panel.bind(100, 100)
        self.now = 16
        self.assertEqual(first.receive('owner', 'status'), 'inactive')
        second = self.panel.bind(116, 116)
        self.assertEqual(first.receive('owner', 'pause', dict(revision=1)), 'inactive')
        self.assertEqual(self.task.phase, 'active')
        self.assertEqual(second.receive('owner', 'pause', dict(revision=1)), 'paused')

    def test_control_reopen_requires_new_signed_owner_and_revokes_stale_inflight_requests(self):
        from test_private_identity import PrivateIdentity
        from original_engine.telegram_private import verify

        self.panel.close()
        panel = Panel(self.task, '42', ttl=45)
        auth = PrivateIdentity()
        auth.setUp()
        self.addCleanup(auth.doCleanups)
        tickets = auth.launches
        auth.start = tickets.add(panel)
        with patch(
            'original_engine.telegram_private.verify',
            side_effect=lambda s, b, n: verify(s, b, n, public_key=auth.public),
        ):
            raw = auth.launch()
            first = tickets.claim(raw)['access']
            held = tickets.request(first)
            self.assertEqual(held.receive('42', 'pause', dict(revision=0)), 'paused')
            auth.now += 1
            self.now += 1
            with self.assertRaises(ValueError):
                tickets.claim(auth.launch())
            self.assertEqual(held.receive('42', 'cancel'), 'closed')
            self.assertEqual(held.receive('42', 'resume', dict(revision=1)), 'inactive')
            for invalid in (raw, auth.launch(99)):
                with self.assertRaises(ValueError):
                    tickets.claim(invalid)
            second = tickets.claim(auth.launch())['access']
            self.assertIsNone(tickets.request(first))
            controller = tickets.request(second)
            self.assertEqual(held.receive('42', 'stop', dict(revision=2)), 'inactive')
            self.assertEqual(controller.receive('42', 'resume', dict(revision=1)), 'stale')
            # Simulate loss without pagehide. A link opened in parallel cannot seize control.
            auth.now += 14
            self.now += 14
            with self.assertRaises(ValueError):
                tickets.claim(auth.launch())
            auth.now += 1
            self.now += 1
            with self.assertRaises(ValueError):
                tickets.claim(auth.launch(auth_date=str(auth.now - 7)))
            final = tickets.claim(auth.launch())['access']
            self.assertIsNone(tickets.request(second))
            self.assertEqual(controller.receive('42', 'resume', dict(revision=3)), 'inactive')
            self.assertEqual(self.task.phase, 'paused')
            live = tickets.request(final)
            self.assertEqual(json.loads(live.receive('42', 'status'))['remaining'], 29)
            self.assertEqual(live.receive('42', 'resume', dict(revision=3)), 'resumed')
            self.assertEqual(self.task.phase, 'active')
            self.assertEqual(live.receive('42', 'stop', dict(revision=4)), 'stopped')
            auth.now += 1
            with self.assertRaises(ValueError):
                tickets.claim(auth.launch())
            tickets.drop(auth.start)
            self.assertIsNone(tickets.request(final))

    def test_delayed_launch_cannot_claim_or_replace_panel_control(self):
        from test_private_identity import PrivateIdentity
        from original_engine.telegram_private import verify

        self.panel.close()
        panel = Panel(self.task, '42', ttl=150)
        auth = PrivateIdentity()
        auth.setUp()
        self.addCleanup(auth.doCleanups)
        tickets = auth.launches
        auth.start = tickets.add(panel)
        details = panel.describe
        deadline = panel.deadline

        def slow_response():
            before = details()
            self.now += elapsed
            auth.now += elapsed
            return before

        with patch(
            'original_engine.telegram_private.verify',
            side_effect=lambda s, b, n: verify(s, b, n, public_key=auth.public),
        ):
            for elapsed in (91, 6):
                before = panel.controller
                revision = panel.seq
                with patch.object(panel, 'describe', slow_response), self.assertRaises(ValueError):
                    tickets.claim(auth.launch())
                self.assertIs(panel.controller, before)
                self.assertEqual(panel.seq, revision)
                self.assertEqual(panel.deadline, deadline)
                current = tickets.request(tickets.claim(auth.launch())['access'])
                if before is None:
                    self.assertEqual(current.receive('42', 'pause', dict(revision=0)), 'paused')
                    self.assertEqual(current.receive('42', 'cancel'), 'closed')
                    auth.now += 1
                else:
                    self.assertEqual(self.task.phase, 'paused')
                    self.assertEqual(json.loads(current.receive('42', 'status'))['remaining'], 53)
        tickets.drop(auth.start)

    def test_late_recheck_cannot_release_a_subsequent_wait_on_the_same_tab(self):
        task = self.task
        self.assertTrue(task.hold('waiting'))

        def check(target):
            with patch.object(task.engine, 'resumable', return_value=True):
                self.assertTrue(task.resume('chat', 'waiting'))
                self.assertTrue(task.hold('waiting'))
            return True

        with patch.object(task.engine, 'resumable', side_effect=check):
            self.assertFalse(task.resume('chat', 'waiting'))
        self.assertEqual(task.phase, 'waiting')
        with patch.object(task.engine, 'resumable', return_value=True):
            self.assertFalse(task.resume('chat', 'waiting', still_current=lambda: False))
            self.assertTrue(task.resume('chat', 'waiting'))

    def test_blank_or_navigating_document_never_becomes_ready_at_resume(self):
        self.assertTrue(self.task.hold('parked'))
        wire = self.relay.wire
        document = dict(id='one', loaderId='first', url='https://example.org/')

        def tree(**changes):
            return {'frameTree': {'frame': dict(document, **changes)}}

        for changed in (dict(id='two'), dict(loaderId='second'), dict(url='https://example.org/new')):
            wire.call.side_effect = [
                dict(sessionId='sid'),
                tree(),
                dict(executionContextId=10),
                dict(result=dict(value=True)),
                tree(**changed),
                {},
            ]
            self.assertFalse(self.task.resume('chat', 'parked'))
            self.assertEqual(self.task.phase, 'parked')
        for invalid in (dict(url='about:blank'), dict(unreachableUrl='https://example.org/')):
            wire.call.side_effect = [dict(sessionId='sid'), tree(**invalid), {}]
            self.assertFalse(self.task.resume('chat', 'parked'))
            self.assertEqual(self.task.phase, 'parked')
        self.assertNotIn('Page.navigate', {call.args[0] for call in wire.call.call_args_list})
