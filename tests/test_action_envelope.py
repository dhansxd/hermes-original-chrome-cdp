"""V04: the direct tool and deferred bridge must reject malformed calls before acquiring a writer."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from independent_tool import TOOL, SCHEMA, action_error, admission_error, can_start_task, register_independent
from plugin import ChromeProvider, NAME, SessionProfile


class EnvelopeTests(unittest.TestCase):
    def test_all_documented_actions_with_optional_alias(self):
        # This is only the envelope check: full scope/field validation still happens at use.
        options = {
            'open': dict(url='https://example.com'),
            'new_tab': dict(url='https://example.com'),
            'inspect': dict(target='owned'),
            'passkey_prompt': dict(target='owned'),
            'captcha_status': dict(target='owned', wait_for_change=True),
            'act': dict(intent={'origin': 'https://example.com'}),
            'catalog': dict(catalog={'operation': 'pause'}),
            'capabilities': {},
            'live_browser': {},
            'private_input': dict(private={'field': 'Document'}, proof={'expect': 'Ready'}),
            'wait_for': dict(proof={'expect': 'Ready'}),
            'credential': dict(credential={'operation': 'view'}),
            'private_result': dict(result={'operation': 'view'}),
        }
        self.assertEqual(set(options), set(SCHEMA['parameters']['properties']['action']['enum']))
        for action, details in options.items():
            for session in ({}, {'session': ''}, {'session': 'work'}):
                with self.subTest(action=action, session=session):
                    payload = dict(action=action, **details, **session)
                    self.assertIsNone(action_error(payload))
                    self.assertEqual(can_start_task(payload), action in ('open', 'new_tab'))
        self.assertTrue(can_start_task(dict(action='inspect')))
        self.assertTrue(can_start_task(dict(action='inspect', session='work')))

    def test_passkey_trigger_needs_an_owned_target_and_accepts_no_inputs(self):
        for args in ({}, {'target': ''}, {'target': 'tab', 'choice': 'row'}, {'target': 'tab', 'intent': {}}):
            self.assertEqual(action_error(dict(action='passkey_prompt', **args)), 'invalid_browser_arguments')

    def test_empty_email_trigger_only_on_an_open_passkey_target(self):
        request = dict(action='passkey_prompt', target='owned', trigger='empty_email')
        self.assertIsNone(action_error(request))
        self.assertFalse(can_start_task(request))
        self.assertIsNone(action_error(dict(request, trigger='button')))
        focused = dict(request, trigger='focused_email')
        self.assertIsNone(action_error(focused))
        self.assertFalse(can_start_task(focused))
        for args in (
            dict(request, target=''), dict(request, action='inspect'), dict(request, trigger=True),
            dict(focused, target=''), dict(focused, choice='row'), dict(focused, value='x'),
            dict(request, trigger='input'), dict(request, value='x'), dict(request, choice='row'),
        ):
            self.assertEqual(action_error(args), 'invalid_browser_arguments')

    def test_captcha_observation_requires_the_original_target_and_never_allocates(self):
        valid = dict(action='captcha_status', target='owned')
        self.assertIsNone(action_error(valid))
        self.assertFalse(can_start_task(valid))
        for args in (
            {'action': 'captcha_status'},
            dict(valid, target=' '),
            dict(valid, wait_for_change='true'),
            dict(valid, url='https://example.com'),
            {'action': 'inspect', 'wait_for_change': True},
        ):
            self.assertEqual(action_error(args), 'invalid_browser_arguments')

    def test_capabilities_accepts_an_optional_current_tab_id(self):
        request = dict(action='capabilities', target='child')
        self.assertIsNone(action_error(request))
        self.assertFalse(can_start_task(request))
        for target in (' ', 5, None):
            self.assertEqual(action_error(dict(request, target=target)), 'invalid_browser_arguments')

    def test_act_can_address_the_inspected_tab_without_creating_a_session(self):
        intent = dict(origin='https://example.org', action='read_page', effect='read')
        request = dict(action='act', target='current', intent=intent)
        self.assertIsNone(action_error(request))
        self.assertFalse(can_start_task(request))
        self.assertEqual(action_error(dict(request, target='')), 'invalid_browser_arguments')

    def test_invalid_requests_never_allocate_or_echo(self):
        ctx = Mock()
        ctx.get_config.return_value = 'independent'
        provider = ChromeProvider(ctx.get_config)
        self.addCleanup(provider.unload)
        register_independent(ctx, provider)
        handler = ctx.register_tool.call_args.kwargs['handler']
        cfg = {'browser': {'cloud_provider': NAME}}
        for args in (
            {'action': 'bad'},
            {'action': []},
            {'action': 'inspect', 'url': 'https://example.com'},
            {'action': 'act', 'intent': []},
            {'action': 'open', 'url': 'https://example.com', 'private': {'field': 'test-only'}},
            {'action': 'private_input', 'private': 'test-only'},
            {'action': 'wait_for', 'session': {}, 'proof': {'expect': 'Ready'}},
            {'action': 'catalog'},
            {'action': 'capabilities', 'extra': 'test-only'},
            {'action': 'monitor', 'target': 'test-only'},
            {'action': 'monitor'},
            {'action': 'monitor', 'owner': 'test-only'},
        ):
            with self.subTest(keys=list(args)):
                pre = provider.prepare_call(TOOL, args, 'test', session_id='test', config=cfg)
                self.assertEqual(pre['action'], 'block')
                result = json.loads(handler(args, task_id='test', session_id='test'))
                self.assertFalse(result['success'])
                self.assertEqual(result['error'], pre['message'])
                self.assertNotIn('test-only', str((result, pre)))
                self.assertFalse(
                    provider.sessions or provider.independent or provider.owners or provider.profile_choices
                )

    def test_url_refusal_and_failed_resolution_never_allocate_or_echo(self):
        provider = ChromeProvider(lambda k: 'independent' if k == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        cfg = dict(browser=dict(cloud_provider=NAME))
        with patch('tools.url_safety.is_safe_url', side_effect=[False, OSError('test-only')]) as check:
            for action in ('open', 'new_tab'):
                pre = provider.prepare_call(
                    TOOL,
                    dict(action=action, url='https://example.com/test-only'),
                    'task',
                    session_id='chat',
                    session_key='route',
                    config=cfg,
                )
                self.assertEqual(pre, dict(action='block', message='host_url_refused'))
                self.assertFalse(provider.sessions or provider.profile_choices or provider.owners)
        self.assertEqual(check.call_count, 2)

    def test_local_dashboard_uses_browser_policy_and_rechecks_at_dispatch(self):
        ctx = Mock()
        provider = ChromeProvider(lambda key: 'independent' if key == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        register_independent(ctx, provider, mode='independent')
        execute = ctx.register_tool.call_args.kwargs['handler']
        provider.choose_profile = Mock(return_value=Mock())
        provider.allocate_independent = Mock(side_effect=AssertionError('must not allocate a relay'))
        cfg = dict(browser=dict(cloud_provider=NAME))
        url = 'http://127.0.0.1:20128/dashboard'
        ctx.policy.check_navigation.side_effect = [dict(url=url, error=None), dict(url=None, error='blocked')]
        args = dict(action='open', url=url)
        pre = provider.prepare_call(TOOL, args, 'task', session_id='chat', session_key='route', config=cfg)
        self.assertEqual(pre['action'], 'modify')
        result = json.loads(execute(dict(args, **pre['args']), task_id='task', session_id='chat'))
        self.assertEqual(result['error'], 'host_url_refused')
        self.assertEqual(ctx.policy.check_navigation.call_count, 2)
        provider.allocate_independent.assert_not_called()

    def test_loopback_navigation_is_scoped_to_the_local_browser(self):
        provider = ChromeProvider()
        self.addCleanup(provider.unload)
        provider.check_navigation = Mock(side_effect=lambda url: dict(url=url, error=None))
        with patch('tools.url_safety.is_safe_url', return_value=False) as check:
            for url in ('http://localhost:8181/', 'https://[::1]/', 'http://127.0.0.1:20128/'):
                self.assertIsNone(admission_error(dict(action='new_tab', url=url), provider))
            check.assert_not_called()
            for url in ('http://localhost.example.org/', 'http://127.0.0.1@other.test/', 'http://192.168.1.2/'):
                self.assertEqual(admission_error(dict(action='open', url=url), provider), 'host_url_refused')
            provider.default_device = lambda: 'remote'
            self.assertEqual(admission_error(dict(action='open', url='http://localhost/'), provider),
                             'host_url_refused')
            self.assertEqual(provider.check_navigation.call_count, 3)
            self.assertEqual(check.call_count, 4)

    def test_chrome_pages_follow_browser_policy(self):
        provider = ChromeProvider()
        self.addCleanup(provider.unload)
        for url in ('file:///tmp/page', 'about:blank', 'chrome://settings/manageProfile',
                    'chrome://extensions/', 'chrome-extension://' + 'a'*32 + '/'):
            provider.check_navigation = Mock(return_value=dict(url=url, error=None))
            self.assertIsNone(admission_error(dict(action='open', url=url), provider))
            provider.check_navigation.assert_called_once_with(url)
            provider.check_navigation.return_value = dict(url=None, error='blocked')
            self.assertEqual(admission_error(dict(action='new_tab', url=url), provider), 'host_url_refused')

    def test_only_destructive_catalog_changes_need_plugin_approval(self):
        from plugin import approve_browser_step
        for cli in (dict(helper='js'), dict(helper='cdp'), dict(code='print(list_tabs())')):
            self.assertIsNone(approve_browser_step(TOOL, dict(action='act', intent=dict(cli=cli))))
        for operation in ('disable', 'forget', 'disable_site', 'remove_site'):
            reply = approve_browser_step(TOOL, dict(action='catalog', catalog=dict(operation=operation)))
            self.assertEqual(reply['action'], 'approve')

    def test_dispatch_does_not_reuse_an_earlier_url_decision(self):
        ctx = Mock()
        ctx.get_config.return_value = 'independent'
        provider = ChromeProvider(lambda k: 'independent' if k == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        register_independent(ctx, provider)
        execute = ctx.register_tool.call_args.kwargs['handler']
        provider.choose_profile = Mock(return_value=Mock())
        provider.allocate_independent = Mock(side_effect=AssertionError('must not allocate a relay'))
        args = dict(action='open', url='https://example.com')
        cfg = dict(browser=dict(cloud_provider=NAME))
        with patch('tools.url_safety.is_safe_url', side_effect=[True, False]) as check:
            pre = provider.prepare_call(
                TOOL, args, 'task', session_id='chat', session_key='route', config=cfg
            )
            self.assertEqual(pre['action'], 'modify')
            result = json.loads(execute(dict(args, **pre['args']), task_id='task', session_id='chat'))
            self.assertEqual(result, dict(success=False, executor='independent', error='host_url_refused'))
        self.assertEqual(check.call_count, 2)
        provider.allocate_independent.assert_not_called()
        self.assertFalse(provider.sessions or provider.independent)
        provider.finish(task_id='task', completed=True)
        self.assertFalse(provider.owners or provider.profile_choices)

    def test_target_required_requests_do_not_claim_selected_profile(self):
        provider = ChromeProvider(lambda key: 'independent' if key == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        provider.choose_profile = Mock(side_effect=AssertionError('should not select'))
        provider.verify_at = Mock(side_effect=AssertionError('should not verify'))
        for alias in ('default', 'test-only'):
            choice = SessionProfile(('task', 'chat', 'route'), profile=Mock(), alias=alias)
            provider.profile_choices[alias + '-base'] = choice
            for request in (
                dict(action='inspect', target='test-only'),
                dict(action='capabilities'),
                dict(action='act', intent={'label': 'test-only'}),
                dict(action='catalog', catalog={'operation': 'export'}),
                dict(action='private_input', private={'field': 'test-only'}),
                dict(action='wait_for', proof={'expect': 'test-only'}),
            ):
                if alias != 'default':
                    request['session'] = alias
                pre = provider.prepare_call(
                    TOOL,
                    request,
                    'task',
                    session_id='chat',
                    session_key='route',
                    config={'browser': {'cloud_provider': NAME}},
                )
                self.assertEqual(pre, dict(action='block', message='open_site_first'))
                self.assertIs(provider.profile_choices[alias + '-base'], choice)
                self.assertIsNone(choice.writer)
                self.assertFalse(provider.owners or provider.profile_routes or provider.sessions)
        provider.choose_profile.assert_not_called()
        provider.verify_at.assert_not_called()

    def test_lost_task_before_handler_does_not_recreate_its_relay(self):
        ctx = Mock()
        ctx.get_config.return_value = 'independent'
        provider = ChromeProvider(lambda k: 'independent' if k == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        register_independent(ctx, provider)
        execute = ctx.register_tool.call_args.kwargs['handler']
        name = 'test-only'
        choice = SessionProfile(('task', 'chat', 'chat'), profile=Mock(), browser_name=name, writer=TOOL)
        provider.profile_choices[name] = choice
        provider.profile_routes[name] = name
        provider.owners[name] = choice.owner
        provider.allocate_independent = Mock(side_effect=AssertionError('unexpected new relay'))
        try:
            for args in (
                dict(action='inspect', target='test-only'),
                dict(action='act', intent={'label': 'test-only'}),
            ):
                result = json.loads(execute(dict(args, session=name), task_id='task', session_id='chat'))
                self.assertEqual(result, dict(success=False, executor='independent', error='open_site_first'))
            provider.allocate_independent.assert_not_called()
            self.assertFalse(provider.independent)
        finally:
            provider.owners.clear()

    def test_recovery_finishes_the_read_not_just_navigation(self):
        ctx = Mock()
        ctx.get_config.return_value = 'independent'
        provider = ChromeProvider(lambda k: 'independent' if k == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        register_independent(ctx, provider)
        execute = ctx.register_tool.call_args.kwargs['handler']
        name = 'reading'
        choice = SessionProfile(('task', 'chat', 'chat'), profile=Mock(), browser_name=name, writer=TOOL)
        provider.profile_choices[name] = choice
        provider.profile_routes[name] = name
        provider.owners[name] = choice.owner
        provider.windows = Mock()
        task = provider.independent[name] = Mock(phase='active')
        task.engine.relay.private_residue = False
        task.engine.target = 'replacement'
        task.recover_page.return_value = dict(success=True, recovered=True, window_replaced=True,
                                              target='replacement', state={})
        task.perform.return_value = dict(success=True, status='verified', route='dom')
        intent = dict(action='read_page', effect='read', origin='https://example.org',
                      label='content', expect='ready')

        def dispatch(**args):
            return json.loads(execute(dict(args, session=name), task_id='task', session_id='chat'))

        try:
            for action in (dict(action='act', intent=intent), dict(action='capabilities')):
                self.assertEqual(dispatch(**action, target='other')['error'], 'target_lost')
            private = dict(action='private_input', private=dict(origin='https://example.org',
                           purpose='document', fields=[dict(field='Text Editor', kind='note')]))
            self.assertFalse(can_start_task(dict(private, target='other')))
            self.assertEqual(dispatch(**private, target='other')['error'], 'private_destination_changed')
            task.recover_page.assert_not_called()
            provider.windows.mark.assert_not_called()
            with patch('independent_tool.Channels.run', return_value={'status': 'filled'}) as fill:
                self.assertEqual(dispatch(**private, target='replacement')['status'], 'filled')
            self.assertEqual(fill.call_args.kwargs['expected_target'], 'replacement')
            task.engine.target = 'original'
            changed = dispatch(action='act', intent=intent, target='original')
            self.assertEqual(changed['status'], 'not_dispatched')
            self.assertEqual(changed['target'], 'replacement')
            task.perform.assert_not_called()
            task.engine.target = 'replacement'
            result = dispatch(action='act', intent=intent)
            self.assertEqual(result['status'], 'verified')
            self.assertTrue(result['window_replaced'])
            self.assertEqual(result['target'], 'replacement')
            task.perform.assert_called_once()
            self.assertEqual(task.perform.call_args.kwargs['intent'], intent)
            task.perform.reset_mock()
            self.assertTrue(dispatch(action='inspect')['recovered'])
            self.assertFalse(dispatch(action='act', intent=dict(intent, effect='submit'))['success'])
            task.recover_page.return_value['state'] = dict(interruption='dialog_pending')
            self.assertFalse(dispatch(action='act', intent=intent)['success'])
            task.recover_page.return_value.update(state={}, guidance='Inspect the recovered target.')
            ctx.get_config.return_value = None
            interrupted = dict(success=False, site_result='unconfirmed', status='unconfirmed',
                               error='target_lost', interrupted_target='replacement', submits=0)
            # The timer has already removed the old window. A public wait
            # must reach recovery before writing to a replacement lease.
            task.engine.relay.private_phase = False
            provider.windows.mark.side_effect = RuntimeError('Chrome window lease changed.')
            with patch('independent_tool.Channels.run', return_value=interrupted) as wait:
                result = dispatch(action='wait_for', proof=dict(origin='https://example.org', expect='Ready'))
            wait.assert_called_once()
            self.assertTrue(result['recovered'])
            self.assertFalse(result['success'])
            self.assertEqual(result['target'], 'replacement')
            self.assertEqual(result['site_result'], 'unconfirmed')
            self.assertNotIn('interrupted_target', result)
            self.assertEqual(provider.windows.checkpoint.call_args.kwargs['progress'], 'recovered')
            task.perform.assert_not_called()
        finally:
            provider.owners.clear()
            provider.independent.clear()

    def test_inspecting_a_tab_does_not_confirm_an_interrupted_write(self):
        ctx = Mock()
        ctx.get_config.return_value = None
        provider = ChromeProvider(lambda k: 'independent' if k == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        register_independent(ctx, provider, mode='independent')
        execute = ctx.register_tool.call_args.kwargs['handler']
        choice = SessionProfile(('task', 'chat', 'chat'), profile=Mock(), browser_name='work', writer=TOOL)
        provider.profile_choices['work'] = choice
        provider.profile_routes['work'] = 'work'
        provider.owners['work'] = choice.owner
        provider.windows = Mock()
        task = provider.independent['work'] = Mock(phase='unconfirmed')
        task.engine.relay.private_residue = task.engine.relay.private_phase = False
        task.recover_page.return_value = None
        task.router.outstanding = object()
        task.perform.return_value = dict(success=True)
        self.addCleanup(provider.independent.clear)
        self.addCleanup(provider.owners.clear)
        for action in ('inspect', 'capabilities'):
            reply = execute(dict(action=action, session='work'), task_id='task', session_id='chat')
            self.assertTrue(json.loads(reply)['success'])
            receipt = provider.windows.checkpoint.call_args.kwargs
            self.assertEqual(receipt['progress'], 'unconfirmed')
            self.assertIsNone(receipt['navigation'])
        with patch('independent_tool.Channels.run', return_value=dict(success=False)) as wait:
            proof = dict(origin='https://example.org', expect='Ready')
            execute(dict(action='wait_for', session='work', proof=proof), task_id='task', session_id='chat')
        wait.assert_called_once()
        provider.windows.mark.assert_not_called()
        task.router.outstanding = None
        execute(dict(action='act', session='work', intent=dict(action='read_controls', effect='read',
                     origin='https://example.org')), task_id='task', session_id='chat')
        receipt = provider.windows.checkpoint.call_args.kwargs
        self.assertEqual(receipt['progress'], 'unconfirmed')
        self.assertIsNone(receipt['navigation'])
        task.phase = 'active'
        execute(dict(action='inspect', session='work'), task_id='task', session_id='chat')
        self.assertEqual(provider.windows.checkpoint.call_args.kwargs['progress'], 'inspect')

    def test_parked_writer_is_not_disclosed_to_a_different_conversation(self):
        provider = ChromeProvider(lambda k: 'independent' if k == 'execution_mode' else None)
        self.addCleanup(provider.unload)
        choice = SessionProfile(
            ('task', 'chat', 'route'), browser_name='held', turn_id='t1', writer='browser_exec', parked=True
        )
        provider.profile_choices['held'] = choice
        provider.profile_routes['held'] = 'held'

        def attempt(chat, route):
            return provider.prepare_call(
                TOOL,
                dict(action='capabilities', session='held'),
                'another',
                session_id=chat,
                session_key=route,
                turn_id='t2',
                config={'browser': {'cloud_provider': NAME}},
            )

        for chat, route in [('other', 'route'), ('chat', 'other')]:
            blocked = attempt(chat, route)
            self.assertEqual(blocked['action'], 'block')
            self.assertNotIn('writer', blocked['message'])
            self.assertNotIn('native', blocked['message'])
        self.assertIn('Current mode: native', attempt('chat', 'route')['message'])
        self.assertTrue(choice.parked)
        self.assertFalse(provider.sessions or provider.owners)
