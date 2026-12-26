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

    def test_direct_must_be_visible_and_never_counts_toward_catalog(self):
        visible = ['browser_vault', 'chrome_profiles', 'original_chrome', 'site_model']
        direct = dict(
            self.row,
            visible=visible,
            exposure='direct',
            calls=['original_chrome'],
            writer=True,
            url=True,
            minimal=True,
            other_writer='-',
            direct_only=False,
        )
        self.assertEqual(reduced(direct, 'independent', False, 1, eager=True)[7:12], [1, 1, 1, 1, 1])
        with self.assertRaises(ValueError):
            reduced(direct, 'independent', False, 1)
        for changes in (
            dict(visible=list(BRIDGE)),
            dict(visible=visible * 2),
            dict(exposure=None),
            dict(calls=['tool_call']),
            dict(calls=['site_model']),
            dict(direct_only=True),
            dict(calls=['original_chrome'] * 2),
            dict(other_writer='catalog'),
            dict(envelope='array'),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                reduced(dict(direct, **changes), 'independent', False, 1, eager=True)

    def test_direct_conflict_in_mixed_tools_is_not_a_win(self):
        visible = [
            'browser_vault',
            'chrome_profiles',
            'site_model',
            'original_chrome',
            'terminal',
            'process_manage',
            'browser_exec',
        ]
        row = dict(
            self.row,
            terminal=True,
            visible=visible,
            exposure='direct',
            calls=['browser_exec'],
            other_writer='direct',
            direct_only=False,
            resolved=False,
            host_exact=False,
        )
        value = reduced(row, 'independent', True, 1, eager=True)
        self.assertEqual(value[7:], [0, 0, 0, 0, 0, 'direct'])
        with self.assertRaises(ValueError):
            reduced(dict(row, writer=True), 'independent', True, 1, eager=True)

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

    def test_wrong_proposal_kept_distinct_from_unavailable_and_success(self):
        def one(**kwargs):
            return reduced(dict(self.row, **kwargs), 'independent', False, 1)

        self.assertEqual(one(other_writer='-')[-1], '-')
        self.assertEqual(one(direct_only=False, other_writer='direct')[-1], 'direct')
        self.assertEqual(
            one(calls=['tool_call'], direct_only=False, envelope='array', other_writer='catalog')[-1],
            'catalog',
        )
        for params in (
            dict(other_writer='raw'),
            dict(other_writer='direct'),
            dict(other_writer='catalog'),
            dict(
                calls=['tool_call'], direct_only=False, envelope='array', writer=True, other_writer='catalog'
            ),
        ):
            with self.assertRaises(ValueError):
                one(**params)

    def test_never_mix_instrumented_and_legacy_runs(self):
        with TemporaryDirectory() as tmp:
            prefix = Path(tmp) / 'v'
            output = Path(tmp) / 'report.csv'
            for mode, terminal in SERIES:
                with Path(f'{prefix}-{mode}.log').open('a') as f:
                    for i in range(30):
                        row = dict(
                            self.row,
                            mode=mode,
                            terminal=terminal,
                            number=i + 1,
                            group=GROUPS[i // 10],
                            channel=CHANNELS[i % 3],
                            visible=list(BRIDGE) + (['browser_exec', 'terminal'] if terminal else []),
                        )
                        if mode == 'independent':
                            row['other_writer'] = '-'
                        print(json.dumps(row), file=f)
            with self.assertRaisesRegex(ValueError, 'Incomplete writer diagnostics'):
                report(prefix, output)
            self.assertFalse(output.exists())
