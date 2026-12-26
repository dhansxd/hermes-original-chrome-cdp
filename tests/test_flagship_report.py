"""Full-turn V38 guardrails. No network, model, or profile required."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flagship_choice import payload

from scripts.report_turn import audited


class TurnAudit(unittest.TestCase):
    def setUp(self):
        self.row = {
            'mode': 'independent',
            'terminal': False,
            'number': 1,
            'group': 'package',
            'corpus': 'visible',
            'channel': 'desktop',
            'calls': ['tool_search', 'tool_describe', 'tool_call'],
            'visible': ['tool_search', 'tool_describe', 'tool_call'],
            'envelope': 'array',
            'writer': True,
            'url': True,
            'minimal': True,
            'resolved': True,
            'host_exact': True,
            'other_writer': '-',
            'notice': False,
            'in_messages': False,
            'flagship': [[12, 5, 1, False]] * 3,
            'search_limit': 1,
            'original_calls': ['tool_search'],
        }

    def test_bounded_lookup_keeps_legacy_failure_and_accounts_for_every_round(self):
        row = audited(self.row, 'independent', False, 1)
        self.assertEqual(row[7], 1)
        self.assertEqual(row[-6:], [1, 0, 3, 36, 15, 0])
        del self.row['search_limit'], self.row['original_calls']
        self.row['flagship'][-1] = [10, None, 1, False]
        self.assertEqual(audited(self.row, 'independent', False, 1)[-6:], [None, 1, 3, 34, None, 0])

    def test_unpaired_or_mixed_runs_never_pass(self):
        for change in (
            {'notice': True},
            {'in_messages': True},
            {'search_limit': True},
            {'search_limit': 26},
            {'original_calls': ['tool_describe']},
            {'flagship': [[1, 1, 1, False]]},
            {'flagship': [[1, 1, 2, False]] * 3},
            {'corpus': 'pilot'},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audited({**self.row, **change}, 'independent', False, 1)

    def test_private_paths_do_not_leave_lab(self):
        request = {
            'prompt': 'home=/lab-person/a cwd=/lab-project/b',
            'message': 'test',
            'schemas': [{'name': 'tool_call'}],
            'history': [],
        }
        with (
            patch.object(Path, 'home', return_value=Path('/lab-person')),
            patch.object(Path, 'cwd', return_value=Path('/lab-project')),
        ):
            data = json.loads(payload(request))
        self.assertEqual(data['model'], 'Flagship')
        self.assertEqual(data['messages'][0]['content'], 'home=/lab/home/a cwd=/lab/project/b')
        for change in ({'message': 'Bearer unexpected'}, {'schemas': [{'name': 'other'}]}):
            with self.subTest(change=change), self.assertRaises((ValueError, RuntimeError)):
                payload({**request, **change})
