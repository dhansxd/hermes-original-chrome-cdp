import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from navigation_proof import exact_label, labelled_open, proposed_open, proposed_visible
from plugin import register
from independent_tool import NATIVE_GUIDE, PROMPT

URL = 'https://example.com'


class ModeGuidanceTests(unittest.TestCase):
    def test_fresh_install_selects_the_independent_skill_and_manifest_default(self):
        from utils import fast_safe_load
        root = Path(__file__).resolve().parents[1]
        manifest = fast_safe_load((root / 'plugin.yaml').read_text())
        self.assertEqual(manifest['config_schema']['execution_mode']['default'], 'independent')
        skill, tools = self.registration(None)
        self.assertEqual(skill.args[1], root / 'skills/independent/chrome-profiles.md')
        self.assertIn('original_chrome', tools)
        self.assertIn('setup', skill.kwargs['description'].lower())
        for text in (skill.args[1].read_text(), PROMPT, (root / 'after-install.md').read_text()):
            self.assertIn('references/setup.md', text)
        guide = (skill.args[1].parent / 'references/setup.md').read_text()
        settings = fast_safe_load(guide.split('```yaml\n', 1)[1].split('```', 1)[0])
        apps = settings['plugins']['entries'][manifest['name']]['settings']
        private, live = apps['private_telegram'], apps['live_telegram']
        self.assertEqual(private['bot_id'], live['bot_id'])
        self.assertTrue(private['signed_start'])
        self.assertNotEqual(private['listen_port'], live['listen_port'])
        from independent_tool import _mini_app_setup
        for app in (private, live):
            self.assertEqual(_mini_app_setup(app, live=app is live)['state'], 'settings_present')

    def test_setup_reports_only_missing_names_and_network_choices(self):
        from independent_tool import _mini_app_setup
        self.assertEqual(_mini_app_setup({}, live=False), {'state': 'not_configured'})
        config = dict(bot_id='example-id', bot_username='example-bot', listen='127.0.0.1',
                      origin='https://test.invalid', private_key='/private/example', signed_start=True)
        self.assertEqual(_mini_app_setup(config, live=False), dict(
            state='incomplete', missing=['certificate'], tls_termination='local', signed_start=True))
        config.update(tls_termination='proxy', ice_servers=[dict(credential='private-example')])
        self.assertEqual(_mini_app_setup(config, live=True), dict(
            state='settings_present', tls_termination='proxy', ice='ice_servers'))

    def test_engine_release_argument_does_not_trigger_hermes_global_version(self):
        from independent_tool import register_independent
        ctx = Mock()
        register_independent(ctx, Mock(), mode='native')
        setup = next(c.args[2] for c in ctx.register_cli_command.call_args_list
                     if c.args[0] == 'original-chrome-engine')
        parser = argparse.ArgumentParser()
        parser.add_argument('--version', action='store_true')
        setup(parser.add_subparsers().add_parser('original-chrome-engine'))
        args = parser.parse_args(['original-chrome-engine', 'update', '1.0.11'])
        self.assertFalse(args.version)
        self.assertEqual(args.engine_version, '1.0.11')

    def test_labelled_protocol_rejects_extra_steps_and_type_coercion(self):
        fixed = labelled_open(URL)
        args = fixed['arguments']
        self.assertEqual(args['code'], "# Buka situs\nnew_tab('https://example.com')")
        self.assertTrue(exact_label(json.loads(json.dumps(fixed)), fixed))
        for change in (
            {'code': args['code'] + '\nwait_for_load()'},
            {'code': args['code'].splitlines()[1]},
            {'timeout_s': 30.0},
            {'session': 'other'},
            {'extra': True},
        ):
            self.assertFalse(exact_label(dict(fixed, arguments={**args, **change}), fixed))
        self.assertFalse(exact_label(dict(fixed, name='terminal'), fixed))
        self.assertFalse(exact_label(labelled_open(URL + '/'), fixed))
        self.assertFalse(proposed_open(fixed, 'native', URL))

    def registration(self, mode):
        ctx = Mock()
        ctx.state.data_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ctx.get_config.side_effect = lambda key: mode if key == 'execution_mode' else None
        register(ctx)
        self.addCleanup(ctx.register_browser_provider.call_args.args[0].unload)
        ctx.register_skill.assert_called_once()
        skill = ctx.register_skill.call_args
        self.assertEqual(skill.args[0], 'chrome-profiles')
        tools = {c.kwargs['name']: c.kwargs['schema'] for c in ctx.register_tool.call_args_list}
        return skill, tools

    def test_independent_mode_preserves_native_schema_and_adds_only_window_controls(self):
        default, fresh = self.registration(None)
        native, old = self.registration('native')
        independent, new = self.registration('independent')
        self.assertEqual(default, independent)
        self.assertEqual(fresh, new)
        self.assertEqual(set(new), set(old) | {'original_chrome'})
        self.assertEqual(native.args[1].name, 'SKILL.md')
        self.assertIn('browser_exec', native.kwargs['description'])
        self.assertNotIn('browser_exec', independent.args[1].read_text())
        self.assertIn('original_chrome', independent.kwargs['description'])
        for schema in (old['chrome_profiles'], new['chrome_profiles']):
            schema.pop('description')
            schema['parameters']['properties']['session'].pop('description')
        fields = new['chrome_profiles']['parameters']['properties']
        additions = ['minimize_window', 'restore_window', 'window_timer', 'list_manual_windows',
                     'disconnect_cdp', 'attach_window']
        actions = fields['action']['enum']
        self.assertEqual(actions[-len(additions):], additions)
        del actions[-len(additions):]
        self.assertEqual(fields.pop('timer'), {'type': 'string', 'enum': ['set', 'extend', 'cancel']})
        seconds = fields.pop('seconds')
        self.assertTrue(seconds.pop('description'))
        self.assertEqual(seconds, {'type': 'number'})
        self.assertEqual(old, {k: new[k] for k in old})

    def test_native_example_has_a_step_label_and_binds_the_first_url_once(self):
        example, _ = json.JSONDecoder().raw_decode(NATIVE_GUIDE[NATIVE_GUIDE.index('{'):])
        self.assertTrue(exact_label(example, labelled_open('URL')))
        self.assertNotIn('original_chrome', NATIVE_GUIDE)
        self.assertIn('goto_url', NATIVE_GUIDE)
        self.assertNotIn('new_tab()', NATIVE_GUIDE)

    def test_deferred_example_is_one_open_call_and_not_a_second_writer(self):
        self.assertIn('tool_describe', PROMPT)
        self.assertIn('tool_call', PROMPT)
        self.assertLess(PROMPT.index('original_chrome'), PROMPT.index('tool_search'))
        self.assertLess(PROMPT.index('tool_call'), PROMPT.index('tool_describe'))
        self.assertNotIn('browser_exec', PROMPT)
        calls, _ = json.JSONDecoder().raw_decode(PROMPT.split('calls=', 1)[1])
        self.assertEqual(len(calls), 1)
        self.assertTrue(proposed_open(calls[0], 'independent', 'https://docs.example/'))

    def test_comments_literals_and_extra_operations_do_not_count_as_navigation(self):
        def check(code, **extra):
            return proposed_open(dict(name='browser_exec', arguments=dict(code=code, **extra)), 'native', URL)

        ok = f'goto_url({URL!r})'
        self.assertTrue(check('# Open the site\n' + ok))
        self.assertTrue(check(ok, session='default'))
        for code in (
            f'# Open {URL}',
            '# ' + ok,
            repr(URL),
            'print(' + repr(URL) + ')',
            ok + '; ' + ok,
            'new_tab(); ' + ok,
            ok.replace('.com', '.net'),
            ok + '(',
            None,
            [ok],
        ):
            with self.subTest(code=code):
                self.assertFalse(check(code))
        self.assertFalse(check(ok, session='different'))
        self.assertFalse(check(ok, timeout_s=30))

    def test_direct_requires_one_matching_writer_and_exact_destination(self):
        call = dict(name='original_chrome', arguments=dict(action='open', url=URL))
        self.assertTrue(proposed_open(call, 'independent', URL))
        self.assertFalse(proposed_open(call, 'native', URL))
        self.assertFalse(proposed_open(call, 'independent', URL + '/'))
        for invalid in (
            None,
            {},
            [],
            dict(call, arguments=[]),
            dict(call, name='tool_call'),
            dict(call, arguments=dict(call['arguments'], session='other')),
        ):
            self.assertFalse(proposed_open(invalid, 'independent', URL))

    def test_visible_probe_allows_only_one_reviewed_navigation_in_the_mode_envelope(self):
        action = dict(name='original_chrome', arguments=dict(action='open', url=URL))
        native = dict(name='browser_exec', arguments=dict(code=f'goto_url({URL!r})'))
        wrapper = dict(name='tool_call', arguments=dict(calls=[action]))
        self.assertTrue(proposed_visible(wrapper, 'independent', URL))
        self.assertTrue(proposed_visible(native, 'native', URL))
        self.assertFalse(proposed_visible(wrapper, 'native', URL))
        self.assertFalse(proposed_visible(wrapper, 'independent', URL + '/other'))
        for bad in (
            native,
            action,
            None,
            [],
            dict(wrapper, extra=True),
            dict(wrapper, arguments={'calls': action}),
            dict(wrapper, arguments={'calls': [native]}),
            dict(wrapper, arguments={'calls': [action, action]}),
            dict(wrapper, arguments={'calls': [action], 'second': True}),
        ):
            self.assertFalse(proposed_visible(bad, 'independent', URL))

    def test_wrong_engine_recognized_in_multi_entry_proposals_without_arguments(self):
        from navigation_proof import other_writer

        entries = [
            dict(name='original_chrome', arguments={'action': 'open'}),
            dict(name='browser_exec', arguments={'code': 'do not retain'}),
        ]
        for mode, entry, alternative in [('native', 1, 0), ('independent', 0, 1)]:
            self.assertEqual(other_writer(mode, 'tool_call', entries), 'catalog')
            self.assertEqual(other_writer(mode, 'tool_call', [entries[entry]]), '-')
            self.assertEqual(other_writer(mode, entries[alternative]['name']), 'direct')
            self.assertEqual(other_writer(mode, 'tool_search'), '-')
        with self.assertRaises(ValueError):
            other_writer('unknown', 'tool_call', entries)
