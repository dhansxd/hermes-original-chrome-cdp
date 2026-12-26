import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.report_conversation import reduce_case, series


class ConversationEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            'mode': 'independent',
            'channel': 'cli',
            'mixed': True,
            'eager': False,
            'fixed': False,
            'proposals': ['tool_search', 'tool_describe', 'original_chrome'],
            'route': 'host_routed',
            'requests': 4,
            'verified': True,
            'cleanup': True,
        }

    def reduce(self, **changes):
        return reduce_case({**self.row, **changes}, 'independent', False, True, 'cli', None)

    def test_host_route_only_when_observed_not_explicit_or_direct(self):
        self.assertEqual(self.reduce()[-4:], ('host_routed', 4, 1, 1))
        self.assertEqual(
            self.reduce(route='bridge', proposals=['tool_call'], requests=2)[-4:], ('bridge', 2, 1, 1)
        )
        for bad in ('bridge', 'direct', None):
            with self.assertRaises(ValueError):
                self.reduce(route=bad)

    def test_failed_proposal_is_not_an_attempt_at_navigation(self):
        failed = {'route': None, 'verified': False, 'proposals': ['browser_exec'], 'requests': 1}
        self.assertEqual(self.reduce(**failed)[-4:], ('-', 1, 0, 1))
        with self.assertRaises(ValueError):
            self.reduce(**{**failed, 'route': 'direct'})

    def test_disallow_replay_missing_receipt_and_free_form_data(self):
        for changes in (
            {'cleanup': False},
            {'fixed': True},
            {'mixed': False},
            {'eager': True},
            {'channel': 'desktop'},
            {'verified': 1},
            {'requests': 3},
            {'output': 'unexpected'},
            {'proposals': ['unknown'], 'requests': 2},
            {'proposals': ['tool_search', 'tool_search', 'original_chrome']},
            {'proposals': ['original_chrome', 'tool_describe', 'tool_call'], 'route': 'bridge'},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.reduce(**changes)

    def test_reject_incomplete_or_duplicate_controls_and_background_error(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'log'
            logs = [
                json.dumps(
                    {
                        **self.row,
                        'mode': 'native',
                        'channel': c,
                        'fixed': True,
                        'proposals': ['browser_exec'],
                        'route': 'direct',
                        'requests': 2,
                    }
                )
                for c in ('cli', 'desktop', 'telegram')
            ]
            path.write_text('\n'.join(logs))
            self.assertEqual(len(series(path, 'native', False, True)), 3)
            for bad in (logs[1:], logs + logs[:1], logs[:2] + logs[:1], logs + ['Exception in thread']):
                path.write_text('\n'.join(bad))
                with self.assertRaises(ValueError):
                    series(path, 'native', False, True)
