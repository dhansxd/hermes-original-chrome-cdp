import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plugin


class ProviderTests(unittest.TestCase):
    def setUp(self):
        def fixture_profile(identifier, data):
            return plugin.ChromeProfile(plugin.profile_directory(identifier), 'Fixture profile', (1, 2, 3))
        reader = patch('plugin.get_profile', side_effect=fixture_profile)
        verifier = patch('plugin.verify_profile', side_effect=lambda profile, data: profile)
        reader.start()
        verifier.start()
        self.addCleanup(reader.stop)
        self.addCleanup(verifier.stop)

    def config(self):
        return {'browser': {'cloud_provider': plugin.NAME, 'auto_local_for_private_urls': False}}

    def test_manual_list_attach_inspect_share_one_consent_and_reader(self):
        import relay
        from original_engine.windows import Windows

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        provider = plugin.ChromeProvider({'execution_mode': 'independent'}.get, data=root)
        provider.windows = Windows(root)
        self.addCleanup(provider.unload)
        owner = dict(task_id='task', session_id='chat', turn_id='turn')
        def profile(action, **kw):
            args = dict(action=action, **kw)
            change = provider.prepare_call(plugin.PROFILE_TOOL, args, config=self.config(), **owner)
            return provider.profiles(dict(args, **change['args']), **owner)

        identity = dict(pid=7, started=42, endpoint='ws://test')
        self.enterContext(patch('relay.startup.endpoint_identity', return_value=identity))
        self.enterContext(patch('relay.startup.process_alive', return_value=False))
        self.enterContext(patch('relay.consent_guard'))
        dial = self.enterContext(patch('relay.connect_with_consent'))
        wire = self.enterContext(patch('relay.Connection')).return_value
        wire.closed = False
        wire.call.side_effect = lambda method, *_: (
            dict(targetInfos=[dict(type='page', targetId='tab', browserContextId='ctx')])
            if method == 'Target.getTargets' else dict(windowId=8))
        self.assertEqual(profile('list_manual_windows')['tabs'], [dict(window=8, target='tab')])
        attached = profile('attach_window', target='tab', profile='Default')
        choice = provider.profile_choices[attached['session']]
        session = relay.ChromeSession(root, 'Default')
        session.reconnect(choice.attachment, selected='tab', picker=choice)
        self.assertEqual(session.kept_target, 'tab')
        self.assertIs(session.wire, wire)
        self.assertEqual(wire.on_event, session._event)
        dial.assert_called_once()
        provider.ended(**owner, completed=True)
        wire.close.assert_not_called()
        session.close()
        wire.close.assert_called_once()
        # A list with no subsequent attachment releases only its unused socket.
        profile('list_manual_windows')
        provider.ended(**owner, completed=True)
        self.assertEqual(wire.close.call_count, 2)

    def test_profile_list_does_not_shadow_a_kept_alias(self):
        provider = plugin.ChromeProvider({'execution_mode': 'independent'}.get)
        self.addCleanup(provider.unload)
        saved = dict(profile='Default', profile_id=[1, 2, 3], target='tab', kept=True)
        name = 'hc-' + '1' * 20 + '-' + '2' * 20
        provider.windows = Mock()
        provider.windows.lookup.return_value = name, saved
        owner = dict(task_id='task', session_id='chat', config=self.config())
        provider.prepare_call(plugin.PROFILE_TOOL, dict(action='list', session='reading'), **owner)
        reply = provider.prepare_call(plugin.TOOL, dict(action='inspect', session='reading'), **owner)
        self.assertEqual(reply['args']['session'], name)
        self.assertIs(provider.profile_choices[name].attachment, saved)

    def test_selected_kept_profile_closes_the_persisted_window(self):
        provider = plugin.ChromeProvider({'execution_mode': 'independent'}.get)
        self.addCleanup(provider.unload)
        saved = dict(profile='Default', profile_id=[1, 2, 3], target='tab', kept=True,
                     window=9, chrome=[11, 12], manual=False)
        name = 'hc-' + '1' * 20 + '-' + '2' * 20
        provider.windows = Mock()
        provider.windows.lookup.return_value = name, saved
        owner = dict(task_id='task', session_id='chat', config=self.config())
        provider.prepare_call(plugin.PROFILE_TOOL, dict(action='select', session=name, profile='Default'), **owner)
        self.assertIn(name, provider.profile_choices)
        with patch('plugin.ChromeSession') as session, patch('plugin.live_profile'), patch('plugin.close_physical') as close:
            session.return_value.owned_pages = {'tab'}
            session.return_value.main_window = 9
            with self.assertRaises(ValueError):
                provider.window_control('close_window', name, 'other-task', 'chat')
            close.assert_not_called()
            result = provider.window_control('close_window', name, 'task', 'chat')
            close.assert_called_once()
            self.assertEqual(close.call_args.args[1], 9)
            self.assertEqual(result['state'], 'closed')
            self.assertNotIn(name, provider.profile_choices)

    def test_selection_matches_main_and_unknown_mode_cannot_open_native(self):
        settings = dict(execution_mode='independent')
        provider = plugin.ChromeProvider(settings.get)
        self.addCleanup(provider.unload)
        cfg = {'browser': {'cloud_provider': ' ' + plugin.NAME.upper() + ' '}}
        for tool, args in [('browser_exec', {}), ('browser_vault', {'action': 'fill_registration'})]:
            self.assertEqual(provider.prepare_call(tool, args, 'task', config=cfg)['action'], 'block')
        settings['execution_mode'] = 'typo'
        self.assertEqual(provider.prepare_call('browser_exec', {}, 'task', config=cfg)['action'], 'block')
        self.assertIn('.invalid/', provider.create_session('task')['cdp_url'])

    def test_deselected_provider_leaves_recovery_pending(self):
        provider = plugin.ChromeProvider()
        self.addCleanup(provider.unload)
        provider.independent_selected = lambda: False
        provider.windows = Mock()
        self.assertIsNone(provider.recovery_context(session_id='session'))
        provider.windows.interrupted.assert_not_called()

    def test_independent_mode_rejects_native_calls_even_before_the_first_session(self):
        provider = plugin.ChromeProvider({'execution_mode': 'independent'}.get)
        self.addCleanup(provider.unload)
        owner = dict(task_id='task', session_id='chat', config=self.config())
        for tool, args in (
            ('browser_exec', {}), ('browser_exec', {'local': True, 'session': 'other'}),
            ('browser_cdp', {}), ('browser_dialog', {}), ('browser_vault', {'action': 'fill'}),
        ):
            with self.subTest(tool=tool, args=args):
                result = provider.prepare_call(tool, args, **owner)
                self.assertEqual(result['action'], 'block')
                self.assertIn(plugin.TOOL, result['message'])
        self.assertIsNone(provider.prepare_call('browser_vault', {'action': 'list'}, **owner))
        self.assertFalse(provider.profile_choices or provider.owners)
        with patch.object(provider, '_allocate') as allocate:
            self.assertIn('.invalid/', provider.create_session('task')['cdp_url'])
            allocate.assert_not_called()

        provider.check_navigation = Mock(return_value={'url': 'https://example.org/', 'error': None})
        request = dict(action='open', url='https://example.org/')
        self.assertEqual(provider.prepare_call(plugin.TOOL, request, **owner)['action'], 'modify')
        self.assertEqual(provider.prepare_call('browser_exec', {'session': 'new'}, **owner)['action'], 'block')

    def test_unreadable_mode_does_not_fall_back_to_another_browser(self):
        provider = plugin.ChromeProvider(Mock(side_effect=OSError('unreadable')))
        self.addCleanup(provider.unload)
        result = provider.prepare_call('browser_exec', {}, 'task', config=self.config())
        self.assertEqual(result['action'], 'block')
        self.assertIn('.invalid/', provider.create_session('task')['cdp_url'])

    def test_other_provider_keeps_its_browser_and_cannot_drive_original_chrome(self):
        provider = plugin.ChromeProvider({'execution_mode': 'independent'}.get)
        self.addCleanup(provider.unload)
        other = {'browser': {'cloud_provider': 'other'}}
        for tool in ('browser_exec', 'browser_cdp', 'browser_dialog'):
            self.assertIsNone(provider.prepare_call(tool, {}, 'task', config=other))
        for tool, action in ((plugin.TOOL, 'open'), (plugin.PROFILE_TOOL, 'close_window')):
            result = provider.prepare_call(tool, {'action': action}, 'task', config=other)
            self.assertEqual(result['action'], 'block')
        self.assertFalse(provider.profile_choices or provider.owners)

    def call(self, task, alias='', **extra):
        with patch.dict(os.environ, {}, clear=True):
            return plugin.prepare_call('browser_exec', {'session': alias, **extra}, task,
                                       session_id='chat', config=self.config())

    def test_same_alias_is_private_to_each_agent(self):
        for alias in ('', 'default', 'research'):
            a, b = self.call('agent-a', alias), self.call('agent-b', alias)
            self.assertEqual(a['action'], 'modify')
            self.assertNotEqual(a['args']['session'], b['args']['session'])
            self.assertEqual(a, self.call('agent-a', alias))
            self.assertEqual(a, self.call('agent-a', a['args']['session']))

    def test_windows_mode_uses_only_remote_chrome_for_all_tasks(self):
        windows = {'pc': {'ssh_host': 'chrome-pc'}}
        remote = plugin.ChromeProfile('Default', 'Windows profile', (11, None, None))
        provider = plugin.ChromeProvider({'execution_mode': 'native', 'windows_devices': windows, 'default_device': 'pc'}.get)
        self.addCleanup(provider.unload)
        with patch('plugin.WindowsChrome') as factory:
            desktop = factory.return_value
            desktop.profile.return_value = remote
            profiles = provider.prepare_call('chrome_profiles', {}, 'A', session_id='chat',
                                             config=self.config())['args']['session']
            result = provider.profiles({'action': 'select', 'session': profiles, 'chrome_device': 'pc',
                                        'profile': 'Default'}, task_id='A', session_id='chat')
            self.assertTrue(result['success'], result)
            a = provider.prepare_call('browser_exec', {}, 'A', session_id='chat', config=self.config())
            b = provider.prepare_call('browser_exec', {}, 'B', session_id='chat', config=self.config())
            with patch.object(plugin.ChromeSession, '_start') as start:
                for selection in (a, b):
                    provider.create_session('bu-named-' + selection['args']['session'] + '@test')
                self.assertEqual(start.call_count, 2)
            active = {session.cache_key.split('@')[0]: session for session in provider.sessions.values()}
            self.assertIs(active['bu-named-' + a['args']['session']].desktop, desktop)
            self.assertIs(active['bu-named-' + b['args']['session']].desktop, desktop)
            self.assertNotEqual(a['args']['session'], b['args']['session'])
            rejected = provider.profiles({'action': 'select', 'session': profiles,
                                          'chrome_device': 'local', 'profile': 'Default'}, task_id='A', session_id='chat')
            self.assertFalse(rejected['success'])
            self.assertIn('inactive', rejected['error'])

    def test_profile_selection_applies_to_first_native_call_with_same_alias(self):
        settings = {'execution_mode': 'native', 'windows_devices': {'pc': {'ssh_host': 'chrome-pc'}}, 'default_device': 'pc'}
        remote = plugin.ChromeProfile('Profile 1', 'Windows profile', (11, None, None))
        provider = plugin.ChromeProvider(settings.get)
        self.addCleanup(provider.unload)
        with patch('plugin.WindowsChrome') as factory, patch.dict(os.environ, {}, clear=True):
            factory.return_value.profile.return_value = remote
            owner = {'session_id': 'chat', 'turn_id': 'turn', 'config': self.config()}
            selection = provider.prepare_call('chrome_profiles', {'session': 'work'},
                                              'A', **owner)['args']['session']
            result = provider.profiles({'action': 'select', 'session': selection,
                                        'chrome_device': 'pc', 'profile': 'Profile 1'}, task_id='A', session_id='chat')
            self.assertTrue(result['success'], result)
            self.assertFalse(provider.owners)  # Profile selection happens before a browser opens.

            first = provider.prepare_call('browser_exec', {'session': 'work', 'code': 'print(page_info())'},
                                          'A', **owner)
            self.assertEqual(first['args']['session'], selection)
            self.assertEqual(provider.profile_choices[selection].device, 'pc')
            self.assertEqual(provider.profile_choices[selection].profile, remote)
            mapped = provider.prepare_call('browser_exec', {'session': 'work'}, 'A', **owner)
            self.assertEqual(mapped['args']['session'], selection)
            for task, scope in [('B', owner), ('A', {**owner, 'turn_id': 'next-turn'})]:
                peer = provider.prepare_call('browser_exec', {'session': 'work'}, task, **scope)
                self.assertNotEqual(peer['args']['session'], selection)
                self.assertEqual(provider.profile_choices[peer['args']['session']].device, 'pc')

    def test_device_switch_is_global_and_requires_old_owned_sessions_to_finish(self):
        settings = {'execution_mode': 'native', 'windows_devices': {'pc': {'ssh_host': 'chrome-pc'}}}
        provider = plugin.ChromeProvider(settings.get, set_setting=settings.__setitem__)
        self.addCleanup(provider.unload)
        owner = {'session_id': 'chat', 'turn_id': 'turn', 'config': self.config()}
        with patch.dict(os.environ, {}, clear=True):
            native = provider.prepare_call('browser_exec', {'session': 'work'}, 'A', **owner)
            name = native['args']['session']
            provider.create_session('bu-named-' + name)

            def switch(device):
                route = provider.prepare_call('chrome_profiles', {'session': 'switch'}, 'B', **owner)
                return provider.profiles({'action': 'set_device', 'chrome_device': device,
                                          'session': route['args']['session']}, task_id='B', session_id='chat')

            self.assertFalse(switch('pc')['success'])
            self.assertEqual(provider.default_device(), 'local')
            provider.finish(task_id='A', session_id='chat', completed=True)
            self.assertEqual(switch('pc'), {'success': True, 'selected_device': 'pc'})
            self.assertEqual(provider.default_device(), 'pc')
            self.assertFalse(provider.profile_choices)
            self.assertFalse(provider.sessions)
            with self.assertRaisesRegex(RuntimeError, 'inactive'):
                provider.desktop('local')
            self.assertEqual(switch('local'), {'success': True, 'selected_device': 'local'})
            self.assertIsNone(provider.desktop('local'))

    def test_unavailable_windows_is_reported_before_any_local_profile_or_browser_opens(self):
        settings = {'execution_mode': 'native', 'windows_devices': {'pc': {'ssh_host': 'chrome-pc'}}, 'default_device': 'pc'}
        provider = plugin.ChromeProvider(settings.get)
        self.addCleanup(provider.unload)
        with patch('plugin.WindowsChrome') as factory, patch.dict(os.environ, {}, clear=True), \
                patch('plugin.get_profile') as local_profile, patch('plugin.ChromeSession') as chrome_session:
            factory.return_value.profile.side_effect = RuntimeError('Windows SSH unavailable')
            prepared = provider.prepare_call('browser_exec', {}, 'A', session_id='chat', config=self.config())
            self.assertEqual(prepared['action'], 'block')
            self.assertIn("Could not access Chrome on 'pc': Windows SSH unavailable", prepared['message'])
            self.assertEqual(provider.create_session('unbound')['bb_session_id'], 'unloaded')
            local_profile.assert_not_called()
            chrome_session.assert_not_called()

    def test_stale_chrome_endpoint_rejects_commands_after_device_setting_changes(self):
        settings = {'execution_mode': 'native', 'windows_devices': {'pc': {'ssh_host': 'chrome-pc'}}}
        provider = plugin.ChromeProvider(settings.get)
        self.addCleanup(provider.unload)
        identifier = provider.create_session('local-task')['bb_session_id']
        session = provider.sessions[identifier]
        settings['default_device'] = 'pc'
        with patch.object(session, '_open_seed') as launch:
            with self.assertRaisesRegex(RuntimeError, 'inactive'):
                session.command(Mock(), 'Target.getTargets', {})
            launch.assert_not_called()

    def test_last_profile_selection_before_opening_applies_to_the_one_window(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        owner = {'session_id': 'chat', 'turn_id': 'turn', 'config': self.config()}
        for profile in ('Profile 1', 'Profile 2'):
            prepared = provider.prepare_call('chrome_profiles', {'session': 'work'}, 'A', **owner)
            name = prepared['args']['session']
            selected = provider.profiles({'action': 'select', 'session': name, 'profile': profile},
                                         task_id='A', session_id='chat')
            self.assertTrue(selected['success'], selected)
        result = provider.prepare_call('browser_exec', {'session': 'work'}, 'A', **owner)
        self.assertEqual(result['args']['session'], selected['session'])
        self.assertEqual(provider.profile_choices[name].profile.id, 'Profile 2')
        self.assertEqual(len(provider.profile_choices), 1)

    def test_native_turn_identity_keeps_replacement_separate_from_stopped_turn(self):
        with patch.dict(os.environ, {}, clear=True):
            old = plugin.prepare_call('browser_exec', {'session': 'same'}, 'A',
                                      session_id='chat', turn_id='old-turn', config=self.config())
            current = plugin.prepare_call('browser_exec', {'session': 'same'}, 'A',
                                          session_id='chat', turn_id='current-turn', config=self.config())
            repeated = plugin.prepare_call('browser_exec', {'session': 'same'}, 'A',
                                           session_id='chat', turn_id='current-turn', config=self.config())
        self.assertNotEqual(old['args']['session'], current['args']['session'])
        self.assertEqual(current, repeated)

    def test_reload_keeps_session_names_separate_from_retired_provider(self):
        previous = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        current = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(previous.unload)
        self.addCleanup(current.unload)
        with patch.dict(os.environ, {}, clear=True):
            old = previous.prepare_call('browser_exec', {}, 'A', session_id='chat',
                                         turn_id='same-turn', config=self.config())
            new = current.prepare_call('browser_exec', {}, 'A', session_id='chat',
                                       turn_id='same-turn', config=self.config())
            repeated = current.prepare_call('browser_exec', {}, 'A', session_id='chat',
                                            turn_id='same-turn', config=self.config())
        self.assertNotEqual(old['args']['session'], new['args']['session'])
        self.assertEqual(new, repeated)

    def test_live_turn_reuses_its_exact_endpoint_after_native_release(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        name = provider.prepare_call('browser_exec', {}, 'task', session_id='chat',
                                     turn_id='turn', config=self.config())['args']['session']
        key = 'bu-named-' + name + '@home'
        original = provider.create_session(key)
        session = provider.sessions[original['bb_session_id']]
        self.addCleanup(session.close)
        with (patch.object(session, 'wire', Mock(closed=False)), patch.object(session, 'ready', True),
              patch.object(session, 'accepted_client', True), patch.object(session, 'owned', {'original-page'}),
              patch.object(session, 'close', return_value=True)):
            self.assertTrue(provider.close_session(original['bb_session_id']))
            self.assertEqual(provider.create_session(key), original)
            self.assertNotEqual(provider.create_session(key + '-other'), original)
            self.assertEqual(provider.window_control('list_windows', None, 'task', 'chat')['windows'], [])
            provider.emergency_cleanup(original['bb_session_id'])
            self.assertNotIn(original['bb_session_id'], provider.sessions)
            session.close.assert_called_once()

    def test_release_of_unpublished_ready_endpoint_closes_its_window(self):
        # Remote startup can open its seed before Hermes publishes the cache entry.
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        name = provider.prepare_call('browser_exec', {}, 'task', session_id='chat',
                                     turn_id='turn', config=self.config())['args']['session']
        info = provider.create_session('bu-named-' + name + '@home')
        session = provider.sessions[info['bb_session_id']]
        self.addCleanup(session.close)
        with (patch.object(session, 'wire', Mock(closed=False)), patch.object(session, 'ready', True),
              patch.object(session, 'owned', {'seed'}), patch.object(session, 'close', return_value=True)):
            provider.close_session(info['bb_session_id'])
            session.close.assert_called_once()

    def test_cleanup_releases_the_task_supervisor_only_for_its_own_endpoint(self):
        from tools.browser_supervisor import SUPERVISOR_REGISTRY
        for same_endpoint in (True, False):
            with self.subTest(same_endpoint=same_endpoint):
                provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
                self.addCleanup(provider.unload)
                name = provider.prepare_call('browser_exec', {}, 'task', session_id='chat',
                                             turn_id='turn', config=self.config())['args']['session']
                key = 'bu-named-' + name + '@test'
                info = provider.create_session(key)
                supervisor = Mock(cdp_url=info['cdp_url'] if same_endpoint else 'ws://another-window')
                with patch.object(SUPERVISOR_REGISTRY, 'get', return_value=supervisor), \
                        patch.object(SUPERVISOR_REGISTRY, 'stop') as stop:
                    self.assertTrue(provider.close_session(info['bb_session_id']))
                self.assertEqual([call.args[0] for call in stop.call_args_list],
                                 [key, 'task'] if same_endpoint else [key])

    def test_retiring_task_supervisor_does_not_stop_concurrent_replacement(self):
        from tools.browser_supervisor import SUPERVISOR_REGISTRY
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        name = provider.prepare_call('browser_exec', {}, 'task', session_id='chat',
                                     turn_id='turn', config=self.config())['args']['session']
        key = 'bu-named-' + name + '@test'
        info = provider.create_session(key)
        old, new = Mock(cdp_url=info['cdp_url']), Mock(cdp_url='ws://peer')
        with patch.object(SUPERVISOR_REGISTRY, 'get', side_effect=[old, new]), \
                patch.object(SUPERVISOR_REGISTRY, 'stop') as stop:
            self.assertTrue(provider.close_session(info['bb_session_id']))
        old.stop.assert_called_once_with()
        new.stop.assert_not_called()
        stop.assert_called_once_with(key)

    def test_registered_stop_uses_native_route_payload_and_preserves_peer(self):
        from gateway.session_context import scoped_session_key
        ctx = Mock()
        ctx.get_config.side_effect = {'execution_mode': 'native'}.get
        plugin.register(ctx)
        provider = ctx.register_browser_provider.call_args.args[0]
        self.addCleanup(provider.unload)
        hooks = {call.args[0]: call.args[1] for call in ctx.register_hook.call_args_list}
        names = {}
        with patch.dict(os.environ, {}, clear=True):
            for task in ('A', 'B'):
                with scoped_session_key('route-' + task):
                    names[task] = provider.prepare_call('browser_exec', {}, task,
                                                        session_id='history-' + task,
                                                        config=self.config())['args']['session']
                provider.create_session('bu-named-' + names[task] + '@fixture-home')
        with patch('tools.browser_supervisor.SUPERVISOR_REGISTRY.stop') as stop:
            hooks['agent_loop_stopped'](session_key='route-A', platform='tui',
                                        reason='user_stop', invalidation_reason='session_interrupt')
            stop.assert_called_once_with('bu-named-' + names['A'] + '@fixture-home')
            self.assertNotIn(names['A'], provider.owners)
            self.assertIn(names['B'], provider.owners)

    def test_stop_without_matching_route_preserves_all_owners(self):
        ctx = Mock()
        plugin.register(ctx)
        provider = ctx.register_browser_provider.call_args.args[0]
        self.addCleanup(provider.unload)
        provider.owners['fixture'] = ('A', 'history-A', 'route-A')
        hooks = {call.args[0]: call.args[1] for call in ctx.register_hook.call_args_list}
        with patch('tools.browser_supervisor.SUPERVISOR_REGISTRY.stop') as stop:
            for key in ('', 'another-route'):
                hooks['agent_loop_stopped'](session_key=key, platform='tui', reason='user_stop')
            stop.assert_not_called()
            self.assertIn('fixture', provider.owners)

    def test_stop_snapshot_preserves_replacement_admitted_before_cleanup(self):
        ctx = Mock()
        ctx.get_config.side_effect = {'execution_mode': 'native'}.get
        plugin.register(ctx)
        provider = ctx.register_browser_provider.call_args.args[0]
        self.addCleanup(provider.unload)
        hooks = {call.args[0]: call.args[1] for call in ctx.register_hook.call_args_list}
        old = provider.prepare_call('browser_exec', {}, 'A', session_id='chat', session_key='route',
                                    turn_id='old-turn', config=self.config())['args']['session']
        provider.create_session('bu-named-' + old + '@fixture-home')
        finish = provider.finish
        replacements = []

        def replace_then_finish(**kwargs):
            replacements.append(provider.prepare_call('browser_exec', {}, 'A', session_id='chat',
                                                       session_key='route', turn_id='current-turn',
                                                       config=self.config())['args']['session'])
            finish(**kwargs)

        with patch.object(provider, 'finish', side_effect=replace_then_finish), \
                patch('tools.browser_supervisor.SUPERVISOR_REGISTRY.stop') as stop:
            hooks['agent_loop_stopped'](session_key='route', platform='tui', reason='user_stop')
            stop.assert_called_once_with('bu-named-' + old + '@fixture-home')
            self.assertNotIn(old, provider.owners)
            self.assertIn(replacements[0], provider.owners)

    def test_late_turn_end_closes_only_the_ended_turn(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        old, replacement = (
            provider.prepare_call('browser_exec', {}, 'A', session_id='chat',
                                  turn_id=turn, config=self.config())['args']['session']
            for turn in ('old', 'replacement')
        )
        previous_info = provider.create_session('bu-named-' + old + '@fixture-home')
        replacement_info = provider.create_session('bu-named-' + replacement + '@fixture-home')
        with patch('tools.browser_supervisor.SUPERVISOR_REGISTRY.stop') as stop:
            provider.ended(session_id='chat', task_id='A', turn_id='old', interrupted=True)
        stop.assert_called_once_with('bu-named-' + old + '@fixture-home')
        self.assertNotIn(previous_info['bb_session_id'], provider.sessions)
        self.assertIn(replacement_info['bb_session_id'], provider.sessions)
        self.assertIn(replacement, provider.owners)

    def test_named_continuation_uses_only_live_parked_windows_in_its_conversation(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)

        def browse(task, session='chat', route='route', name='reading'):
            return provider.prepare_call('browser_exec', {'session': name}, task, session_id=session,
                                         session_key=route, turn_id=task, config=self.config())

        def park(task, name):
            session = Mock(lock=threading.RLock(), closed=False, disconnected=False, owned={'page'})
            session.owned_window.return_value = ('page', 'Reading')
            session.kept_window_exists.return_value = True
            with patch('plugin.ChromeSession', return_value=session):
                provider.create_session('bu-named-' + name)
            provider.window_control('keep_window', name, task, 'chat', session_key='route')
            provider.ended(session_id='chat', task_id=task, turn_id=task, completed=True)
            return session

        first = browse('one')['args']['session']
        second = browse('two')['args']['session']
        self.assertNotEqual(first, second)
        old = park('one', first)
        park('two', second)
        self.assertNotIn(browse('peer', session='another')['args']['session'], (first, second))
        self.assertNotIn(browse('peer', route='another')['args']['session'], (first, second))
        self.assertNotIn(browse('new-task', name=None)['args']['session'], (first, second))
        self.assertEqual(browse('three')['action'], 'block')
        self.assertEqual(len(provider.sessions), 2)
        old.kept_window_exists.return_value = False
        with patch.object(provider, 'verify_at', side_effect=RuntimeError('Profile metadata changed')):
            self.assertEqual(browse('three')['action'], 'block')
        self.assertTrue(provider.profile_choices[second].parked)
        provider.ended(session_id='chat', task_id='three', turn_id='three', failed=True)
        self.assertEqual(browse('three')['args']['session'], second)
        self.assertEqual(browse('three')['args']['session'], second)

    def test_reselection_preserves_profile_and_conversation_ownership(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)

        def prepare(tool, task, args, chat='chat'):
            return provider.prepare_call(tool, args, task, session_id=chat, session_key=chat,
                                         turn_id=task, config=self.config())

        first = prepare('browser_exec', 'one', {'session': 'reading'})['args']['session']
        session = Mock(lock=threading.RLock(), closed=False, disconnected=False, owned={'page'})
        session.owned_window.return_value = ('page', 'Reading')
        session.kept_window_exists.return_value = True
        with patch('plugin.ChromeSession', return_value=session):
            provider.create_session('bu-named-' + first)
        provider.window_control('keep_window', first, 'one', 'chat')
        provider.ended(session_id='chat', task_id='one', turn_id='one', completed=True)
        self.assertEqual(prepare('browser_exec', 'peer', {'session': first}, 'other')['action'], 'block')

        def select(profile):
            args = {'session': 'reading', 'action': 'select', 'profile': profile}
            args.update(prepare('chrome_profiles', 'two', args)['args'])
            selected = provider.profiles(args, task_id='two', session_id='chat')
            self.assertTrue(selected['success'], selected)
            return selected['session']

        pending = select('Profile 2')
        self.assertNotEqual(pending, first)
        self.assertTrue(provider.profile_choices[first].parked)
        self.assertEqual(select('Default'), first)
        self.assertNotIn(pending, provider.profile_routes)
        self.assertEqual(provider.owners[first][0], 'two')
        self.assertEqual(prepare('browser_exec', 'two', {'session': 'reading'})['args']['session'], first)

    def test_switch_device_requires_confirmation_that_parked_pages_are_gone(self):
        settings = {'execution_mode': 'native', 'windows_devices': {'pc': {'ssh_host': 'test-pc'}}}
        provider = plugin.ChromeProvider(settings.get, set_setting=settings.__setitem__)
        self.addCleanup(provider.unload)
        context = dict(task_id='agent', session_id='chat', turn_id='first', config=self.config())
        name = provider.prepare_call('browser_exec', {'session': 'work'}, **context)['args']['session']
        session = Mock(lock=threading.RLock(), closed=False, ready=True, disconnected=False, owned={'tab'})
        session.owned_window.return_value = ('tab', 'Library')
        session.kept_window_exists.return_value = True
        with patch('plugin.ChromeSession', return_value=session):
            provider.create_session('bu-named-' + name)
        provider.window_control('keep_window', name, 'agent', 'chat')
        provider.ended(task_id='agent', session_id='chat', turn_id='first', completed=True)

        def switch():
            args = {'action': 'set_device', 'chrome_device': 'pc'}
            args.update(provider.prepare_call('chrome_profiles', args, **{**context, 'turn_id': 'next'})['args'])
            return provider.profiles(args, task_id='agent', session_id='chat')

        session._inventory.return_value = [{'type': 'page', 'targetId': 'tab'}]
        self.assertFalse(switch()['success'])
        session.owned.clear()
        session.kept_window_exists.return_value = False
        session._inventory.side_effect = ConnectionError('temporarily unreachable')
        self.assertFalse(switch()['success'])
        self.assertIn(name, provider.owners)
        session._inventory.side_effect = None
        session._inventory.return_value = []
        self.assertTrue(switch()['success'])
        self.assertNotIn(name, provider.owners)

    def test_interrupted_kept_window_is_closed_without_parking(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        session = Mock(lock=threading.RLock(), closed=False, disconnected=False,
                       owned={'page'}, owned_window=Mock(return_value=('page', 'Fixture')))
        session.close.return_value = True
        with patch('plugin.ChromeSession', return_value=session), patch.dict(os.environ, {}, clear=True):
            name = provider.prepare_call('browser_exec', {'session': 'fixture'}, 'A', session_id='chat',
                                         turn_id='turn', config=self.config())['args']['session']
            provider.create_session('bu-named-' + name)
            with self.assertRaisesRegex(ValueError, 'No matching Chrome window'):
                provider.window_control('keep_window', 'fixture', 'B', 'other')
            kept = provider.window_control('keep_window', 'fixture', 'A', 'chat')
            self.assertEqual(kept['session'], name)
            provider.ended(session_id='chat', task_id='A', turn_id='turn', interrupted=True)
        session.close.assert_called_once()
        self.assertNotIn(name, provider.owners)
        self.assertEqual(provider.window_control('list_windows', None, 'B', 'chat')['windows'], [])

    def test_disconnected_session_retires_exact_name_before_replacement(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)

        def prepare(task):
            return provider.prepare_call('browser_exec', {}, task, session_id='chat',
                                         turn_id='turn', config=self.config())

        old = prepare('A')['args']['session']
        peer = prepare('B')['args']['session']
        old_id = provider.create_session('bu-named-' + old + '@fixture-home')['bb_session_id']
        peer_id = provider.create_session('bu-named-' + peer + '@fixture-home')['bb_session_id']
        session = provider.sessions[old_id]
        session.identity = {'pid': 42, 'started': 1}
        session.wire = Mock(closed=True)
        session.ready = True
        session.owned.add('old-target')
        with patch('relay.startup.process_alive', side_effect=[True, False]), \
                patch('relay.startup.launch') as launch:
            pending = prepare('A')
            self.assertEqual(pending['action'], 'block')
            self.assertIn('cleanup is pending', pending['message'])
            self.assertIn(old, provider.owners)
            retired = prepare('A')
            self.assertEqual(retired['action'], 'block')
            self.assertIn('was not replayed', retired['message'])
            self.assertNotIn(old_id, provider.sessions)
            self.assertEqual(provider.create_session('bu-named-' + old)['bb_session_id'], 'unloaded')
            new = prepare('A')['args']['session']
            self.assertNotEqual(new, old)
            info = provider.create_session('bu-named-' + new + '@fixture-home')
            self.assertEqual(provider.sessions[info['bb_session_id']].profile, session.profile)
            self.assertFalse(provider.sessions[peer_id].closed)
            launch.assert_not_called()

    def test_finalized_native_session_stays_retired_after_replacement_is_admitted(self):
        from tools import browser_session
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        with patch.dict(os.environ, {}, clear=True):
            old_name = provider.prepare_call('browser_exec', {'session': 'same'}, 'A',
                                             session_id='chat', turn_id='old-turn',
                                             config=self.config())['args']['session']
            provider.finalize(session_id='chat')
            with patch.object(browser_session, '_create_local_session') as local, \
                    patch('plugin.ChromeSession') as create:
                for replacement in (False, True):
                    if replacement:
                        new_name = provider.prepare_call('browser_exec', {'session': 'same'}, 'A',
                                                         session_id='chat', turn_id='current-turn',
                                                         config=self.config())['args']['session']
                        self.assertIn(new_name, provider.owners)
                    info = browser_session._create_cloud_session_or_fallback(
                        'bu-named-' + old_name + '@fixture-home', provider)
                    self.assertEqual(info['bb_session_id'], 'unloaded')
                local.assert_not_called()
                create.assert_not_called()
                self.assertFalse(provider.sessions)
            current = provider.create_session('bu-named-' + new_name + '@fixture-home')
            self.assertIn(current['bb_session_id'], provider.sessions)

    def test_other_backends_and_tools_are_unchanged(self):
        self.assertIsNone(plugin.prepare_call('browser_exec', {}, 'a', config={'browser': {'cloud_provider': 'local'}}))
        self.assertIsNone(plugin.prepare_call('terminal', {}, 'a', config=self.config()))

    def test_native_browser_arguments_are_untouched_except_for_session(self):
        code = "point = js('document.title'); print(point)"
        result = self.call('agent-a', code=code, timeout_s=91)
        self.assertEqual(set(result['args']), {'session'})

    def test_no_profile_copy_or_endpoint_override(self):
        self.assertEqual(self.call('a', local=True)['action'], 'block')
        self.assertEqual(self.call('')['action'], 'block')
        with patch.dict(os.environ, {'BROWSER_CDP_URL': 'ws://other'}):
            self.assertEqual(plugin.prepare_call('browser_exec', {}, 'a', config=self.config())['action'], 'block')

    def test_only_explicit_observation_session_records_active_cron(self):
        ctx = Mock()
        ctx.get_config.side_effect = {'execution_mode': 'native'}.get
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ctx.state.data_dir = data
        ctx.current_cron_execution.return_value = None
        plugin.register(ctx)
        provider = ctx.register_browser_provider.call_args.args[0]
        self.addCleanup(provider.unload)

        def prepare(alias):
            result = provider.prepare_call('browser_exec', {'session': alias}, 'task',
                                           session_id='chat', config=self.config())
            self.assertEqual(set(result['args']), {'session'})

        prepare('site-observe')
        self.assertEqual(list(data.iterdir()), [])
        ctx.current_cron_execution.return_value = Mock(job_id='job', execution_id='run',
                                                       profile='default', scheduled_instant=None)
        prepare('other')
        self.assertEqual(list(data.iterdir()), [])
        prepare('site-observe')
        self.assertTrue((data / 'observations.sqlite3').is_file())

    def test_interruption_removes_only_the_owned_sessions_temporary_draft(self):
        from site_model import _ticket, _key
        ctx = Mock()
        ctx.get_config.side_effect = {'execution_mode': 'native'}.get
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ctx.state.data_dir = data
        ctx.current_cron_execution.return_value = Mock(job_id='job', execution_id='run',
                                                       profile='default', scheduled_instant=None)
        plugin.register(ctx)
        provider = ctx.register_browser_provider.call_args.args[0]
        self.addCleanup(provider.unload)
        for task in ('one', 'two'):
            result = provider.prepare_call('browser_exec', {'session': 'site-observe'}, task,
                                           session_id=task, config=self.config())
            _ticket(data, _key(result['args']['session']), {'task': task})
        provider.finish(task_id='one', interrupted=True)
        self.assertEqual([json.loads(p.read_text()) for p in data.rglob('*.draft')], [{'task': 'two'}])
        provider.finish(task_id='two', completed=True)
        self.assertFalse(list(data.rglob('*.draft')))

    def test_observation_storage_failure_preserves_native_routing(self):
        ctx = Mock()
        ctx.get_config.side_effect = {'execution_mode': 'native'}.get
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ctx.state.data_dir = data
        (data / 'observations.sqlite3').mkdir()
        ctx.current_cron_execution.return_value = Mock(job_id='job', execution_id='run',
                                                       profile='default', scheduled_instant=None)
        plugin.register(ctx)
        provider = ctx.register_browser_provider.call_args.args[0]
        self.addCleanup(provider.unload)
        result = provider.prepare_call('browser_exec', {'session': 'site-observe'}, 'task',
                                       session_id='chat', config=self.config())
        self.assertIn(result['args']['session'], provider.owners)

    def test_extension_completion_uses_hermes_only_when_called(self):
        ctx = Mock()
        plugin.register(ctx)
        provider = ctx.register_browser_provider.call_args.args[0]
        self.addCleanup(provider.unload)
        ctx.llm.complete.assert_not_called()
        ctx.llm.complete.return_value.text = 'result'
        messages = [{'role': 'user', 'content': 'sample'}]
        self.assertEqual(provider.complete_site(messages), 'result')
        ctx.llm.complete.assert_called_once_with(messages=messages, task='original_chrome_automation')
        self.assertEqual(ctx.register_auxiliary_task.call_args.args[0], 'original_chrome_automation')

    def test_provider_and_skill_have_no_required_social_workflow(self):
        root = Path(plugin.__file__).parent
        for name in ('plugin.yaml', 'skills/chrome-profiles/SKILL.md'):
            with self.subTest(name=name):
                body = (root / name).read_text()
                self.assertFalse(any(word in body for word in ('site_draft', 'act_site', 'site_actions', 'post_id')))
        self.assertFalse((root / 'site_actions.py').exists())

    def test_provider_profile_control_and_namespace_hook_are_registered(self):
        ctx = Mock()
        plugin.register(ctx)
        ctx.register_browser_provider.assert_called_once()
        registered = {call.kwargs['name']: call.kwargs for call in ctx.register_tool.call_args_list}
        self.assertEqual(set(registered), {'chrome_profiles', 'site_model'})
        self.assertEqual(set(registered['site_model']['schema']['parameters']['properties']), {'ticket'})
        self.assertNotIn('override', registered['site_model'])
        self.assertNotIn('override', registered['chrome_profiles'])
        properties = registered['chrome_profiles']['schema']['parameters']['properties']
        self.assertEqual(properties['wait_for_prompt']['type'], 'boolean')
        self.assertEqual(properties['wait_for_verification']['type'], 'boolean')
        self.assertEqual(properties['verification_secret']['type'], 'string')
        self.assertEqual(properties['verification_keychain']['type'], 'string')
        self.assertNotIn('password', properties['verification_secret']['description'].casefold())
        manager = properties['password_manager']
        self.assertEqual(manager['type'], 'string')
        self.assertNotIn('enum', manager)
        provider = ctx.register_browser_provider.call_args.args[0]
        hooks = {call.args[0]: call.args[1] for call in ctx.register_hook.call_args_list}
        self.assertIs(hooks['pre_tool_call'].__self__, provider)
        self.assertEqual(provider.get_setup_schema()['name'], 'Original Chrome · CDP')

    def test_finish_cleans_only_the_calling_agents_native_names(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        with patch.dict(os.environ, {}, clear=True):
            a = provider.prepare_call('browser_exec', {}, 'A', session_id='chat', config=self.config())['args']['session']
            b = provider.prepare_call('browser_exec', {}, 'B', session_id='chat', config=self.config())['args']['session']
        a_info = provider.create_session('bu-named-' + a + '@fixture-home')
        b_info = provider.create_session('bu-named-' + b + '@fixture-home')
        with patch('tools.browser_supervisor.SUPERVISOR_REGISTRY.stop') as stop:
            provider.human_wait(session_id='chat')
            provider.finish(task_id='A', session_id='chat', completed=True)
            stop.assert_not_called()
            provider.human_resume(session_id='chat')
            provider.finish(task_id='A', session_id='chat', completed=True)
            stop.assert_called_once_with('bu-named-' + a + '@fixture-home')
            self.assertNotIn(a_info['bb_session_id'], provider.sessions)
            self.assertIn(b_info['bb_session_id'], provider.sessions)
            self.assertIn(b, provider.owners)

    def test_provider_creates_endpoint_without_launching_chrome(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        with patch('relay.startup.launch') as launch:
            info = provider.create_session('agent-a')
            self.assertTrue(info['cdp_url'].startswith('ws://127.0.0.1:'))
            launch.assert_not_called()
            self.assertTrue(provider.close_session(info['bb_session_id']))
            self.assertFalse(provider.sessions)

    def test_slow_cleanup_leaves_other_agents_hooks_available(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        config = self.config()
        with patch.dict(os.environ, {}, clear=True):
            name = provider.prepare_call('browser_exec', {}, 'A', session_id='chat', config=config)['args']['session']
            provider.create_session('bu-named-' + name + '@fixture-home')
            entered, release, prepared = threading.Event(), threading.Event(), threading.Event()
            results = {}

            def stop(task):
                entered.set()
                self.assertTrue(release.wait(3))

            def prepare():
                results['peer'] = provider.prepare_call('browser_exec', {}, 'B', session_id='chat', config=config)
                results['closing'] = provider.prepare_call('browser_exec', {}, 'A', session_id='chat', config=config)
                prepared.set()

            closer = threading.Thread(target=lambda: provider.finish(task_id='A', completed=True))
            peer = threading.Thread(target=prepare)
            try:
                with patch('tools.browser_supervisor.SUPERVISOR_REGISTRY.stop', side_effect=stop):
                    closer.start()
                    self.assertTrue(entered.wait(3))
                    peer.start()
                    self.assertTrue(prepared.wait(1), 'A cleanup blocked B pre_tool_call')
                    self.assertEqual(results['peer']['action'], 'modify')
                    self.assertEqual(results['closing']['action'], 'block')
                    release.set()
                    closer.join(3)
                    peer.join(3)
                self.assertFalse(closer.is_alive() or peer.is_alive())
                self.assertNotIn(name, provider.owners)
            finally:
                release.set()
                closer.join(3)
                if peer.ident is not None:
                    peer.join(3)

    def test_closing_agent_refuses_late_native_session_without_fallback(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        provider.finishing.add('fixture-a')
        with patch('plugin.ChromeSession') as create:
            info = provider.create_session('bu-named-fixture-a@fixture-home')
        create.assert_not_called()
        self.assertEqual(info['bb_session_id'], 'unloaded')

    def test_unload_rejects_new_sessions_and_stale_tool_hooks(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        provider.create_session('agent-a')
        entered, release = threading.Event(), threading.Event()
        original_close = provider.close_session

        def delayed_close(identifier):
            entered.set()
            self.assertTrue(release.wait(3))
            return original_close(identifier)

        try:
            with patch.object(provider, 'close_session', side_effect=delayed_close), \
                    patch('plugin.ChromeSession', wraps=plugin.ChromeSession) as create:
                worker = threading.Thread(target=provider.unload)
                worker.start()
                self.assertTrue(entered.wait(3))
                result = provider.create_session('agent-b')
                self.assertEqual(result['bb_session_id'], 'unloaded')
                create.assert_not_called()
                result = provider.prepare_call('browser_exec', {}, 'agent-b', config=self.config())
                self.assertEqual(result['action'], 'block')
                release.set()
                worker.join(3)
                self.assertFalse(worker.is_alive())
            self.assertFalse(provider.sessions)
        finally:
            release.set()
            for identifier in list(provider.sessions):
                original_close(identifier)

    def test_late_native_session_creation_cannot_fall_back_to_chromium(self):
        from tools import browser_session
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.assertTrue(provider.unload())
        with patch.object(browser_session, '_create_local_session') as local, \
                patch('plugin.ChromeSession') as create:
            info = browser_session._create_cloud_session_or_fallback('agent-a', provider)
        local.assert_not_called()
        create.assert_not_called()
        self.assertEqual(info['cdp_url'],
                         'ws://original-chrome-provider-unloaded.invalid/devtools/browser/unloaded')
        self.assertNotIn('fallback_from_cloud', info)
        self.assertTrue(provider.close_session(info['bb_session_id']))
        self.assertFalse(provider.sessions)

    def test_finish_retains_owner_after_supervisor_failure_and_retries(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        self.addCleanup(provider.unload)
        provider.owners['fixture-a'] = ('agent-a', 'chat')
        provider.create_session('bu-named-fixture-a@fixture-home')
        with patch('tools.browser_supervisor.SUPERVISOR_REGISTRY.stop',
                   side_effect=[RuntimeError('fixture failure'), None]) as stop:
            provider.finish(task_id='agent-a', session_id='chat', completed=True)
            self.assertIn('fixture-a', provider.owners)
            provider.finish(task_id='agent-a', session_id='chat', completed=True)
            self.assertFalse(provider.owners)
            self.assertEqual(stop.call_count, 2)

    def test_finish_retries_unconfirmed_provider_cleanup(self):
        provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
        provider.owners['fixture-a'] = ('agent-a', 'chat')
        info = provider.create_session('bu-named-fixture-a@fixture-home')
        identifier = info['bb_session_id']
        original_close = provider.close_session
        try:
            with patch.object(provider, 'close_session', return_value=False):
                provider.finish(task_id='agent-a', session_id='chat', completed=True)
                self.assertIn('fixture-a', provider.owners)
                self.assertIn(identifier, provider.sessions)
            provider.finish(task_id='agent-a', session_id='chat', completed=True)
            self.assertFalse(provider.owners)
            self.assertFalse(provider.sessions)
        finally:
            original_close(identifier)

    def test_unload_keeps_failed_cleanup_registered_for_process_exit(self):
        with patch('plugin.atexit.register') as register, patch('plugin.atexit.unregister') as unregister:
            provider = plugin.ChromeProvider({'execution_mode': 'native'}.get)
            info = provider.create_session('agent-a')
            identifier = info['bb_session_id']
            try:
                with patch.object(provider, 'close_session', return_value=False):
                    self.assertFalse(provider.unload())
                self.assertIn(identifier, provider.sessions)
                unregister.assert_not_called()
                callback = register.call_args.args[0]
                self.assertTrue(callback())
                self.assertFalse(provider.sessions)
                unregister.assert_called_once_with(provider.unload)
            finally:
                provider.close_session(identifier)

    def test_profile_directory_validation(self):
        for invalid in ('../Default', '/tmp/profile', 'a\\b', 'Guest Profile', 'System Profile'):
            with self.assertRaises(ValueError):
                plugin.profile_directory(invalid)
        self.assertEqual(plugin.profile_directory('Profile 2'), 'Profile 2')


if __name__ == '__main__':
    unittest.main()
