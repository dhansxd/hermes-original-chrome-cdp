import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import browser_apps
import plugin


class BrowserAppTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = {'apps_directory': str(self.root / 'packages'), 'profile_directory': 'Default'}
        self.provider = plugin.ChromeProvider(self.settings.get, set_setting=self.settings.__setitem__)
        self.addCleanup(self.provider.unload)
        profile = plugin.ChromeProfile('Default', 'Fixture', (1, 2, 3))
        reader = patch('plugin.get_profile', return_value=profile)
        verifier = patch('plugin.verify_profile', side_effect=lambda value, data: value)
        reader.start()
        verifier.start()
        self.addCleanup(reader.stop)
        self.addCleanup(verifier.stop)
        self.dispatch = Mock(return_value=json.dumps({'success': True, 'output': 'fixture'}))
        self.host = browser_apps.AppHost(
            self.provider, plugin.prepare_code,
            lambda: self.root / 'data')
        self.config = {'browser': {'cloud_provider': plugin.NAME,
                                   'auto_local_for_private_urls': False}}

    def test_download_always_uses_the_named_click_in_the_owned_window(self):
        args = self.invoke()
        context = {'task_id': 'A', 'session_id': 'chat-A'}
        with patch.object(self.host, 'execute_learned', return_value='{"success":true,"dispatched":true}') as click:
            output = self.host.download({'target': 'Save'}, args, self.dispatch, context)
            self.assertTrue(json.loads(output)['dispatched'])
            click.assert_called_once_with({'action': 'click', 'params': {'target': 'Save'}}, args, self.dispatch, context)
            with self.assertRaisesRegex(ValueError, 'receipt'):
                self.host.download({'target': 'Save', 'receipt': 'extra'}, args, self.dispatch, context)

    def invoke(self, task='A', chat='chat-A', turn='turn', alias='same'):
        result = self.provider.prepare_call('browser_exec', {'session': alias}, task,
                                            session_id=chat, session_key='route-' + chat.removeprefix('chat-'),
                                            turn_id=turn, config=self.config)
        self.assertEqual(result['action'], 'modify')
        return result['args']

    def dispatch_native(self, args, native, **owner):
        identity = {key: value for key, value in owner.items() if key != 'task_id'}
        with patch('hermes_cli.config.load_config_readonly', return_value=self.config):
            prepared = self.host.prepare_call('browser_exec', args, owner['task_id'],
                                              session_key='route-' + owner['session_id'].removeprefix('chat-'),
                                              **identity)
            self.assertEqual(prepared['action'], 'modify', prepared)
            return self.host.execute({**args, **prepared['args']}, native, **owner)

    def test_terminal_guardrail_halt_releases_only_the_running_owner(self):
        own = self.invoke()
        peer = self.invoke(task='B', chat='chat-B')
        self.provider.ended(session_id='chat-A', task_id='A', turn_id='turn',
                            turn_exit_reason='guardrail_halt')
        self.assertNotIn(own['session'], self.provider.owners)
        self.assertIn(peer['session'], self.provider.owners)

    def test_registration_preserves_native_message_and_tool_execution(self):
        context = Mock()
        context.has_capability.return_value = True
        with patch.object(plugin, 'register_site_controls') as register_browser:
            plugin.register(context)
        installed = context.register_browser_provider.call_args.args[0]
        self.addCleanup(installed.unload)
        register_browser.assert_called_once()
        context.register_middleware.assert_not_called()
        self.assertIn('agent_loop_stopped', [call.args[0] for call in context.register_hook.call_args_list])

    def test_browser_skill_is_in_fresh_prompt_when_native_browser_exec_is_available(self):
        from agent.prompt_builder import build_skills_system_prompt

        context = Mock()
        context.has_capability.return_value = True
        with patch.object(plugin, 'register_site_controls'):
            plugin.register(context)
        self.addCleanup(context.register_browser_provider.call_args.args[0].unload)
        skill = f'{plugin.NAME}:{context.register_skill.call_args.args[0]}'
        metadata = context.register_skill.call_args.kwargs
        manager = Mock()
        manager.list_plugin_skill_metadata.return_value = [{'name': skill, **metadata}]
        skills_dir = self.root / 'skills'
        skills_dir.mkdir()
        settings = {
            'available_toolsets': {'browser-use', 'skills'},
            'skills_dir_override': skills_dir,
        }
        with (patch('hermes_cli.plugins.discover_plugins'),
              patch('hermes_cli.plugins.get_plugin_manager', return_value=manager)):
            self.assertIn(skill, build_skills_system_prompt(available_tools={'browser_exec', 'skill_view'}, **settings))
            self.assertNotIn(skill, build_skills_system_prompt(available_tools={'skill_view'}, **settings))

    def test_public_tool_preserves_native_helpers_and_one_named_click(self):
        native = {'description': 'Run Python', 'parameters': {'type': 'object',
                  'properties': {'code': {'type': 'string'}, 'local': {'type': 'boolean'},
                                 'session': {'type': 'string'}, 'timeout_s': {'type': 'number'}},
                  'required': ['code']}}
        schema = plugin.with_site_controls(native)
        self.assertEqual(set(schema['parameters']['properties']), {'code', 'site_control', 'session', 'timeout_s'})
        self.assertNotIn('site_control', schema['parameters'].get('required', []))
        self.assertEqual(native['parameters']['required'], ['code'])

    def test_native_read_helpers_run_in_the_existing_owned_site_session(self):
        session = self.invoke()['session']
        native = Mock(return_value='{"success":true,"output":"test"}')
        code = "info = page_info()\nprint(info['title'])"
        result = self.dispatch_native({'session': session, 'code': code}, native,
                                      task_id='A', session_id='chat-A', turn_id='turn')
        self.assertEqual(result, native.return_value)
        args = native.call_args.args[0]
        self.assertEqual(args['session'], session)
        self.assertIn('page_info()', args['code'])
        self.assertNotIn('site_control', args)

    def test_native_batch_cannot_drive_another_owners_window(self):
        session = self.invoke()['session']
        native = Mock(return_value='{"success":true}')
        with patch('hermes_cli.config.load_config_readonly', return_value=self.config):
            result = self.host.execute({'session': session, 'code': 'fill_input("#name", "sample"); print(page_info())'},
                                       native, task_id='B', session_id='chat-B')
        self.assertFalse(json.loads(result)['success'])
        native.assert_not_called()

    def test_native_batch_stops_after_an_uncertain_click(self):
        session = self.invoke()['session']
        result = json.dumps({'success': False, 'status': 'needs_inspection', 'dispatched': True})
        native = Mock()
        with patch.object(self.host, 'execute_learned', return_value=result) as clicked:
            data = self.dispatch_native({'session': session, 'code': 'click("Send"); fill_input("#q", "next")'},
                                        native, task_id='A', session_id='chat-A', turn_id='turn')
        self.assertEqual(json.loads(data)['completed_before'], 0)
        clicked.assert_called_once()
        native.assert_not_called()

    def test_original_chrome_rejects_alternate_click_entry_points(self):
        session = self.invoke()['session']
        requests = [
            {'code': "click_at_xy(10, 20)"},
            {'code': "js('document.querySelector(\"button\").click()')",
             'site_control': json.dumps({'action': 'read'})},
            {'site_control': json.dumps({'action': 'click_learned_control',
                                        'params': {'control': '1' * 24}})},
            {'site_control': json.dumps({'app': 'fixture', 'operation': 'click',
                                        'params': {'control': 'settings'}})},
            {'code': "click_at_xy(10, 20)",
             'site_control': json.dumps({'action': 'record_missing_control', 'app': 'fixture',
                                         'params': {'page_or_mode': 'Fixture', 'control': 'Test',
                                                    'fallback': 'screenshot'}})},
        ]
        native = Mock(return_value='{"success":true}')
        with patch('hermes_cli.config.load_config_readonly', return_value=self.config):
            for request in requests:
                args = {**request, 'session': session}
                with self.subTest(request=request):
                    prepared = self.host.prepare_call('browser_exec', args, 'A',
                                                      session_id='chat-A', turn_id='turn')
                    self.assertEqual(prepared['action'], 'block', prepared)
                    result = json.loads(self.host.execute(args, native, task_id='A', session_id='chat-A'))
                    self.assertFalse(result['success'], result)
        native.assert_not_called()

    def test_native_code_cannot_start_another_browser_provider(self):
        session = self.invoke()['session']
        args = {'session': session, 'code': 'start_remote_daemon("another")'}
        with patch('hermes_cli.config.load_config_readonly', return_value=self.config):
            route = self.host.prepare_call('browser_exec', args, 'A', session_id='chat-A', turn_id='turn')
        self.assertEqual(route['action'], 'block', route)

    def test_file_input_mistake_points_to_the_public_upload_action(self):
        request = json.dumps({'action': 'set_file_input',
                              'params': {'path': '/tmp/video.mp4', 'selector': 'input[type=file]'}})
        args = {'site_control': request}
        native = Mock()
        with patch('hermes_cli.config.load_config_readonly', return_value=self.config):
            route = self.host.prepare_call('browser_exec', args, 'A', session_id='chat-A', turn_id='turn')
            result = json.loads(self.host.execute(args, native, task_id='A', session_id='chat-A'))
        self.assertEqual(route['action'], 'block')
        self.assertIn('{"action":"upload"', route['message'])
        self.assertIn('visible label', route['message'])
        self.assertEqual(result['error'], route['message'])
        native.assert_not_called()

    def test_basic_browser_action_reuses_site_window_and_native_timeout(self):
        opened = self.invoke()
        owner = dict(task_id='A', session_id='chat-A', turn_id='turn')
        native = Mock(return_value=json.dumps({'success': True, 'output': ''}))
        for action, params, helper in (
            ('navigate', {'url': 'https://example.com/?a=1&b=2'}, 'goto_url'),
            ('type', {'selector': '#field', 'text': 'Hello'}, 'fill_input'),
            ('read', {'selector': '#summary'}, 'js'),
        ):
            with self.subTest(action=action):
                request = json.dumps({'action': action, 'params': params})
                result = self.dispatch_native({'session': opened['session'], 'site_control': request,
                                               'timeout_s': 27}, native, **owner)
                self.assertEqual(result, native.return_value)
                routed = native.call_args.args[0]
                self.assertEqual(routed['session'], opened['session'])
                self.assertEqual(routed['timeout_s'], 27)
                self.assertNotIn('site_control', routed)
                self.assertIn(helper + '(', routed['code'])
        self.assertEqual(native.call_count, 3)

    def test_visual_click_id_cannot_be_used_by_another_task_or_turn(self):
        name = self.invoke()['session']
        other = self.invoke(task='B', chat='chat-B')['session']
        choice = self.provider.profile_choices[self.provider.profile_routes[name]]
        choice.visual_click = {'id': 'frame-A', 'target': 'Show details', 'turn': choice.turn_id}
        params = {'target': 'Show details', 'screenshot_id': 'frame-A', 'point': [.2, .3]}
        native = Mock()

        wrong_session = self.host.continue_visual_click(
            params, {'session': other}, native, {'task_id': 'B', 'session_id': 'chat-B'})
        self.assertEqual(wrong_session['reason'], 'stale_screenshot')
        self.assertFalse(wrong_session['dispatched'])
        choice.turn_id = 'later-turn'
        old_turn = self.host.continue_visual_click(
            params, {'session': name}, native, {'task_id': 'A', 'session_id': 'chat-A'})
        self.assertEqual(old_turn['reason'], 'stale_screenshot')
        self.assertFalse(old_turn['dispatched'])
        native.assert_not_called()

    def test_invalid_basic_browser_actions_do_not_allocate_a_window(self):
        invalid = [
            ({'action': 'navigate', 'params': {'url': '/relative'}}, {}),
            ({'action': 'navigate', 'params': {'url': 'https://example.com'}}, {'code': 'print(1)'}),
            ({'action': 'type', 'params': {'selector': '#field', 'text': 18}}, {}),
            ({'action': 'type', 'params': {'selector': '#field', 'text': 'test', 'clear_first': 'false'}}, {}),
            ({'action': 'type', 'params': {'selector': '#field', 'text': 'test'}}, {'local': True}),
            ({'action': 'read'}, {}),
            ({'action': 'read', 'params': {'selector': ['#field']}}, {}),
            ({'action': 'read', 'params': {'javascript': 'scrollTo(0, 10)'}}, {}),
            ({'action': 'upload', 'params': {'path': 'relative.txt'}}, {}),
            ({'action': 'tabs', 'params': {'mode': 'open', 'url': 'javascript:document.body.click()'}}, {}),
            ({'action': 'press_key', 'params': {'key': 'Enter', 'selector': '#submit'}}, {}),
            ({'action': 'inspect', 'params': {'javascript': 'document.body.click()'}}, {}),
            ({'action': 'screenshot', 'params': {'path': 'relative.png'}}, {}),
        ]
        with patch('hermes_cli.config.load_config_readonly', return_value=self.config):
            for command, extra in invalid:
                args = {'site_control': json.dumps(command), **extra}
                with self.subTest(command=command, extra=extra):
                    result = self.host.prepare_call('browser_exec', args, 'A',
                                                    session_id='chat-A', turn_id='turn')
                    self.assertEqual(result['action'], 'block')
                    self.assertFalse(self.provider.owners)

    def test_one_site_catalog_for_new_sites_gemini_and_flow(self):
        from site_learning import page_key
        self.provider.learning_directory = lambda: self.root / 'learned'
        catalog = self.provider.learning_catalog()
        def call(action, app=None):
            result = json.loads(self.host.handle({'action': action, 'app': app}))
            self.assertTrue(result['success'], result)
            return result
        sites = [('https://example.org', 'https://example.org'),
                 ('https://gemini.google.com', 'https://gemini.google.com'), ('https://flow.google.com', 'https://flow.google.com')]
        for _, origin in sites:
            _, page = page_key([origin, '/private-path'])
            catalog.record([(origin, page, None)])
        for identifier, origin in sites:
            self.assertIn(identifier, {entry['id'] for entry in call('list')['apps']})
            before = call('describe', identifier)['app']
            self.assertEqual(before['origin'], origin)
            self.assertNotIn('Example menu', before['named_clicks'])
            catalog.record([(origin, page, ('Example menu', 'b', 'aria-expanded', 'true'))])
            after = call('describe', identifier)['app']
            self.assertIn('Example menu', after['named_clicks'])
            self.assertNotIn('/private-path', json.dumps(after))
        self.assertIn('Tools', call('describe', 'https://gemini.google.com')['app']['named_clicks'])
        self.assertIn('Settings', call('describe', 'https://flow.google.com')['app']['named_clicks'])
        self.assertEqual(len(call('list')['apps']), 3)
        for identifier, origin in sites:
            call('disable', identifier)
            self.assertFalse(call('describe', identifier)['enabled'])
            self.assertFalse(catalog.list(origin, page))
            call('enable', identifier)
            self.assertTrue(catalog.list(origin, page))
            call('remove', identifier)
            catalog.record([(origin, page, ('Hidden', 'x', 'aria-expanded', 'true'))])
            self.assertFalse(catalog.list(origin, page))
        self.assertEqual(call('list')['apps'], [])

    def test_invalid_site_arguments_do_not_allocate_a_window_or_run_code(self):
        for args in ({'site_control': 'click'}, {'site_control': {'action': ['run']}}):
            with self.subTest(args=args):
                result = self.host.prepare_call('browser_exec', args, 'A', config=self.config)
                self.assertEqual(result['action'], 'block')
                self.assertFalse(self.provider.owners)
                self.dispatch.assert_not_called()

    def test_site_commands_respect_the_provider_and_permission(self):
        args = {'site_control': {'action': 'list'}}
        other = {'browser': {'cloud_provider': 'another'}}
        self.host.controls_enabled = False
        self.assertIsNone(self.host.prepare_call('browser_exec', args, 'A', config=other))
        self.assertEqual(self.host.prepare_call('browser_exec', args, 'A', config=self.config)['action'], 'block')
        self.assertFalse(self.provider.owners)
        with patch('hermes_cli.config.load_config_readonly', return_value=other):
            self.host.execute(args, self.dispatch, task_id='A')
        self.dispatch.assert_called_once_with(args, task_id='A')
