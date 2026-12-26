"""V04: the direct tool and deferred bridge must reject malformed calls before acquiring a writer."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from independent_tool import TOOL, SCHEMA, action_error, register_independent
from plugin import ChromeProvider, NAME


class EnvelopeTests(unittest.TestCase):
    def test_all_documented_actions_with_optional_alias(self):
        # This is only the envelope check: full scope/field validation still happens at use.
        options = {
            'open': dict(url='https://example.com'),
            'new_tab': dict(url='https://example.com'),
            'inspect': dict(target='owned'),
            'act': dict(intent={'origin': 'https://example.com'}),
            'catalog': dict(catalog={'operation': 'pause'}),
            'capabilities': {},
            'private_input': dict(private={'field': 'Document'}, proof={'expect': 'Ready'}),
            'wait_for': dict(proof={'expect': 'Ready'}),
            'monitor': {},
        }
        self.assertEqual(set(options), set(SCHEMA['parameters']['properties']['action']['enum']))
        for action, details in options.items():
            for session in ({}, {'session': ''}, {'session': 'work'}):
                with self.subTest(action=action, session=session):
                    self.assertIsNone(action_error(dict(action=action, **details, **session)))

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
