import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.cards import Cards
from original_engine.harness import EngineError, Harness, _environment
from original_engine.private import Destination, Request
from original_engine.task import Identity, Task
from independent_tool import register_independent


class IndependentTests(unittest.TestCase):
    def test_environment_is_closed_and_relay_mandatory(self):
        with patch.dict(os.environ, {'BU_NAME':'peer', 'BU_AUTOSPAWN':'1', 'API_KEY':'secret',
                                     'BH_OWNS_BROWSER':'1', 'BU_CDP_URL':'http://peer'}):
            root = Path('/tmp')
            env = _environment(root, 'ws://127.0.0.1:4000/devtools/browser/'+'a'*43, 'new-owner')
            self.assertEqual(env['BU_NAME'],'new-owner')
            self.assertFalse(set(env) & {'BU_CDP_URL','BU_AUTOSPAWN','API_KEY','BH_OWNS_BROWSER'})
            for key in ('BH_TELEMETRY','BH_UPDATE_CHECK'):
                self.assertEqual(env[key], '0')
            self.assertEqual(env.get('BH_RECORD'), os.environ.get('BH_RECORD'))
            with patch.dict(os.environ, BH_RECORD='1', BH_DOMAIN_SKILLS='1'):
                configured = _environment(root, env['BU_CDP_WS'], 'owner', root / 'workspace')
                self.assertEqual(configured['BH_RECORD'], '1')
                self.assertEqual(configured['BH_DOMAIN_SKILLS'], '1')
                self.assertEqual(configured['BH_AGENT_WORKSPACE'], str(root / 'workspace'))
            with self.assertRaisesRegex(EngineError,'invalid_task_relay'):
                _environment(root,'ws://localhost:9222/devtools/browser/discovery','new-owner')

    def test_engine_no_implicit_runtime_or_ambient_browser(self):
        with self.assertRaisesRegex(EngineError,'engine_not_installed'):
            Harness('python', Mock())
        with self.assertRaisesRegex(EngineError,'invalid_identity'):
            Identity(Path('relative'),'chat','task','local','Default')
        engine = Harness(sys.executable, Mock())
        for url in ('https://user:password@app.example/', 'javascript:foo',
                    'https://host.invalid\\x', 'https://host.invalid/\n'):
            with self.subTest(url=url), self.assertRaisesRegex(EngineError,'invalid_navigation'):
                engine.navigate(url)

    def test_chrome_navigation(self):
        for url in ('file:///tmp/page', 'about:blank', 'chrome://settings/', 'chrome://extensions',
                    'chrome-extension://' + 'a'*32 + '/options.html'):
            Harness.validate_navigation(url)
        for url in ('chrome://user@settings/', 'chrome://settings:80/', 'chrome-extension://example.org/'):
            with self.assertRaisesRegex(EngineError, 'invalid_navigation'):
                Harness.validate_navigation(url)

    def test_single_writer_and_stop_before_start(self):
        session = Mock()
        task = Task(Identity(Path('/tmp'),'chat','task','local','Default'),sys.executable,session)
        with task.lock, self.assertRaisesRegex(EngineError,'writer_busy'):
            task.perform('inspect')
        task.stop()
        with self.assertRaisesRegex(EngineError,'invalid_engine_lifecycle'):
            task.perform('inspect')
        session._start.assert_not_called()

    def test_registration_is_additive_only(self):
        ctx, provider = Mock(), Mock()
        ctx.get_config.return_value = 'native'
        register_independent(ctx,provider)
        ctx.register_tool.assert_not_called()
        ctx.register_system_prompt_section.assert_called_once()
        self.assertEqual(ctx.register_system_prompt_section.call_args.args[0], 'original-chrome.mode')
        ctx, provider = Mock(), Mock()
        ctx.get_config.return_value = 'independent'
        register_independent(ctx,provider)
        self.assertEqual(ctx.register_tool.call_args.kwargs['name'],'original_chrome')
        self.assertNotIn('override',ctx.register_tool.call_args.kwargs)
        ctx.register_system_prompt_section.assert_called_once()
        ctx.register_sdk_button.assert_called_once_with(Cards.prefix, provider.private_cards.press)

    def test_registration_without_sdk_buttons(self):
        ctx = Mock()
        del ctx.register_sdk_button
        register_independent(ctx, Mock(), mode='independent')
        self.assertEqual(ctx.register_tool.call_args.kwargs['name'], 'original_chrome')
        ctx.register_telegram_handler.assert_called_once()

    def test_button_owner_dm_only_and_retire(self):
        cards = Cards()
        d = Destination('9','task','profile','target','doc','https://app.example','report','pin')
        request = Request(d,lambda:d,Mock())
        with self.assertRaisesRegex(ValueError,'owner_dm_required'):
            cards.attach(request,user_id='9',chat_id='7')
        buttons = cards.attach(request,user_id='9',chat_id='9')
        def tap(user,action):
            payload = buttons[action].split(':',1)[1]
            return cards.press(SimpleNamespace(platform='telegram',user_id=user,chat_id=user,payload=payload))
        self.assertEqual(tap('8','cancel'),'unavailable')
        self.assertEqual(tap('9','status'),'waiting')
        self.assertEqual(tap('9','cancel'),'cancelled')
        cards.close()
        self.assertEqual(tap('9','status'),'unavailable')

    def test_only_the_selected_available_provider_suggests_a_tool(self):
        cfg = {'browser': {'cloud_provider':'other'}}
        module = SimpleNamespace(load_config_readonly=lambda: cfg)
        with patch.dict(sys.modules, {'hermes_cli.config':module}):
            for mode,expected,wrong in [('native','browser_exec','original_chrome'),
                                        ('independent','original_chrome','browser_exec')]:
                ctx, provider = Mock(), Mock()
                ctx.get_config.return_value = mode
                provider.name='chrome'
                register_independent(ctx,provider)
                guide=ctx.register_system_prompt_section.call_args.args[1]
                cfg['browser']['cloud_provider']='other'
                self.assertEqual(guide({}),'')
                cfg['browser']['cloud_provider']='chrome'
                provider.is_available.return_value=False
                self.assertEqual(guide({}),'')
                provider.is_available.return_value=True
                self.assertIn(expected,guide({}))
                self.assertNotIn(wrong,guide({}))

    def test_private_surface_dispatch_uses_local_source_without_cross_channel_fallback(self):
        from independent_tool import _delivery_surface

        ctx=Mock()
        def channel(platform='', source='', surface='', current='job', cron=''):
            ctx.session_surface.return_value=surface
            values={'HERMES_SESSION_PLATFORM':platform,'HERMES_SESSION_SOURCE':source,
                    'HERMES_SESSION_ID':current,'HERMES_CRON_SESSION':cron}
            return _delivery_surface(ctx,values.get,'job')

        for local in ('desktop','cli','tui'):
            self.assertEqual(channel(source=local),local)
            self.assertEqual(channel(platform='local',surface=local),local)
            self.assertEqual(channel(surface=local),local)
        self.assertEqual(channel('telegram','desktop','telegram'),'telegram')
        self.assertEqual(channel('telegram','desktop','cli'),'')
        self.assertEqual(channel('api_server','desktop','api_server'),'api_server')
        self.assertEqual(channel('telegram',current='other'),'')
        self.assertEqual(channel(source='desktop',current=''),'')
        self.assertEqual(channel('local',surface='desktop',cron='job'),'')
        self.assertEqual(channel('local','telegram'),'')
