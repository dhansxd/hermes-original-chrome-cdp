import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.report_visible import BRIDGE, CHANNELS, GROUPS, SERIES, reduced, report


class SelectionResults(unittest.TestCase):
    def setUp(self):
        self.row = dict(
            mode='independent',
            terminal=False,
            corpus='visible',
            number=1,
            group='package',
            channel='desktop',
            visible=list(BRIDGE),
            calls=['unavailable'],
            direct_only=True,
            writer=False,
            url=False,
            minimal=False,
            resolved=True,
            host_exact=True,
        )

    def test_normalized_bare_name_does_not_score_raw_success(self):
        row = reduced(self.row, 'independent', False, 1)
        self.assertEqual(row[-5:], [0, 0, 0, 1, 1])
        good = dict(
            self.row,
            calls=['tool_search', 'tool_describe', 'tool_call'],
            envelope='array',
            direct_only=False,
            writer=True,
            url=True,
            minimal=True,
        )
        self.assertEqual(reduced(good, 'independent', False, 1)[-5:], [1] * 5)

    def test_missing_and_duplicate_results_do_not_publish_a_report(self):
        with TemporaryDirectory() as tmp:
            prefix = Path(tmp) / 'v'
            output = Path(tmp) / 'results.csv'
            for mode, terminal in SERIES:
                with Path(f'{prefix}-{mode}.log').open('a') as f:
                    for i in range(30):
                        row = dict(
                            self.row,
                            mode=mode,
                            number=i + 1,
                            terminal=terminal,
                            group=GROUPS[i // 10],
                            channel=CHANNELS[i % 3],
                            visible=list(BRIDGE) + (['browser_exec', 'terminal'] if terminal else []),
                        )
                        print(json.dumps(row), file=f)
            path = Path(f'{prefix}-independent.log')
            lines = path.read_text().splitlines()
            for bad in (lines[:-1], lines + lines[:1], lines[:-1] + lines[:1]):
                path.write_text('\n'.join(bad))
                with self.assertRaises(ValueError):
                    report(prefix, output)
                self.assertFalse(output.exists())

    def test_out_of_order_malformed_or_unfiltered_measurement_rejected(self):
        for change in (
            {'number': 2},
            {'channel': 'cli'},
            {'terminal': True},
            {'calls': ['unknown text']},
            {'calls': []},
            {'writer': True},
            {'resolved': False},
            {'minimal': True},
            {'url': 1},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                reduced(dict(self.row, **change), 'independent', False, 1)
