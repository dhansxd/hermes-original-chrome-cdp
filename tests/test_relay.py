import concurrent.futures
from contextlib import contextmanager
import errno
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from websockets.sync.client import connect
from websockets.sync.server import serve

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import relay


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.session = relay.ChromeSession(Path('/fixture'), 'Default')
        self.addCleanup(self.session.close)
        self.wire = Mock(closed=False)
        self.session.wire = self.wire
        self.session.context = 'original-profile'
        self.session.owned = {'owned'}
        self.client, self.other = Mock(), Mock()
        self.session.clients = {self.client: {'page-sid': 'owned'}, self.other: {}}
        self.targets = [self.info('manual'), self.info('owned')]
        def call(method, params=None, sid=None, **kw):
            if method == 'Target.getTargets':
                return {'targetInfos': list(self.targets)}
            if method == 'Target.createTarget':
                self.targets.append(self.info('new'))
                return {'targetId': 'new'}
            if method == 'Target.attachToTarget':
                return {'sessionId': 'new-sid'}
            if method == 'Target.closeTarget':
                self.targets[:] = [t for t in self.targets if t['targetId'] != params['targetId']]
                return {'success': True}
            if method == 'Browser.getWindowForTarget':
                return {'windowId': 'window-' + params['targetId']}
            return {'native': True}
        self.wire.call.side_effect = call

    def info(self, target, opener=None, context='original-profile'):
        return {'targetId': target, 'type': 'page', 'browserContextId': context,
                'url': 'https://fixture.invalid', 'openerId': opener}

    def command(self, method, params=None, sid=None):
        return self.session.command(self.client, method, params or {}, sid)

    def test_dead_window_worker_does_not_leave_an_unusable_channel(self):
        session = self.session
        session.ledger, session.window_request = Mock(), ('name', 'owner', 'alias')
        session.channel = 'previous'
        with patch.object(relay.window_wire, 'available', return_value=True), \
             patch.object(relay.window_wire, 'join', side_effect=ConnectionRefusedError), \
             patch.object(relay.window_wire, 'start', return_value=('replacement', self.client)) as start:
            self.assertIs(session._connect_mac('unused'), self.client)
            start.assert_called_once_with(session.ledger.root, session.data, session.identity)
            self.assertEqual(session.channel, 'replacement')

    def test_discovery_only_contains_owned_targets_and_popups(self):
        self.targets += [self.info('popup', 'owned'), self.info('foreign-popup', 'manual'),
                         self.info('other-profile', 'owned', 'other-profile')]
        self.assertEqual({t['targetId'] for t in self.command('Target.getTargets')['targetInfos']}, {'owned', 'popup'})

    def test_independent_opener_is_not_proof_of_agent_action(self):
        self.session.ledger = object()
        for name in ('manual-link', 'child'):
            info = self.info(name, 'owned')
            self.targets.append(info)
            if name == 'child':
                self.session.dispatching['action'] = 'owned'
            self.session._event(dict(method='Target.targetCreated', params=dict(targetInfo=info)))
        self.session.dispatching.clear()
        self.assertEqual({t['targetId'] for t in self.session._inventory()}, {'owned', 'child'})
        self.assertTrue(self.session.close())
        self.assertEqual({t['targetId'] for t in self.targets}, {'manual', 'manual-link'})

    def test_independent_cleanup_detaches_a_requested_personal_tab(self):
        self.session.ledger = object()
        self.session.borrowed_pages.add('manual')
        self.session.owned.add('manual')
        self.session.owned_pages.update(('owned', 'manual'))
        self.assertEqual({t['targetId'] for t in self.session._inventory()}, {'owned', 'manual'})
        self.assertTrue(self.session.close())
        self.assertEqual([t['targetId'] for t in self.targets], ['manual'])
        closes = [c.args[1]['targetId'] for c in self.wire.call.call_args_list if c.args[0] == 'Target.closeTarget']
        self.assertEqual(closes, ['owned'])

    def test_late_popup_does_not_grant_manual_sibling(self):
        self.session.ledger = object()
        self.session.owned_pages.add('owned')
        for name, dispatch in (('child', True), ('manual-link', False)):
            info = self.info(name, 'owned')
            self.targets.append(info)
            if dispatch:
                self.session.dispatching['agent'] = 'owned'
            self.session._event(dict(method='Page.windowOpen', sessionId='page-sid',
                                     params=dict(userGesture=True, url=info['url'])))
            self.session.dispatching.clear()
            self.session._event(dict(method='Target.targetCreated', params=dict(targetInfo=info)))
        self.assertEqual(self.session.children, {'child': 'owned'})
        self.assertEqual(self.session.owned_pages, {'owned', 'child'})

    def test_nested_popup_survives_its_opener_closing_first(self):
        from original_engine.task import Identity, Task

        self.session.ledger = object()
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        task = Task(Identity(home, 'chat', 'work', 'local', 'Default'), sys.executable, self.session)
        task._tabs = {'owned'}
        task.engine.target = 'owned'
        task.engine.proc = Mock()
        task.engine.surface.check = Mock(return_value=None)

        def click(intent, active):
            for target, parent in [('middle', 'owned'), ('leaf', 'middle')]:
                page = self.info(target, parent)
                self.targets.append(page)
                self.session.dispatching['action'] = parent
                self.session._event(dict(method='Target.targetCreated', params=dict(targetInfo=page)))
            self.session.dispatching.clear()
            self.targets.append(self.info('manual-link', 'middle'))
            self.targets[:] = [t for t in self.targets if t['targetId'] != 'middle']
            self.session._event(dict(method='Target.targetDestroyed', params=dict(targetId='middle')))
            return dict(status='inactive')

        task.router.run = click
        result = task.perform('act', intent=dict(origin=self.targets[1]['url'], action='next',
                                                  label='Next', expect='Ready'))
        self.assertEqual(result['status'], 'child_pending')
        self.assertEqual(result['child_target'], 'leaf')
        task.engine.target = 'leaf'
        self.assertFalse(task.popup(selected_child=True))
        self.assertEqual(self.session.children, {'leaf': 'owned'})
        self.assertEqual(self.session.owned_pages, {'owned', 'leaf'})
        task.engine.target = 'owned'
        self.assertTrue(task.popup(selected_child=True))

    def test_nested_popup_survives_closures_missed_while_detached(self):
        from original_engine.task import Identity, Task

        session = self.session
        session.ledger = Mock()
        session._identity = Mock(return_value=dict(pid=22, started=10, endpoint='ws://unit'))
        record = dict(chrome=[22, 10], context=session.context, manual=False, target='leaf',
                      tabs=['owned', 'first', 'middle', 'leaf'],
                      children={'first': 'owned', 'middle': 'first', 'leaf': 'middle'})
        self.targets.extend([self.info('first', 'owned'), self.info('leaf', 'middle'),
                             self.info('manual-link', 'middle')])
        with patch.object(relay, 'consent_guard'), patch.object(session, '_connect_mac'), \
             patch.object(relay, 'Connection', return_value=self.wire):
            session.reconnect(record)
            self.assertEqual(session.children, {'first': 'owned', 'leaf': 'first'})
            self.assertEqual(record['children']['leaf'], 'middle')
            session.window_key = ('work', 'writer')
            self.targets[:] = [t for t in self.targets if t['targetId'] != 'first']
            session.reconnect_active()
        self.assertEqual(session.children, {'leaf': 'owned'})
        self.assertEqual(session.owned_pages, {'owned', 'leaf'})
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        task = Task(Identity(home, 'chat', 'work', 'local', 'Default'), sys.executable, session)
        task.resume_pages(record)
        task.engine.target = 'leaf'
        self.assertFalse(task.popup(selected_child=True))
        task.engine.target = 'owned'
        self.assertTrue(task.popup(selected_child=True))

    def test_multiple_delayed_popup_receipts_are_consumed_once_even_out_of_order(self):
        self.session.ledger = object()
        self.session.owned_pages.add('owned')
        def opened(url, manual=False):
            self.session._event(dict(method='Page.windowOpen', sessionId='page-sid',
                                     params=dict(userGesture=manual, url=url)))

        def created(name, url):
            info = dict(self.info(name, 'owned'), url=url)
            self.session._event(dict(method='Target.targetCreated', params=dict(targetInfo=info)))

        opened('first')
        opened('second')
        opened('first')
        created('b', 'second')
        created('a', 'first')
        created('c', 'first')
        created('other', 'first')
        self.assertEqual(self.session.children, {'a': 'owned', 'b': 'owned', 'c': 'owned'})
        self.assertFalse(self.session.opening)
        self.session._event(dict(method='Target.targetDestroyed', params=dict(targetId='a')))
        self.assertEqual(self.session.owned_pages, {'owned', 'b', 'c'})
        opened('pending')
        opened('pending', manual=True)
        created('manual', 'pending')
        self.assertNotIn('manual', self.session.owned_pages)

    def test_new_tab_remains_owned_if_chrome_opens_it_in_another_window(self):
        upstream = self.wire.call.side_effect

        def call(method, params=None, *args, **kwargs):
            if method == 'Page.getFrameTree':
                return {'frameTree': {'frame': {'id': 'frame'}}}
            if method == 'Page.createIsolatedWorld':
                return {'executionContextId': 1}
            if method == 'Runtime.evaluate' and 'window.open(' in params['expression']:
                marker = json.loads(params['expression'].split('window.open(')[1].split(',')[0])
                self.targets.append(dict(self.info('child', 'owned'), url=marker))
                return {'result': {'value': True}}
            return upstream(method, params, *args, **kwargs)

        self.wire.call.side_effect = call
        self.assertEqual(self.session._open_owned_tab('owned', 'about:blank'), {'targetId': 'child'})
        self.assertEqual({p['targetId'] for p in self.session._inventory()}, {'owned', 'child'})

    def test_foreign_attach_close_activate_are_refused_before_forwarding(self):
        for method in ('Target.attachToTarget', 'Target.closeTarget', 'Target.activateTarget'):
            with self.assertRaisesRegex(RuntimeError, 'does not belong'):
                self.command(method, {'targetId': 'manual'})
            self.assertFalse(any(c.args[0] == method for c in self.wire.call.call_args_list))

    def test_device_change_while_waiting_to_close_keeps_tab_until_cleanup(self):
        @contextmanager
        def delayed_close(*args):
            self.session.check_device = Mock(side_effect=RuntimeError('device changed'))
            yield

        with patch('relay.consent_guard', delayed_close), self.assertRaisesRegex(RuntimeError, 'device changed'):
            self.command('Target.closeTarget', {'targetId': 'owned'})
        self.assertEqual([t['targetId'] for t in self.targets], ['manual', 'owned'])
        self.assertTrue(self.session.close())
        self.assertEqual([t['targetId'] for t in self.targets], ['manual'])

    def change_after_reply(self, boundary):
        send = self.wire.call.side_effect

        def change(method, *args, **kwargs):
            result = send(method, *args, **kwargs)
            if method == boundary:
                self.session.check_device = Mock(side_effect=RuntimeError('device changed'))
            return result

        self.wire.call.side_effect = change

    def test_late_target_info_is_not_released_to_a_different_device(self):
        self.change_after_reply('Target.getTargetInfo')
        with self.assertRaisesRegex(RuntimeError, 'device changed'):
            self.command('Target.getTargetInfo', {'targetId': 'owned'})

    def test_late_window_bounds_are_not_released_to_a_different_device(self):
        self.change_after_reply('Browser.getWindowBounds')
        with self.assertRaisesRegex(RuntimeError, 'device changed'):
            self.command('Browser.getWindowBounds', {'windowId': 'window-owned'})

    def test_late_attachment_is_detached_without_registering_it_or_following_children(self):
        self.change_after_reply('Target.attachToTarget')
        with self.assertRaisesRegex(RuntimeError, 'device changed'):
            self.command('Target.attachToTarget', {'targetId': 'owned'})
        self.assertNotIn('new-sid', self.session.clients[self.client])
        self.assertFalse(any(c.args[0] == 'Target.setAutoAttach' for c in self.wire.call.call_args_list))
        self.wire.call.assert_called_with('Target.detachFromTarget', {'sessionId': 'new-sid'}, timeout=2)

    def test_retained_task_with_closed_anchor_can_resume_its_surviving_popup(self):
        self.targets.append(self.info('popup', 'owned'))
        self.session.ready = True
        self.session.kept_target = 'owned'
        self.session._inventory()
        self.targets.pop(1)
        self.session._event({'method': 'Target.targetDestroyed', 'params': {'targetId': 'owned'}})
        self.assertTrue(self.session.kept_window_exists())
        self.assertEqual(self.session.kept_target, 'popup')
        self.targets.pop()
        self.session._event({'method': 'Target.targetDestroyed', 'params': {'targetId': 'popup'}})
        self.assertFalse(self.session.kept_window_exists())

    def test_page_commands_remain_native(self):
        params = {'expression': 'document.querySelector("widget").shadowRoot.innerHTML', 'returnByValue': True}
        self.assertEqual(self.command('Runtime.evaluate', params, 'page-sid'), {'native': True})
        self.wire.call.assert_called_with('Runtime.evaluate', params, 'page-sid', timeout=None)
        with self.assertRaisesRegex(RuntimeError, 'does not belong'):
            self.session.command(self.other, 'Runtime.evaluate', params, 'page-sid')

    def test_new_tab_is_opened_from_its_owning_page(self):
        with patch.object(self.session, '_open_owned_tab', return_value={'targetId': 'child'}) as new_tab:
            result = self.command('Target.createTarget', {'url': 'about:blank', 'background': True})
        new_tab.assert_called_once_with('owned', 'about:blank')
        self.assertEqual(result, {'targetId': 'child'})
        self.assertFalse(any(c.args[0] == 'Target.createTarget' for c in self.wire.call.call_args_list))

    def test_mirrored_native_keyboard_codes_are_normalized_without_mutating_the_request(self):
        for kind in ('rawKeyDown', 'keyDown', 'char', 'keyUp'):
            with self.subTest(kind=kind):
                params = {'type': kind, 'key': 'a', 'code': 'KeyA', 'modifiers': 4,
                          'windowsVirtualKeyCode': 65, 'nativeVirtualKeyCode': 65}
                expected = {key: value for key, value in params.items() if key != 'nativeVirtualKeyCode'}
                self.command('Input.dispatchKeyEvent', params, 'page-sid')
                self.wire.call.assert_called_with('Input.dispatchKeyEvent', expected, 'page-sid', timeout=None)
                self.assertEqual(params['nativeVirtualKeyCode'], 65)

    def test_explicit_native_and_renderer_keyboard_encodings_are_preserved(self):
        for codes in ({'windowsVirtualKeyCode': 65, 'nativeVirtualKeyCode': 0},
                      {'windowsVirtualKeyCode': 65}, {'nativeVirtualKeyCode': 0}, {}):
            with self.subTest(codes=codes):
                params = {'type': 'keyDown', 'key': 'a', 'code': 'KeyA', **codes}
                self.command('Input.dispatchKeyEvent', params, 'page-sid')
                self.wire.call.assert_called_with('Input.dispatchKeyEvent', params, 'page-sid', timeout=None)

    def test_keyboard_normalization_requires_an_owned_page_attachment(self):
        params = {'type': 'keyUp', 'key': 'a', 'modifiers': 4,
                  'windowsVirtualKeyCode': 65, 'nativeVirtualKeyCode': 65}
        with self.assertRaisesRegex(RuntimeError, 'does not belong'):
            self.session.command(self.other, 'Input.dispatchKeyEvent', params, 'page-sid')
        self.assertFalse(any(c.args[0] == 'Input.dispatchKeyEvent' for c in self.wire.call.call_args_list))

    def startup_page(self):
        self.session.initial_target = 'owned'
        next(t for t in self.targets if t['targetId'] == 'owned')['url'] = 'about:blank'

    def test_initial_blank_creation_hands_off_the_owned_startup_page(self):
        self.startup_page()
        result = self.command('Target.createTarget', {'url': 'about:blank', 'background': True})
        self.assertEqual(result, {'targetId': 'owned'})
        self.assertIsNone(self.session.initial_target)
        self.assertFalse(any(c.args[0] == 'Target.createTarget' for c in self.wire.call.call_args_list))

    def test_startup_page_handoff_is_consumed_once(self):
        new_tab = self.enterContext(patch.object(self.session, '_open_owned_tab', return_value={'targetId': 'new'}))
        self.startup_page()
        self.assertEqual(self.command('Target.createTarget', {'url': 'about:blank'}), {'targetId': 'owned'})
        self.assertEqual(self.command('Target.createTarget', {'url': 'about:blank'}), {'targetId': 'new'})
        new_tab.assert_called_once_with('owned', 'about:blank')

    def test_navigated_or_missing_startup_page_is_not_reused(self):
        self.enterContext(patch.object(self.session, '_open_owned_tab', return_value={'targetId': 'new'}))
        for target in ('owned', 'missing'):
            with self.subTest(target=target):
                self.session.initial_target = target
                self.assertEqual(self.command('Target.createTarget', {'url': 'about:blank'}), {'targetId': 'new'})
                self.assertIsNone(self.session.initial_target)

    def test_explicit_target_options_do_not_claim_the_startup_page(self):
        for params in ({'newWindow': True}, {'hidden': True}, {'forTab': True},
                       {'width': 800}):
            with self.subTest(params=params):
                self.startup_page()
                self.assertEqual(self.command('Target.createTarget', {'url': 'about:blank', **params}),
                                 {'targetId': 'new'})
                self.assertIsNone(self.session.initial_target)

    def test_concurrent_initial_creates_handoff_the_startup_page_once(self):
        new_tab = self.enterContext(patch.object(self.session, '_open_owned_tab', return_value={'targetId': 'new'}))
        self.startup_page()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.command, 'Target.createTarget', {'url': 'about:blank'})
                       for _ in range(2)]
            targets = {future.result()['targetId'] for future in futures}
        self.assertEqual(targets, {'owned', 'new'})
        new_tab.assert_called_once_with('owned', 'about:blank')

    def test_startup_handoff_cleanup_preserves_the_manual_page(self):
        self.startup_page()
        self.command('Target.createTarget', {'url': 'about:blank'})
        self.assertTrue(self.session.close())
        self.assertEqual([t['targetId'] for t in self.targets], ['manual'])

    def profile_refusal(self):
        self.session.identity = {'pid': 42, 'started': 1, 'endpoint': 'ws://fixture'}
        self.session.seed_url = 'file:///fixture/unique-seed.html'
        original = self.wire.call.side_effect

        def call(method, params=None, sid=None, **kwargs):
            if method == 'Target.createTarget':
                raise relay.CDPError({'code': -32000,
                    'message': 'Failed to find browser context with id original-profile'})
            if method == 'Page.navigate':
                next(t for t in self.targets if t['targetId'] == 'native-new')['url'] = params['url']
            return original(method, params, sid, **kwargs)

        self.wire.call.side_effect = call

        def launch(*args):
            self.targets.append(dict(self.info('native-new'), url=self.session.seed_url))
        return launch

    def test_context_refusal_opens_exact_profile_window_and_owns_it(self):
        launch = self.profile_refusal()
        with patch('relay.startup.endpoint_identity', return_value=self.session.identity), \
                patch('relay.startup.notify_running_chrome', side_effect=launch) as notify:
            result = self.command('Target.createTarget', {'url': 'https://fixture.invalid/requested', 'newWindow': True})
        self.assertEqual(result, {'targetId': 'native-new'})
        self.assertIn('native-new', self.session.owned)
        arguments = notify.call_args.args[2]
        self.assertIn('--profile-directory=Default', arguments)
        self.assertEqual(arguments[-2:], ['--new-window', self.session.seed_url])
        self.assertEqual(notify.call_args.args[1], (42, 1))
        self.assertEqual(next(t for t in self.targets if t['targetId'] == 'native-new')['url'],
                         'https://fixture.invalid/requested')

    def test_other_native_errors_do_not_launch_profile_windows(self):
        self.profile_refusal()
        original = self.wire.call.side_effect

        def call(method, *args, **kwargs):
            if method == 'Target.createTarget':
                raise relay.CDPError({'code': -32000, 'message': 'Different error'})
            return original(method, *args, **kwargs)

        self.wire.call.side_effect = call
        with patch('relay.startup.notify_running_chrome') as notify:
            with self.assertRaisesRegex(relay.CDPError, 'Different error'):
                self.command('Target.createTarget')
        notify.assert_not_called()

    def test_changed_browser_identity_is_rejected_before_window_launch(self):
        self.profile_refusal()
        with patch('relay.startup.endpoint_identity', return_value={'pid': 99}), \
                patch('relay.startup.notify_running_chrome') as notify:
            with self.assertRaisesRegex(RuntimeError, 'identity changed'):
                self.command('Target.createTarget')
        notify.assert_not_called()

    def test_pending_profile_window_is_discovered_without_another_create(self):
        self.profile_refusal()
        self.targets.append(dict(self.info('pending'), url=self.session.seed_url))
        with patch('relay.startup.notify_running_chrome') as notify:
            with self.assertRaisesRegex(RuntimeError, 'original pending'):
                self.command('Target.createTarget')
        self.assertIn('pending', self.session.owned)
        notify.assert_not_called()
        self.assertFalse(any(c.args[0] == 'Target.createTarget' for c in self.wire.call.call_args_list))

    def test_unacknowledged_profile_window_is_retained_for_cleanup(self):
        launch = self.profile_refusal()

        def uncertain(*args):
            launch(*args)
            raise RuntimeError('Acknowledgement lost')

        with patch('relay.startup.endpoint_identity', return_value=self.session.identity), \
                patch('relay.startup.notify_running_chrome', side_effect=uncertain) as notify:
            with self.assertRaisesRegex(RuntimeError, 'Acknowledgement lost'):
                self.command('Target.createTarget')
            self.assertIn('native-new', {t['targetId'] for t in self.command('Target.getTargets')['targetInfos']})
            with self.assertRaisesRegex(RuntimeError, 'original pending'):
                self.command('Target.createTarget')
        self.assertEqual(notify.call_count, 1)
        self.assertTrue(self.session.close())
        self.assertEqual([t['targetId'] for t in self.targets], ['manual'])

    def test_different_profile_window_is_owned_for_cleanup_before_rejection(self):
        self.profile_refusal()

        def different(*args):
            self.targets.append(dict(self.info('native-new', context='different-profile'), url=self.session.seed_url))

        with patch('relay.startup.endpoint_identity', return_value=self.session.identity), \
                patch('relay.startup.notify_running_chrome', side_effect=different):
            with self.assertRaisesRegex(RuntimeError, 'different or ambiguous'):
                self.command('Target.createTarget')
        self.assertIn('native-new', self.session.owned)
        self.assertFalse(any(c.args[0] == 'Page.navigate' for c in self.wire.call.call_args_list))

    def test_profile_window_bounds_and_state_are_applied_to_the_owned_window(self):
        launch = self.profile_refusal()
        with patch('relay.startup.endpoint_identity', return_value=self.session.identity), \
                patch('relay.startup.notify_running_chrome', side_effect=launch):
            self.command('Target.createTarget', {'url': 'about:blank', 'width': 800,
                                                'height': 600, 'windowState': 'minimized'})
        bounds = [c.args[1] for c in self.wire.call.call_args_list if c.args[0] == 'Browser.setWindowBounds']
        self.assertEqual(bounds, [
            {'windowId': 'window-native-new', 'bounds': {'width': 800, 'height': 600}},
            {'windowId': 'window-native-new', 'bounds': {'windowState': 'minimized'}}])

    def test_profile_replacement_is_rejected_before_native_window_creation(self):
        self.profile_refusal()
        self.session.profile_identity = ('original',)
        with patch('relay.startup.endpoint_identity', return_value=self.session.identity), \
                patch('relay.get_profile', return_value=Mock(identity=('replacement',))), \
                patch('relay.startup.notify_running_chrome') as notify:
            with self.assertRaisesRegex(RuntimeError, 'profile was replaced'):
                self.command('Target.createTarget')
        notify.assert_not_called()

    def test_device_changed_during_native_lookup_does_not_dispatch_another_window(self):
        self.profile_refusal()

        def changed():
            self.session.check_device = Mock(side_effect=RuntimeError('device changed'))
            return self.session.identity

        with (
            patch.object(self.session, '_identity', side_effect=changed),
            patch('relay.startup.notify_running_chrome') as notify,
            self.assertRaisesRegex(RuntimeError, 'device changed'),
        ):
            self.command('Target.createTarget', {'newWindow': True})
        notify.assert_not_called()
        self.assertEqual([t['targetId'] for t in self.targets], ['manual', 'owned'])

    def test_late_profile_change_retains_blank_window_but_never_navigates(self):
        launch = self.profile_refusal()

        def changed(*args):
            launch(*args)
            self.session.check_device = Mock(side_effect=RuntimeError('profile changed'))

        with (
            patch('relay.startup.endpoint_identity', return_value=self.session.identity),
            patch('relay.startup.notify_running_chrome', side_effect=changed) as notify,
            self.assertRaisesRegex(RuntimeError, 'profile changed'),
        ):
            self.command('Target.createTarget', {'newWindow': True, 'url': 'https://fixture.invalid/job'})
        notify.assert_called_once()
        self.assertFalse(any(c.args[0] == 'Page.navigate' for c in self.wire.call.call_args_list))
        self.assertIn('native-new', self.session.owned_pages)
        self.assertTrue(self.session.close())
        self.assertEqual([t['targetId'] for t in self.targets], ['manual'])

    def test_window_changed_after_lookup_cannot_receive_bounds_or_state(self):
        launch = self.profile_refusal()
        self.change_after_reply('Browser.getWindowForTarget')
        with (
            patch('relay.startup.endpoint_identity', return_value=self.session.identity),
            patch('relay.startup.notify_running_chrome', side_effect=launch),
            self.assertRaisesRegex(RuntimeError, 'device changed'),
        ):
            self.command('Target.createTarget', {'width': 800, 'windowState': 'minimized'})
        self.assertFalse(any(c.args[0] == 'Browser.setWindowBounds' for c in self.wire.call.call_args_list))

    def test_windows_bootstrap_rechecks_binding_before_consuming_initial_page(self):
        self.startup_page()
        self.session.desktop = Mock()
        inventory = self.session._inventory

        def changed():
            targets = inventory()
            self.session.check_device = Mock(side_effect=RuntimeError('device changed'))
            return targets

        with (
            patch.object(self.session, '_inventory', side_effect=changed),
            self.assertRaisesRegex(RuntimeError, 'device changed'),
        ):
            self.command('Target.createTarget', {'url': 'about:blank'})
        self.assertEqual(self.session.initial_target, 'owned')
        self.session.desktop.launch.assert_not_called()

    def test_special_target_modes_preserve_the_original_protocol_error(self):
        self.profile_refusal()
        with patch('relay.startup.notify_running_chrome') as notify:
            for field in ('hidden', 'forTab', 'enableBeginFrameControl'):
                with self.assertRaises(relay.CDPError):
                    self.command('Target.createTarget', {field: True})
        notify.assert_not_called()

    def test_owned_window_activation_preserves_manual_focus(self):
        self.assertEqual(self.command('Target.activateTarget', {'targetId': 'owned'}), {})
        self.assertEqual(self.command('Page.bringToFront', sid='page-sid'), {})
        forwarded = [call.args[0] for call in self.wire.call.call_args_list]
        self.assertNotIn('Target.activateTarget', forwarded)
        self.assertNotIn('Page.bringToFront', forwarded)

    def test_independent_activation_reaches_chrome_for_owned_tabs_only(self):
        self.session.independent = True
        self.assertEqual(self.command('Target.activateTarget', {'targetId': 'owned'}), {'native': True})
        self.assertEqual(self.command('Page.bringToFront', sid='page-sid'), {'native': True})
        with self.assertRaises(RuntimeError):
            self.command('Target.activateTarget', {'targetId': 'manual'})
        with self.assertRaises(RuntimeError):
            self.command('Page.bringToFront', sid='other')
        forwarded = [c.args[0] for c in self.wire.call.call_args_list]
        self.assertEqual(forwarded.count('Target.activateTarget'), 1)
        self.assertEqual(forwarded.count('Page.bringToFront'), 1)

    def test_only_confirmed_owned_cli_closes_are_observed(self):
        self.session.independent = True
        with self.assertRaises(RuntimeError):
            self.command('Target.closeTarget', {'targetId': 'manual'})
        self.assertEqual(self.session.cli_closed, set())
        self.command('Target.closeTarget', {'targetId': 'owned'})
        self.assertEqual(self.session.cli_closed, {'owned'})

    def test_temporary_focus_only_accepts_a_task_owned_tab(self):
        with patch.dict(os.environ, BU_CDP_WS=self.session.url):
            with self.assertRaisesRegex(relay.CDPError, 'does not belong'):
                with relay.temporary_focus(lambda: {'targetId': 'manual'}):
                    self.fail('Reached a tab outside this task')

    def test_focus_disconnect_does_not_replace_an_interruption(self):
        upstream = self.wire.call.side_effect
        detached = threading.Event()

        def call(method, params=None, sid=None, **kwargs):
            if method == 'Runtime.evaluate':
                return {'result': {'value': 'hidden'}}
            if method == 'Target.detachFromTarget' and params['sessionId'] == 'new-sid':
                detached.set()
            return upstream(method, params, sid, **kwargs)

        self.wire.call.side_effect = call
        with patch.dict(os.environ, BU_CDP_WS=self.session.url):
            with self.assertRaises(KeyboardInterrupt):
                with relay.temporary_focus(lambda: {'targetId': 'owned'}):
                    with self.session.lock:
                        client, = [ws for ws, sessions in self.session.clients.items() if 'new-sid' in sessions]
                    client.close()
                    self.assertTrue(detached.wait(2))
                    raise KeyboardInterrupt

    def test_create_queued_before_cleanup_cannot_leave_a_late_window(self):
        entered, release = threading.Event(), threading.Event()
        original_guard = relay.consent_guard

        @contextmanager
        def delayed_guard(*args, **kwargs):
            if threading.current_thread() is creator:
                entered.set()
                self.assertTrue(release.wait(3))
            with original_guard(*args, **kwargs):
                yield

        errors = []

        def create():
            try:
                self.command('Target.createTarget', {'url': 'about:blank'})
            except RuntimeError as error:
                errors.append(str(error))

        creator = threading.Thread(target=create)
        try:
            with patch('relay.consent_guard', side_effect=delayed_guard):
                creator.start()
                self.assertTrue(entered.wait(3))
                self.assertTrue(self.session.close())
                release.set()
                creator.join(3)
                self.assertFalse(creator.is_alive())
            self.assertEqual(errors, ['Browser session is closed.'])
            self.assertEqual([target['targetId'] for target in self.targets], ['manual'])
            self.assertFalse(self.session.owned)
        finally:
            release.set()
            creator.join(3)

    def test_cleanup_includes_window_creation_already_in_flight(self):
        entered, release = threading.Event(), threading.Event()
        original_call = self.wire.call.side_effect
        results = {}

        def call(method, *args, **kwargs):
            if method == 'Target.createTarget':
                entered.set()
                self.assertTrue(release.wait(3))
            return original_call(method, *args, **kwargs)

        creator = threading.Thread(target=lambda: results.update(created=self.command('Target.createTarget')))
        closer = threading.Thread(target=lambda: results.update(closed=self.session.close()))
        try:
            self.wire.call.side_effect = call
            creator.start()
            self.assertTrue(entered.wait(3))
            closer.start()
            deadline = time.monotonic() + 2
            while not self.session.closed and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(self.session.closed)
            release.set()
            creator.join(3)
            closer.join(3)
            self.assertFalse(creator.is_alive() or closer.is_alive())
            self.assertEqual(results, {'created': {'targetId': 'new'}, 'closed': True})
            self.assertEqual([target['targetId'] for target in self.targets], ['manual'])
            self.assertFalse(self.session.owned)
        finally:
            release.set()
            creator.join(3)
            if closer.ident is not None:
                closer.join(3)

    def test_closed_endpoint_refuses_late_client_registration(self):
        self.assertTrue(self.session.close())
        late = Mock()
        late.request.path = self.session.path
        self.session._client(late)
        late.close.assert_called_once_with(1001, 'Browser session is closed.')
        self.assertNotIn(late, self.session.clients)

    def test_browser_wide_shutdown_and_foreign_windows_are_refused(self):
        for method in ('Browser.close', 'Browser.setDownloadBehavior', 'Network.clearBrowserCookies'):
            with self.assertRaises(RuntimeError):
                self.command(method, sid='page-sid')
        with self.assertRaises(RuntimeError):
            self.command('Browser.setWindowBounds', {'windowId': 'manual-window'})

    def test_frame_auto_attachment_is_owned_and_events_are_private(self):
        event = {'method': 'Target.attachedToTarget', 'sessionId': 'page-sid',
                 'params': {'sessionId': 'frame-sid', 'targetInfo': {'targetId': 'frame', 'type': 'iframe'}}}
        self.session._event(event)
        self.assertIn('frame-sid', self.session.clients[self.client])
        self.client.send.assert_called_once()
        self.other.send.assert_not_called()
        self.command('Runtime.evaluate', {'expression': 'document.title'}, 'frame-sid')

    def test_cleanup_preserves_manual_target_and_never_quits_chrome(self):
        self.targets.append(self.info('popup', 'owned'))
        self.assertTrue(self.session.close())
        self.assertEqual([t['targetId'] for t in self.targets], ['manual'])
        self.assertFalse(any(c.args[0] == 'Browser.close' for c in self.wire.call.call_args_list))

    def test_cleanup_closes_a_popup_created_by_an_owned_page_during_close(self):
        dispatch = self.wire.call.side_effect

        def open_popup_after_close(method, params=None, *args, **kwargs):
            result = dispatch(method, params, *args, **kwargs)
            if method == 'Target.closeTarget' and params['targetId'] == 'owned':
                self.targets.append(self.info('late-popup', 'owned'))
            return result

        self.wire.call.side_effect = open_popup_after_close
        self.assertTrue(self.session.close())
        self.assertEqual([target['targetId'] for target in self.targets], ['manual'])

    def test_cleanup_confirms_closed_tab_while_site_service_worker_lives_on(self):
        worker = {**self.info('site-worker'), 'type':'service_worker'}
        self.targets.append(worker)
        self.session._event({'method':'Target.attachedToTarget', 'sessionId':'page-sid',
                             'params':{'sessionId':'worker-sid', 'targetInfo':worker}})
        self.assertTrue(self.session.close())
        self.assertEqual({row['targetId'] for row in self.targets}, {'manual', 'site-worker'})

    def test_keep_window_refuses_attached_worker_and_preserves_page(self):
        import plugin
        provider = plugin.ChromeProvider()
        self.addCleanup(provider.unload)
        owner = ('task', 'chat', 'chat')
        provider.profile_choices['work'] = plugin.SessionProfile(owner, browser_name='work')
        provider.profile_routes['work'] = 'work'
        provider.owners['work'] = owner
        self.session.cache_key = 'bu-named-work'
        self.session.ready = True
        provider.sessions['fixture'] = self.session
        self.addCleanup(provider.sessions.clear)
        worker = {**self.info('worker'), 'type': 'service_worker'}
        self.session._inventory()
        self.session._event({'method': 'Target.attachedToTarget', 'sessionId': 'page-sid',
                             'params': {'sessionId': 'worker-sid', 'targetInfo': worker}})
        self.assertIn('worker', self.session.owned)

        def keep(target):
            return provider.profiles(dict(action='keep_window', session='work', target=target),
                                     task_id='task', session_id='chat')

        with patch.object(self.session, '_inventory', side_effect=AssertionError('Unexpected page lookup')):
            self.assertTrue(keep('owned')['success'])
            self.assertFalse(keep('worker')['success'])
            self.assertEqual(self.session.kept_target, 'owned')
        self.session._event({'method': 'Target.targetDestroyed', 'params': {'targetId': 'owned'}})
        self.targets = [worker]
        self.assertFalse(self.session.kept_window_exists())

    def test_start_failure_stays_a_cdp_error_on_the_same_endpoint(self):
        session = relay.ChromeSession(Path('/fixture'), 'Default')
        self.addCleanup(session.close)
        with patch('relay.startup.launch', side_effect=RuntimeError('fixture startup failure')) as launch:
            with connect(session.url, proxy=None) as ws:
                for identifier in (1, 2):
                    ws.send(json.dumps({'id': identifier, 'method': 'Target.getTargets'}))
                    self.assertIn('fixture startup failure', json.loads(ws.recv())['error']['message'])
            self.assertEqual(launch.call_count, 1)
        self.assertTrue(session.close(cleanup_wire=self.wire))

    def test_rejected_handshake_cleanup_is_not_falsely_reported_as_complete(self):
        session = relay.ChromeSession(Path('/fixture'), 'Default')
        session.seed_url = 'file:///exact-session-seed.html'
        self.assertFalse(session.close())
        self.assertFalse(session.close())
        seed = dict(self.info('failed-start'), url=session.seed_url)
        self.targets.append(seed)
        self.assertTrue(session.close(cleanup_wire=self.wire))
        self.assertEqual({t['targetId'] for t in self.targets}, {'manual', 'owned'})

    def test_failed_start_without_cdp_closes_only_its_exact_seed_tab(self):
        session=relay.ChromeSession(Path('/fixture'),'Default')
        self.addCleanup(session.close)
        session.identity={'pid':42,'started':1}
        session.seed_url='file:///fixture/owned-start.html'
        session.seed_title='Hermes browser session fixture'
        with patch('relay.startup.process_alive',return_value=True), \
                patch('relay.startup.close_seed_tab',return_value=True) as close:
            self.assertTrue(session.close())
        close.assert_called_once_with(session.data,session.identity,
                                      'file:///fixture/owned-start.html',session.seed_title)

    def test_rejected_local_chrome_identity_before_dispatch_does_not_leave_cleanup_pending(self):
        session = relay.ChromeSession(Path('/fixture'), 'Default')
        self.addCleanup(session.close)
        process = Mock(pid=42)
        process.name.return_value = 'Google Chrome'
        process.as_dict.return_value = {
            'name': 'Google Chrome', 'exe': '/fixture/Chrome',
            'cmdline': ['--user-data-dir=/fixture'], 'create_time': 1,
        }
        with patch('psutil.process_iter', return_value=[process]), \
                patch('relay.startup.gui_identity', return_value=(501, 77)), \
                patch('relay.startup.chrome_executable', return_value=False), \
                patch('relay.startup.notify_running_chrome') as notify, \
                patch('relay.startup.subprocess.run') as launch, \
                patch('relay.startup.endpoint_identity', side_effect=ValueError('no CDP')) as cdp:
            with self.assertRaisesRegex(RuntimeError, 'Chrome destination mismatch'):
                session._start()
            self.assertTrue(session.close())
        notify.assert_not_called()
        launch.assert_not_called()
        cdp.assert_not_called()
        self.assertIsNone(session.seed_url)

    def test_same_session_can_try_again_after_the_profile_notice_clears(self):
        session = relay.ChromeSession(Path('/fixture'), 'Default')
        self.addCleanup(session.close)
        notice = relay.startup.ChromeProfileNotice('profile error')
        with patch('relay.startup.launch', side_effect=notice):
            with self.assertRaises(relay.startup.ChromeProfileNotice):
                session._start()
        self.assertIsNone(session.seed_url)
        self.assertIsNone(session.seed_dir)
        with patch('relay.startup.launch', side_effect=relay.startup.ChromeLaunchNotDispatched('new attempt')) as launch:
            with self.assertRaisesRegex(RuntimeError, 'new attempt'):
                session._start()
        launch.assert_called_once()

    def test_unacknowledged_launch_retains_verified_identity_for_exact_seed_cleanup(self):
        session = relay.ChromeSession(Path('/fixture'), 'Default')
        self.addCleanup(session.close)
        identity = {'pid': 42, 'started': 1, 'endpoint': 'ws://fixture'}
        with patch('relay.startup.launch', side_effect=RuntimeError('unconfirmed startup')), \
                patch('relay.startup.endpoint_identity', return_value=identity):
            with self.assertRaisesRegex(RuntimeError, 'unconfirmed startup'):
                session._start()
        self.assertEqual(session.identity, identity)
        with patch('relay.startup.process_alive', return_value=True), \
                patch('relay.startup.close_seed_tab', return_value=True) as close:
            self.assertTrue(session.close())
        self.assertEqual(close.call_args.args[1], identity)
        self.assertEqual(close.call_args.args[3], session.seed_title)

    def test_disconnected_browser_cleanup_requires_process_exit_proof(self):
        self.session.identity = {'pid': 42, 'started': 1}
        self.wire.closed = True
        with patch('relay.startup.process_alive', return_value=True):
            self.assertFalse(self.session.close())
        with patch('relay.startup.process_alive', return_value=False):
            self.assertTrue(self.session.close())

    def test_mac_cleanup_reconnects_and_leaves_peer_windows_alone(self):
        identity = {'pid': 42, 'started': 1, 'endpoint': 'ws://fixture'}
        self.session.identity = identity
        self.targets += [self.info('child', 'owned'), self.info('peer')]
        self.wire.closed = True
        recovered = Mock(closed=False)
        recovered.call.side_effect = self.wire.call.side_effect
        with patch('relay.startup.process_alive', return_value=True), \
                patch('relay.startup.endpoint_identity', return_value=identity), \
                patch('relay.connect_with_consent') as attach, \
                patch('relay.Connection', return_value=recovered):
            self.assertTrue(self.session.close())
        self.assertEqual(attach.call_args.args[:2], (identity['endpoint'], self.session.data))
        self.assertEqual({target['targetId'] for target in self.targets}, {'manual', 'peer'})
        recovered.close.assert_called_once()

    def test_windows_cleanup_refetches_identity_after_unacknowledged_startup(self):
        desktop = Mock(guard_key=Path('/fixture-windows'))
        seed = 'data:text/plain,Hermes-Chrome-' + 'c' * 32
        identity = {'pid': 15, 'started': 8}
        desktop.seed.return_value = seed
        desktop.launch.side_effect = RuntimeError('startup reply lost')
        desktop.identity.side_effect = [RuntimeError('SSH unavailable'), identity]
        desktop.close_seed.side_effect = lambda current, marker: (current, marker) == (identity, seed)
        session = relay.ChromeSession(Path('/fixture'), 'Default', desktop=desktop)

        with self.assertRaisesRegex(RuntimeError, 'startup reply lost'):
            session._start()
        self.assertIsNone(session.identity)
        self.assertTrue(session.close())
        desktop.close_seed.assert_called_once_with(identity, seed)
        desktop.connect_cleanup.assert_not_called()

    def test_windows_cleanup_reconnects_to_the_same_process_and_closes_only_owned_targets(self):
        desktop = Mock(guard_key=self.session.data)
        identity = {'pid': 15, 'started': 8}
        desktop.identity.return_value = identity
        desktop.process_alive.return_value = True
        self.session.desktop = desktop
        self.session.identity = identity
        self.targets += [self.info('owned-popup', 'owned'), self.info('other-agent')]
        self.wire.closed = True
        recovered = Mock(closed=False)
        recovered.call.side_effect = self.wire.call.side_effect
        with patch('relay.Connection', return_value=recovered):
            self.assertTrue(self.session.close())
        desktop.connect_cleanup.assert_called_once_with(identity, logger=self.session.logger, max_size=64 * 1024 * 1024)
        self.assertEqual({target['targetId'] for target in self.targets}, {'manual', 'other-agent'})
        recovered.close.assert_called_once()

    def test_windows_cleanup_never_reconnects_to_a_replaced_endpoint(self):
        desktop = Mock(guard_key=self.session.data)
        desktop.identity.return_value = {'pid': 15, 'started': 8, 'path': '/replaced'}
        desktop.process_alive.return_value = True
        self.session.desktop = desktop
        self.session.identity = {'pid': 15, 'started': 8, 'path': '/original'}
        self.wire.closed = True
        self.assertFalse(self.session.close())
        desktop.identity.assert_called_once_with()
        desktop.connect_cleanup.assert_not_called()
        self.assertEqual({target['targetId'] for target in self.targets}, {'manual', 'owned'})
        self.wire.closed = False

    def test_windows_pending_cleanup_reuses_a_new_session_connection(self):
        desktop = Mock(guard_key=self.session.data)
        desktop.identity.side_effect = RuntimeError('SSH unavailable')
        desktop.process_alive.side_effect = RuntimeError('SSH unavailable')
        identity = {'pid': 15, 'started': 8}
        self.session.desktop = desktop
        self.session.identity = identity
        self.session.owned = {'1' * 32}
        self.targets = [self.info('1' * 32), self.info('2' * 32), self.info('manual')]
        self.wire.closed = True
        with tempfile.TemporaryDirectory() as directory:
            pending = Path(directory) / ('a' * 32 + '.json')
            waiting_seed = 'data:text/plain,Hermes-Chrome-' + 'a' * 32
            startup_pending = Path(directory) / ('c' * 32 + '.json')
            startup_pending.write_text(json.dumps({
                'identity': None, 'seed': waiting_seed, 'targets': [], 'context': None,
            }))
            self.targets.append(dict(self.info('startup-window'), url=waiting_seed))
            self.session.cleanup_file = pending
            self.assertFalse(self.session.close())
            self.assertTrue(pending.is_file())
            restored = relay.ChromeSession(Path('/fixture'), 'Default', desktop=desktop)
            restored.context = self.session.context
            restored.identity = identity
            restored.wire = self.wire
            restored.owned = {'2' * 32}
            restored.cleanup_file = Path(directory) / ('b' * 32 + '.json')
            self.wire.closed = False
            try:
                restored._retry_windows_cleanup()
                self.assertFalse(pending.exists())
                self.assertFalse(startup_pending.exists())
                self.assertEqual({target['targetId'] for target in self.targets}, {'2' * 32, 'manual'})
                desktop.connect_cleanup.assert_not_called()
            finally:
                restored.close()
        self.session.cleanup_file = None

    def test_disconnected_relay_refuses_to_relaunch_or_replay_a_call(self):
        self.session.ready = True
        self.session.identity = {'pid': 42, 'started': 1}
        self.wire.closed = True
        with patch('relay.startup.launch') as launch, \
                patch('relay.startup.process_alive', return_value=False):
            self.assertTrue(self.session.disconnected)
            with self.assertRaisesRegex(ConnectionError, 'was not replayed'):
                self.command('Runtime.evaluate', {'expression': 'document.title'}, 'page-sid')
            launch.assert_not_called()
            self.wire.call.assert_not_called()
            self.assertTrue(self.session.close())

    def test_native_seed_cleanup_failure_still_stops_local_endpoint(self):
        session = relay.ChromeSession(Path('/fixture'), 'Default')
        self.addCleanup(session.close)
        session.identity = {'pid': 42, 'started': 1}
        session.seed_url = 'file:///fixture/owned-start.html'
        with patch('relay.startup.process_alive', return_value=True), \
                patch('relay.startup.close_seed_tab', side_effect=RuntimeError('fixture failure')):
            self.assertFalse(session.close())
        self.assertFalse(session.thread.is_alive())
        self.assertEqual(session.seed_url, 'file:///fixture/owned-start.html')
        with patch('relay.startup.process_alive', return_value=False):
            self.assertTrue(session.close())

    def test_client_close_failure_does_not_leave_endpoint_running(self):
        self.client.close.side_effect = RuntimeError('fixture failure')
        self.assertFalse(self.session.close())
        self.assertFalse(self.session.thread.is_alive())
        self.other.close.assert_called_once()
        self.wire.close.assert_called_once()
        self.client.close.side_effect = None
        self.assertTrue(self.session.close())

    @unittest.skipUnless(os.name == 'posix', 'POSIX relay wakeup pipe')
    def test_transport_releases_listener_and_pipe_if_thread_cannot_start(self):
        server = serve(lambda client: None, '127.0.0.1', 0)
        descriptors = (server.shutdown_watcher, server.shutdown_notifier)
        try:
            with patch.object(relay, 'serve', return_value=server), \
                    patch.object(threading.Thread, 'start', side_effect=RuntimeError('cannot start thread')):
                with self.assertRaisesRegex(RuntimeError, 'cannot start thread'):
                    relay.ChromeSession(Path('/fixture'), 'Default')
            self.assertEqual(server.socket.fileno(), -1)
            for fd in descriptors:
                with self.assertRaises(OSError) as closed:
                    os.fstat(fd)
                self.assertEqual(closed.exception.errno, errno.EBADF)
        finally:
            server.socket.close()
            for fd in descriptors:
                try:
                    os.close(fd)
                except OSError:
                    pass

    @unittest.skipUnless(os.name == 'posix', 'POSIX relay wakeup pipe')
    def test_transport_releases_its_pipe_even_when_chrome_cleanup_needs_retry(self):
        descriptors = (self.session.server.shutdown_watcher, self.session.server.shutdown_notifier)
        self.client.close.side_effect = RuntimeError('fixture failure')
        self.assertFalse(self.session.close())
        for fd in descriptors:
            with self.assertRaises(OSError) as closed:
                os.fstat(fd)
            self.assertEqual(closed.exception.errno, errno.EBADF)
        read_fd, write_fd = os.pipe()
        try:
            self.client.close.side_effect = None
            self.assertTrue(self.session.close())
            os.write(write_fd, b'a')
            self.assertEqual(os.read(read_fd, 1), b'a')
        finally:
            os.close(read_fd)
            os.close(write_fd)

    def test_target_discovery_waits_for_previous_commands_without_a_dialog(self):
        started, finish = threading.Event(), threading.Event()
        original = self.wire.call.side_effect

        def call(method, params=None, sid=None, **kw):
            if method == 'Runtime.evaluate':
                started.set()
                finish.wait(4)
                return {}
            return original(method, params, sid, **kw)

        self.wire.call.side_effect = call
        with connect(self.session.url, proxy=None) as ws:
            try:
                ws.send(json.dumps({'id': 1, 'method': 'Target.attachToTarget', 'params': {'targetId': 'owned'}}))
                sid = json.loads(ws.recv(timeout=2))['result']['sessionId']
                ws.send(json.dumps({'id': 2, 'method': 'Runtime.evaluate', 'sessionId': sid}))
                self.assertTrue(started.wait(2))
                ws.send(json.dumps({'id': 3, 'method': 'Target.getTargets'}))
                with self.assertRaises(TimeoutError):
                    ws.recv(timeout=.1)
                finish.set()
                self.assertEqual([json.loads(ws.recv(timeout=2))['id'] for _ in range(2)], [2, 3])
            finally:
                finish.set()

    def test_disconnected_client_releases_an_attachment_that_completed_late(self):
        def call(method, params=None, sid=None, **kw):
            if method == 'Target.getTargetInfo':
                return {'targetInfo': self.info('owned')}
            if method == 'Target.getTargets':
                return {'targetInfos': self.targets}
            if method == 'Target.attachToTarget':
                self.session.clients.pop(self.client)
                return {'sessionId': 'late'}
            return {}

        self.wire.call.side_effect = call
        with self.assertRaises(ConnectionError):
            self.command('Target.attachToTarget', {'targetId': 'owned', 'flatten': True})
        self.wire.call.assert_called_with('Target.detachFromTarget', {'sessionId': 'late'}, timeout=2)

    def test_client_can_discover_and_dismiss_a_dialog_while_page_js_is_waiting(self):
        started, dismissed = threading.Event(), threading.Event()
        original = self.wire.call.side_effect

        def call(method, params=None, sid=None, **kw):
            if method == 'Runtime.evaluate':
                self.session._event({'method': 'Page.javascriptDialogOpening', 'sessionId': sid,
                                     'params': {'type': 'beforeunload'}})
                started.set()
                dismissed.wait(4)
                return {}
            if method == 'Page.handleJavaScriptDialog':
                self.assertIs(params['accept'], False)
                dismissed.set()
                return {}
            return original(method, params, sid, **kw)

        self.wire.call.side_effect = call
        with connect(self.session.url, proxy=None) as ws:
            def send(i, method, **params):
                request = {'id': i, 'method': method, 'params': params}
                if method.startswith(('Runtime.', 'Page.')):
                    request['sessionId'] = 'new-sid'
                ws.send(json.dumps(request))

            try:
                send(1, 'Target.attachToTarget', targetId='owned', flatten=True)
                self.assertEqual(json.loads(ws.recv(timeout=2))['result']['sessionId'], 'new-sid')
                send(2, 'Runtime.evaluate', expression='document.title')
                self.assertTrue(started.wait(2))
                self.assertEqual(json.loads(ws.recv(timeout=2))['method'], 'Page.javascriptDialogOpening')
                send(3, 'Target.getTargets')
                self.assertEqual(json.loads(ws.recv(timeout=1))['id'], 3)
                send(4, 'Page.handleJavaScriptDialog', accept=False)
                replies = [json.loads(ws.recv(timeout=2)) for _ in range(2)]
                self.assertEqual({r['id'] for r in replies if 'result' in r}, {2, 4})
            finally:
                dismissed.set()


class TransportTests(unittest.TestCase):
    def test_slow_request_does_not_block_another_response_or_event(self):
        first = threading.Event()
        def handler(ws):
            requests = [json.loads(ws.recv()), json.loads(ws.recv())]
            ws.send(json.dumps({'method': 'Page.testEvent', 'params': {}}))
            for request in reversed(requests):
                ws.send(json.dumps({'id': request['id'], 'result': {'method': request['method']}}))
            first.wait(2)
        server = serve(handler, '127.0.0.1', 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        events = []
        wire = relay.Connection(connect(f'ws://127.0.0.1:{server.socket.getsockname()[1]}', proxy=None), events.append)
        try:
            with concurrent.futures.ThreadPoolExecutor() as pool:
                a, b = [pool.submit(wire.call, method) for method in ('Runtime.evaluate', 'Page.handleJavaScriptDialog')]
                self.assertEqual(a.result()['method'], 'Runtime.evaluate')
                self.assertEqual(b.result()['method'], 'Page.handleJavaScriptDialog')
            self.assertEqual(len(events), 1)
        finally:
            first.set()
            wire.close()
            server.shutdown()
            thread.join(2)


if __name__ == '__main__':
    unittest.main()
