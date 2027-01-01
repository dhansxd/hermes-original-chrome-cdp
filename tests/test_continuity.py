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
from original_engine.preview import display_origin


class Controls(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.relay = Mock(
            owned_pages={'tab'},
            dialog_sessions=set(),
            closed=False,
            disconnected=False,
            private_phase=False,
            private_residue=False,
            live_casts={},
            clients={},
            lock=threading.RLock(),
        )
        self.relay.wire.call.return_value = {'sessionId': 'sid'}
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
        self.assertIsNotNone(self.task._private_binding)
        self.assertFalse(self.task.hold('parked', target='substitute'))
        self.assertTrue(self.task.hold('parked'))
        self.task.engine.resumable = Mock(return_value=True)
        self.assertTrue(self.task.resume('chat', 'parked'))
        self.assertTrue(self.relay.private_residue)
        for context in (self.task.writer(), self.task.writer(read=True), self.task.native_focus()):
            with self.assertRaisesRegex(EngineError, 'private_pending'), context:
                self.fail()
        self.assertIsNone(self.task.engine.proc)

    def test_private_form_and_result_share_the_same_isolated_world(self):
        from original_engine.continuity import page_status
        from original_engine.private_session import BoundField

        proof = self.protect()
        self.task.engine.surface.check = Mock(return_value=None)
        self.relay.private_observer = 'sid'
        frame = dict(frameTree=dict(frame=dict(id='tab', loaderId='doc')))
        wire = self.relay.wire
        wire.call.side_effect = [
            frame, dict(executionContextId=5), dict(result=dict(objectId='field')),
            frame, dict(executionContextId=5), dict(result=dict(value='verification_pending')),
        ]
        BoundField(self.relay, 'sid', 'tab', {}, admit_value=lambda _: False)
        status, _ = page_status(self.task, self.relay, 'sid', proof)
        self.assertEqual(status, 'verification_pending')
        bind, check = [call.args[1] for call in wire.call.call_args_list
                       if call.args[0] == 'Page.createIsolatedWorld']
        self.assertTrue(bind.get('worldName'))
        self.assertEqual(bind, check)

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

    def test_live_image_received_during_inspection_needs_its_own_privacy_check(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, False])
        cast.document = view[:4]

        def inspect():
            if cast.frame:
                return None
            cast.event('Page.screencastFrame', dict(sessionId=2, data='private'))
            return view

        cast.event('Page.screencastFrame', dict(sessionId=1, data='public'))
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', side_effect=inspect),
              patch.object(cast, 'call')):
            self.assertEqual(cast.sample(), ('live', 'public'))
            self.assertEqual(cast.sample(), ('private', None))
            self.assertIsNone(cast.frame)
            self.assertFalse(cast.queue)

    def test_capture_error_discards_queued_and_partial_images(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, True, ''])
        cast.document = view[:4]
        cast.frame = ('old', view, self.task._view_epoch)
        self.relay.live_casts[cast.sid] = cast

        def capture(method, **params):
            self.assertEqual(method, 'Page.captureScreenshot')
            cast.event('Page.screencastFrame', dict(sessionId=1, data='discard-this-frame'))
            raise RuntimeError('private exception marker')

        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=view),
              patch.object(cast, 'call', side_effect=capture) as calls):
            self.assertEqual(cast.sample(selected=True), ('waiting', None))
        calls.assert_called_once()
        self.assertFalse(cast.queue or cast.frame or cast.sid or self.relay.live_casts)

    def test_live_first_image_cannot_outlive_an_agent_action_on_the_same_document(self):
        from original_engine.live import Cast

        for moment in ('queued', 'Page.screencastFrameAck', 'Page.captureScreenshot'):
            with self.subTest(moment=moment):
                cast = Cast(self.task, 'tab')
                background = moment == 'Page.captureScreenshot'
                view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, background, ''])

                def step(method, **params):
                    if method == moment:
                        with self.task.writer():
                            pass  # A click need not change the URL, dimensions or scroll offset.
                    return dict(data='old')

                with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=view),
                      patch.object(cast, 'call', side_effect=step) as dispatch):
                    self.assertEqual(cast.sample(), ('opening', None))
                    if not background:
                        cast.event('Page.screencastFrame', dict(sessionId=1, data='old'))
                    step('queued')
                    self.assertEqual(cast.sample(selected=True), ('opening', None))
                    self.assertIsNone(cast.frame)
                    dispatch.side_effect = None
                    self.assertEqual(cast.sample(), ('opening', None))
                    cast.event('Page.screencastFrame', dict(sessionId=2, data='new'))
                    self.assertEqual(cast.sample(), ('live', 'new'))
                    self.assertTrue(cast.interact(dict(action='tap', frame=cast.frame[0], x=.5, y=.5)))

    def test_live_hidden_page_drops_old_image_and_waits_for_a_new_one(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, False])
        cast.document = view[:4]
        cast.frame = ('one', view, self.task._view_epoch)
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=view),
              patch.object(cast, 'call') as call):
            self.assertEqual(cast.sample(), ('live', None))  # A static page is still live.
            cast.event('Page.screencastFrame', dict(sessionId=1, data='old'))
            cast.event('Page.screencastVisibilityChanged', dict(visible=False))
            self.assertIsNone(cast.frame)
            self.assertEqual(cast.sample(), ('waiting', None))
            cast.event('Page.screencastVisibilityChanged', dict(visible=True))
            self.assertEqual(cast.sample(), ('waiting', None))
            self.assertFalse(cast.interact(dict(action='tap', frame='one', x=.5, y=.5)))
            cast.event('Page.screencastFrame', dict(sessionId=2, data='new'))
            self.assertEqual(cast.sample(), ('live', 'new'))
            self.assertEqual([c.kwargs['sessionId'] for c in call.call_args_list], [1, 2])

    def test_silent_cast_requires_a_fresh_image_before_accepting_input(self):
        from original_engine.live import Cast, FRAME_TTL

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, False, ''])
        cast.document = view[:4]
        cast.frame = ('old', view, self.task._view_epoch)
        tap = dict(action='tap', frame='old', x=.5, y=.5)
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=view),
              patch.object(cast, 'call', return_value={'data': 'fresh'}) as call):
            cast.checked_at -= FRAME_TTL
            self.assertFalse(cast.interact(tap))
            call.assert_not_called()
            self.assertEqual(cast.sample(selected=True), ('live', 'fresh'))
            self.assertFalse(cast.interact(tap))
            cast.checked_at -= FRAME_TTL
            call.side_effect = TimeoutError
            self.assertEqual(cast.sample(), ('waiting', None))
            self.assertIsNone(cast.frame)

    def test_selected_tab_recovers_changed_scroll_without_repeating_input(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, False, ''])
        cast.document = view[:4]
        cast.frame = ('one', view, self.task._view_epoch)
        moved = (*view[:4], [800, 600, 1, 1, 0, 320, False, ''])
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=moved),
              patch.object(cast, 'call', return_value={'data': 'fresh'}) as call):
            self.assertEqual(cast.sample(), ('waiting', None))
            call.assert_not_called()
            self.assertEqual(cast.sample(selected=True), ('live', 'fresh'))
            self.assertEqual(cast.sample(selected=True), ('live', None))
            call.assert_called_once_with('Page.captureScreenshot', format='jpeg', quality=72,
                                         fromSurface=True, captureBeyondViewport=False)

    def test_selected_background_tab_refreshes_only_its_viewport_when_stream_is_quiet(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, True, ''])
        cast.document = view[:4]
        cast.event('Page.screencastVisibilityChanged', dict(visible=False))

        def capture(method, **params):
            if method == 'Page.captureScreenshot':
                # Chrome may show the compositor briefly while the tab stays hidden.
                cast.event('Page.screencastVisibilityChanged', dict(visible=True))
                cast.event('Page.screencastVisibilityChanged', dict(visible=False))
                return {'data': 'fresh'}

        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=view),
              patch.object(cast, 'call', side_effect=capture) as call):
            self.assertEqual(cast.sample(), ('waiting', None))
            call.assert_not_called()
            self.assertEqual(cast.sample(selected=True), ('live', 'fresh'))
            call.assert_called_once_with('Page.captureScreenshot', format='jpeg', quality=72,
                                         fromSurface=True, captureBeyondViewport=False)
            token = cast.frame[0]
            self.assertEqual(cast.sample(selected=True), ('live', None))
            self.assertEqual(cast.frame[0], token)
            cast.event('Page.screencastFrame', dict(sessionId=3, data='fresh'))
            self.assertEqual(cast.sample(selected=True), ('live', None))
            self.assertEqual(cast.frame[0], token)
            cast.event('Page.screencastFrame', dict(sessionId=4, data='stream'))
            self.assertEqual(cast.sample(selected=True), ('live', 'stream'))
            call.assert_called_with('Page.screencastFrameAck', sessionId=4)
            cast.event('Page.screencastVisibilityChanged', dict(visible=True))
            view[4][-2] = False
            call.reset_mock()
            self.assertEqual(cast.sample(selected=True), ('waiting', None))
            call.assert_not_called()

    def test_background_image_is_discarded_when_page_becomes_private_during_capture(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, True, ''])
        cast.document = view[:4]
        cast.event('Page.screencastVisibilityChanged', dict(visible=False))
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', side_effect=[view, None]),
              patch.object(cast, 'call', return_value={'data': 'not for display'})):
            self.assertEqual(cast.sample(selected=True), ('private', None))
            self.assertIsNone(cast.frame)
            self.assertIsNone(cast.sid)

    def test_background_scroll_ignores_discarded_and_identical_pending_frames(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, True, ''])
        cast.document = view[:4]
        cast.event('Page.screencastVisibilityChanged', dict(visible=False))

        def capture(method, **params):
            if method == 'Page.captureScreenshot':
                cast.event('Page.screencastVisibilityChanged', dict(visible=True))
                cast.event('Page.screencastFrame', dict(sessionId=7, data='old'))
                cast.event('Page.screencastVisibilityChanged', dict(visible=False))
                return {'data': 'current'}

        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=view),
              patch.object(cast, 'call', side_effect=capture) as call):
            self.assertEqual(cast.sample(selected=True), ('live', 'current'))
            scroll = dict(action='scroll', frame=cast.frame[0], x=.5, y=.5, dx=0, dy=.25)
            call.reset_mock()
            self.assertTrue(cast.interact(scroll))
            call.assert_called_once()
            call.reset_mock()
            cast.event('Page.screencastFrame', dict(sessionId=8, data='current'))
            self.assertTrue(cast.interact(scroll))
            cast.event('Page.screencastFrame', dict(sessionId=9, data='new'))
            self.assertFalse(cast.interact(scroll))
            call.assert_called_once_with('Input.dispatchMouseEvent', type='mouseWheel',
                                         x=400, y=300, deltaX=0, deltaY=150)

    def test_live_text_does_not_follow_focus_to_another_field(self):
        from original_engine.live import Cast

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.org', 'doc', '', 0, [800, 600, 1, 1, 0, 0, 'first'])
        cast.frame = ('one', view, self.task._view_epoch)
        changed = (*view[:4], [*view[4][:-1], 'second'])
        message = dict(action='text', frame='one', focus='first', text='G4D')
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'call') as call,
              patch.object(cast, 'inspect', side_effect=[changed, view])):
            self.assertFalse(cast.interact(message))
            # A blinking caret changes the image, not the keyboard target.
            cast.frame = ('two', view, self.task._view_epoch)
            cast.event('Page.screencastFrame', dict(sessionId=3, data='caret'))
            self.assertFalse(cast.interact(dict(message, focus='second')))
            self.assertFalse(cast.interact(dict(message, action='tap', x=.5, y=.5)))
            call.assert_not_called()
            self.assertTrue(cast.interact(message))
            call.assert_called_once_with('Input.insertText', text='G4D')

    def test_live_interaction_during_public_wait_only(self):
        from original_engine.live import Cast, _private

        cast = Cast(self.task, 'tab')
        cast.sid = 'viewer'
        view = ('https://example.com', 'doc', '', 0, [800, 600, 1, 1, 0, 0, False])
        message = dict(action='tap', frame='one', x=.5, y=.5)
        seen = []

        def probe(*args):
            self.now = 3
            seen.append((bool(_private(self.task, self.relay)), self.task.lock.locked()))
            cast.frame = ('one', view, self.task._view_epoch)
            seen.append(cast.interact(message))
            self.relay.private_phase = True
            try:
                seen.append(cast.interact(message))
            finally:
                self.relay.private_phase = False
            return 'not_ready', None

        engine = self.task.engine
        with (patch.object(cast, 'owns', return_value=True), patch.object(cast, 'inspect', return_value=view),
              patch.object(cast, 'call') as gesture, patch('original_engine.continuity.page_status', side_effect=probe)):
            result = wait_for(self.task, dict(origin=view[0], expect='Ready', seconds=2))
        self.assertEqual(result['status'], 'expired')
        self.assertEqual(seen, [(False, True), True, False])
        self.assertEqual([c.kwargs['type'] for c in gesture.call_args_list], ['mousePressed', 'mouseReleased'])
        self.assertIs(self.task.engine, engine)
        self.assertIsNone(self.relay.private_observer)

    def test_wait_success_requires_two_checks_of_same_document(self):
        results = [('not_ready', None), ('verified', 'one'), ('verified', 'two'), ('verified', 'two')]
        notify = Mock()
        with patch('original_engine.continuity.page_status', side_effect=results) as check:
            out = wait_for(
                self.task, dict(origin='https://example.com', expect='Ready'), announce=notify, interval=0.001
            )
        self.assertEqual(check.call_count, 4)
        notify.assert_called_once()
        self.assertTrue(out['success'])
        self.assertEqual(out['submits'], 0)

    def test_late_popup_requires_two_fresh_checks_without_resubmission(self):
        with (
            patch('original_engine.continuity.page_status', return_value=('verified', 'same')) as check,
            patch.object(self.task, 'popup', side_effect=[True, False]),
            patch.object(self.task.engine.surface, 'check',
                         side_effect=[None]),
        ):
            out = wait_for(self.task, dict(origin='https://example.com', expect='Ready'), interval=0)
        self.assertEqual(check.call_count, 4)
        self.assertTrue(out['success'])
        self.assertEqual(out['submits'], 0)
        self.assertEqual(self.task.phase, 'active')
        self.assertIsNone(self.relay.private_observer)

    def check_target_changed(self, change):
        self.task._tabs.add('peer')
        self.relay.owned_pages.add('peer')
        self.task._navigation['tab'] = 'https://example.com/'
        self.relay.manual_window = False
        with (
            patch('original_engine.continuity.page_status', return_value=('verified', 'doc')),
            patch.object(self.task.engine.surface, 'check', side_effect=change),
        ):
            out = wait_for(self.task, dict(origin='https://example.com', expect='Ready'), interval=0)
        self.assertFalse(out['success'])
        self.assertEqual(out['site_result'], 'unconfirmed')
        self.assertEqual(out['submits'], 0)
        return out

    def test_public_wait_loses_tab_at_final_check(self):
        out = self.check_target_changed(self.relay.owned_pages.remove)
        self.assertEqual(out.get('interrupted_target'), 'tab')
        self.assertEqual(self.task.phase, 'active')

    def test_public_wait_cannot_confirm_a_different_task_tab(self):
        out = self.check_target_changed(lambda _: setattr(self.task.engine, 'target', 'peer'))
        self.assertNotIn('interrupted_target', out)
        self.assertEqual(self.task.phase, 'unconfirmed')

    def check_popup_wait(self, *, before=False, pending=False):
        self.task.engine.target = 'popup'
        self.task.engine.proc = Mock()
        self.task._popup_chain = ['popup', 'tab']
        self.relay.manual_window = False
        self.relay.private_observer = None
        self.relay.owned_pages.add('popup')
        pages = self.relay._inventory.return_value
        pages.append(dict(type='page', targetId='popup', openerId='tab'))
        if pending:
            self.task.router.outstanding = Mock()

        def close(_):
            pages.pop()
            self.relay.owned_pages.remove('popup')

        if before:
            close(0)
        with (
            patch('original_engine.continuity.time.sleep', side_effect=close),
            self.assertRaisesRegex(EngineError, '^target_lost$'),
        ):
            wait_for(self.task, dict(origin='https://example.com', expect='Ready'))
        self.assertEqual(self.task.engine.target, 'popup')
        self.assertIsNone(self.relay.private_observer)
        if pending:
            self.assertEqual(self.task.phase, 'unconfirmed')
            return
        self.assertEqual(self.task.phase, 'active')
        with patch.object(self.task.engine, 'inspect', return_value=dict(target='tab', state={})):
            result = self.task.perform('inspect', target='tab')
        self.assertEqual(self.task.engine.target, 'tab')
        self.assertNotIn('site_result', result)

    def test_popup_closed_before_public_wait_leaves_opener_inspectable(self):
        self.check_popup_wait(before=True)

    def test_popup_closed_during_public_wait_leaves_opener_inspectable(self):
        self.check_popup_wait()

    def test_popup_lost_during_wait_never_clears_pending_effect(self):
        self.check_popup_wait(pending=True)

    def lost_during_wait(self, error, proof=None):
        self.task._navigation['tab'] = 'https://example.com/'
        self.relay.clients = set()
        self.relay.manual_window = False
        self.relay.private_residue = bool(self.task._private_binding)
        self.relay.wire.call.return_value = {'sessionId': 'observer'}
        with patch('original_engine.continuity.page_status', side_effect=EngineError(error)) as check:
            try:
                return wait_for(self.task, proof or dict(origin='https://example.com', expect='Ready'))
            finally:
                check.assert_called_once()
                self.assertFalse(self.relay.private_phase)
                self.assertFalse(self.task.lock.locked())

    def test_lost_public_wait_releases_observer_for_recovery_but_never_confirms(self):
        for reason in ('target_lost', 'relay_lost'):
            with self.subTest(reason=reason):
                result = self.lost_during_wait(reason)
                self.assertEqual(result['interrupted_target'], 'tab')
                self.assertFalse(result['success'])
                self.assertEqual(result['site_result'], 'unconfirmed')
                self.assertEqual(result['submits'], 0)
                self.assertEqual(self.task.phase, 'active')

    def test_lost_private_wait_never_permits_page_replacement(self):
        proof = self.protect()
        self.relay.private_phase = False
        with self.assertRaisesRegex(EngineError, 'target_lost'):
            self.lost_during_wait('target_lost', proof)
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.assertIsNotNone(self.task._private_binding)

    def test_lost_wait_with_pending_effect_stays_unconfirmed(self):
        self.task.router.outstanding = Mock()
        with self.assertRaisesRegex(EngineError, 'relay_lost'):
            self.lost_during_wait('relay_lost')
        self.assertEqual(self.task.phase, 'unconfirmed')

    def test_wait_expiry_never_replays(self):
        def expire(*args):
            self.now = 601
            return 'verified', 'tab'

        with patch('original_engine.continuity.page_status', side_effect=expire):
            out = wait_for(self.task, dict(origin='https://example.com', expect='Ready'))
        self.assertEqual(out['status'], 'expired')
        self.assertEqual(self.task.phase, 'unconfirmed')
        with self.assertRaisesRegex(EngineError, 'task_unconfirmed'), self.task.writer():
            self.fail()

    def expire_public_wait(self):
        def expire(*args):
            self.now += 10
            return 'not_ready', None

        self.relay.private_residue = False
        self.relay.kept_target = 'tab'
        with patch('original_engine.continuity.page_status', side_effect=expire):
            result = wait_for(self.task, dict(origin='https://example.com', expect='Ready', seconds=2))
        self.assertEqual(result['status'], 'expired')
        self.assertFalse(result['success'])
        self.assertEqual(result['submits'], 0)
        return result

    def test_inspect_after_public_timeout_resumes_only_from_the_same_clear_tab(self):
        result = self.expire_public_wait()
        engine = self.task.engine
        engine.proc = Mock()
        engine.inspect = Mock(return_value=dict(target='tab', state=dict(origin='https://example.com')))
        engine.inspect.return_value['state']['interruption'] = 'dialog_pending'
        self.task.perform('inspect')
        self.assertEqual(self.task.phase, 'unconfirmed')
        del engine.inspect.return_value['state']['interruption']
        with patch.object(self.task.router, 'outstanding', Mock()):
            self.task.perform('inspect')
            self.assertEqual(self.task.phase, 'unconfirmed')
        with patch.object(self.task, '_expired_public_wait', 'other'):
            self.task.perform('inspect')
            self.assertEqual(self.task.phase, 'unconfirmed')
        self.task.perform('inspect')
        self.assertEqual(self.task.phase, 'active')
        self.assertIsNone(self.task._expired_public_wait)
        self.assertEqual(result['site_result'], 'expired')

    def test_verified_read_after_public_timeout_allows_the_next_step(self):
        self.expire_public_wait()
        origin = 'https://example.com'
        self.task.engine.surface.check = Mock(return_value=None)
        self.task.router.page = Mock(return_value=dict(origin=origin, frame='main'))
        self.task.router._packages = Mock(return_value=[])
        self.task.engine.read_page = Mock(return_value=dict(status='verified', content='Example'))
        read = self.task.perform('act', intent=dict(origin=origin, action='read_page', effect='read'))
        self.assertEqual((read['status'], read['previous']), ('verified', 'unconfirmed'))
        self.assertEqual(self.task.phase, 'active')
        self.assertIsNone(self.task._expired_public_wait)

    def test_keep_after_public_wait_timeout_does_not_confirm_the_wait(self):
        self.expire_public_wait()
        self.assertFalse(self.task.hold('waiting'))
        self.assertFalse(self.task.hold('parked', target='other'))
        for obj, field in ((self.relay, 'private_residue'), (self.relay, 'private_phase'),
                           (self.task, '_private_binding'), (self.task, 'pending'),
                           (self.task.router, 'outstanding'), (self.task.router.decisions, 'pending')):
            with self.subTest(field=field), patch.object(obj, field, True):
                self.assertFalse(self.task.hold('parked', target='tab'))
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.assertTrue(self.task.hold('parked', target='tab'))
        self.assertTrue(self.task.can_detach())
        with patch.object(self.task.engine, 'resumable', return_value=True):
            self.assertTrue(self.task.resume('chat', 'parked'))
        self.task._uncertain()
        self.assertFalse(self.task.hold('parked', target='tab'))

    def test_timeout_never_releases_an_unconfirmed_private_wait(self):
        proof = self.protect()
        self.relay.private_phase = False
        self.relay.kept_target = 'tab'

        @contextmanager
        def scope(task, **kwargs):
            yield self.relay, 'sid', 'tab'

        def expire(*args):
            self.now += 10
            return 'not_ready', None

        with (patch('original_engine.continuity.private_page', scope),
              patch('original_engine.continuity.page_status', side_effect=expire)):
            result = wait_for(self.task, dict(proof, seconds=2))
        self.assertEqual(result['status'], 'expired')
        self.assertIsNotNone(self.task._private_binding)
        self.assertFalse(self.task.hold('parked', target='tab'))
        self.assertFalse(self.task.can_detach())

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

    def test_private_target_rechecked_under_writer_before_opening_form(self):
        from original_engine.channels import Channels

        channels = Channels(lambda: {}, Mock())
        spec = dict(origin='https://example.org', purpose='document', field='Note', kind='note')
        with self.assertRaisesRegex(EngineError, 'private_destination_changed'):
            channels.run(self.task, spec, platform='desktop', actor='', chat_id='', chat_type='',
                         expected_target='previous')
        self.relay.wire.call.assert_not_called()
        self.assertEqual(self.task.engine.target, 'tab')
        self.assertEqual(self.task.phase, 'active')

    def test_manual_completion_while_waiting_for_an_ordinary_private_field(self):
        from contextlib import nullcontext
        from original_engine.private_session import prompt

        spec = dict(origin='https://example.org', purpose='document', field='Note', kind='note')
        proof = dict(origin=spec['origin'], expect='Done')
        self.task.guard = Mock()
        self.task.engine.surface.check = Mock(return_value=None)

        def present(request):
            request.poll_site()
            self.assertEqual(request.status, 'site_changed')
            self.assertEqual(request.receive('owner', 'use', 'late'), 'inactive')
            return request.status

        with (
            patch('original_engine.private_session.private_page',
                  return_value=nullcontext((self.relay, 'sid', 'tab'))),
            patch('original_engine.private_session.BoundField') as bind,
            patch('original_engine.continuity.page_status', side_effect=[
                ('not_ready', 'form'), ('verified', 'done'), ('verified', 'done'), ('verified', 'done'),
            ]) as sample,
        ):
            bind.return_value.document = 'form'
            result = prompt(self.task, 'owner', spec, present, proof=proof)
        self.assertEqual((result['input_status'], result['site_result'], result['submits']),
                         ('not_used', 'verified', 0))
        self.assertEqual(sample.call_count, 4)
        for call in sample.call_args_list[1:]:
            self.assertIn('Note', call.args[-1]['protectedLabels'])
        bind.return_value.check.assert_not_called()
        self.assertIsNone(self.task.pending)

    def test_manual_completion_before_first_poll_leaves_reusable_field_empty(self):
        from contextlib import nullcontext
        from original_engine.private_session import prompt

        spec = dict(origin='https://example.org', purpose='document', field='Note', kind='note')
        proof = dict(origin=spec['origin'], expect='Done')
        self.relay.private_phase = True
        self.task.guard = Mock()
        self.task.engine.surface.check = Mock(return_value=None)
        with (
            patch('original_engine.private_session.private_page',
                  return_value=nullcontext((self.relay, 'sid', 'tab'))),
            patch('original_engine.private_session.BoundField') as bind,
            patch('original_engine.continuity.page_status', side_effect=[
                ('not_ready', 'form'), *[('verified', 'form')] * 4,
            ]),
        ):
            field = bind.return_value
            field.document = 'form'
            field.check.return_value = True  # Same empty control, even after the user's action.
            result = prompt(self.task, 'owner', spec, lambda r: r.receive('owner', 'use', 'late'), proof=proof)
        self.assertFalse(any(call.args for call in field.check.call_args_list))
        self.assertEqual((result['input_status'], result['site_result'], result['submits']),
                         ('not_used', 'verified', 0))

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
                        self.task.pause_epoch += 1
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
                        self.task.pause_epoch += 1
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

    def test_wait_is_capped_separately_and_timeout_is_final(self):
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

        def announced(_):
            self.now = 33

        with patch('original_engine.continuity.page_status', return_value=('not_ready', None)):
            result = observe_attached(self.task, self.relay, 'sid', bound_wait(base, 33), announce=announced)
        self.assertEqual(result['status'], 'expired')
        self.assertEqual(self.task.phase, 'unconfirmed')
        self.assertIsNone(self.task.observation_end)

    def test_display_origin_is_not_a_path_or_a_redirect(self):
        origin = 'https://reports.example.org'
        self.assertEqual(display_origin(origin + ':443/path?x=test#field'), origin)
        for url in ('http://example.org', 'https://test@reports.example.org', 'file:///tmp',
                    'https://example.org:invalid', 'https://[bad', 'about:blank'):
            self.assertIsNone(display_origin(url))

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

    def test_resume_existing_chrome_page_without_reopening_it(self):
        self.task.engine.surface.check = Mock(return_value=None)
        page = dict(frameTree={'frame': dict(id='f', loaderId='d', url='chrome://settings/')})
        wire = self.relay.wire
        wire.call.side_effect = [dict(sessionId='sid'), page, dict(executionContextId=10),
                                 dict(result=dict(value=True)), page, {}]
        self.assertTrue(self.task.engine.resumable('tab'))
        self.assertNotIn('Page.navigate', {call.args[0] for call in wire.call.call_args_list})

    def test_resume_distinguishes_a_blank_tab_from_a_transient_blank_frame(self):
        self.assertTrue(self.task.hold('parked'))
        frame = dict(frameTree={'frame': dict(id='f', loaderId='d', url='about:blank')})
        wire = self.relay.wire
        for url, ready in [('https://example.org/', False), ('about:blank', True)]:
            self.relay._inventory.return_value = [dict(type='page', targetId='tab', url=url)]
            wire.call.side_effect = [dict(sessionId='sid'), frame, dict(executionContextId=10),
                                     dict(result=dict(value=True)), frame, {}]
            self.assertEqual(self.task.resume('chat', 'parked'), ready)
            self.assertEqual(self.task.phase, 'active' if ready else 'parked')
            self.assertEqual(wire.call.call_args.args[0], 'Target.detachFromTarget')
        self.assertNotIn('Page.navigate', {call.args[0] for call in wire.call.call_args_list})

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
