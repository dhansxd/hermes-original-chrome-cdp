"""Format 2 jobs are explicit, revocable and separate from action evidence."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import site_runner as runner
from site_packages import _sites, disable_site, install_site, remove_site, restore_site, site_manifests


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home), BU_NAME=''))
        self.source = self.home / 'riset'
        shutil.copytree(Path(__file__).parent / 'fixtures/sites/riset', self.source)
        self.options = dict(url='https://riset.example/riset', profile='Default', device='local')
        self.manifest = self.source / 'manifest.json'
        self.module = self.source / 'automation.py'
        self.marker = self.home / 'executed'
        with self.module.open('a') as f:
            f.write(f'\nfrom pathlib import Path\nPath({str(self.marker)!r}).touch()\n')
            f.write('def hidden(context, inputs): raise AssertionError()\n')
        self.install(version='1')

    def install(self, **changes):
        self.manifest.write_text(json.dumps(dict(json.loads(self.manifest.read_text()), **changes)))
        install_site(lambda _: True, self.source)

    def bind(self, name='hitung_baru', **options):
        script = runner.bind_automation('riset', name, **(self.options | options))
        return Path(script).stem.split('-')[-1]

    def inactive(self, key):
        result = runner.run_automation('riset', key, lambda _: self.fail('Opened Chrome'))
        self.assertEqual(result, {'status': 'inactive'})
        self.assertFalse(self.marker.exists())

    def test_native_step_cannot_load_undeclared_code_or_the_wrong_page(self):
        for name, origin, route in [('hidden', 'https://riset.example', '/riset'),
                                    ('hitung_baru', 'https://other.example', '/riset'),
                                    ('hitung_baru', 'https://riset.example', '/other')]:
            page = {'location.origin': origin, 'location.pathname': route}
            self.assertEqual(runner.run_site_step(page.__getitem__, 'riset', name, {}), {'status': 'inactive'})
            self.assertFalse(self.marker.exists())

    def test_install_lookup_bind_and_wrong_scope_never_import(self):
        self.assertEqual(len(list(site_manifests('https://riset.example'))), 1)
        self.assertFalse((self.home / 'scripts').exists())
        for url in ['https://other.example/riset', 'https://riset.example/other']:
            with self.assertRaises(ValueError):
                self.bind(url=url)
        with self.assertRaises(ValueError):
            self.bind('hidden')
        key = self.bind(inputs={'value': 'private-value'})
        script, = (self.home / 'scripts').glob('*.py')
        self.assertNotIn('private-value', script.read_text())
        self.assertFalse(self.marker.exists())
        copy = self.home / 'other'
        shutil.copytree(self.home / 'plugin-data', copy / 'plugin-data')
        with patch.dict(os.environ, HERMES_HOME=str(copy)):
            self.inactive(key)
        disable_site('riset')
        self.inactive(key)
        restore_site(lambda _: True, 'riset', '1')
        remove_site('riset')
        self.install()
        self.inactive(key)

    def test_removed_function_cannot_reactivate_old_launcher_on_rollback(self):
        key = self.bind()
        self.install(version='2', automations=['hidden'])
        self.inactive(key)
        restore_site(lambda _: True, 'riset', '1')
        self.inactive(key)

    def test_changed_module_never_imported(self):
        key = self.bind()
        with (_sites() / 'riset/1/automation.py').open('a') as f:
            f.write('raise AssertionError()\n')
        with self.assertRaisesRegex(ValueError, 'changed'):
            runner.run_automation('riset', key, lambda _: self.fail('Opened Chrome'))
        self.assertFalse(self.marker.exists())

    def test_replaced_binding_cannot_redirect_old_launcher(self):
        key = self.bind()
        file = _sites() / 'riset/.jobs' / (key + '.json')
        file.write_text(json.dumps(dict(json.loads(file.read_text()), url='https://other.example/riset')))
        self.inactive(key)

    def test_route_or_version_change_stops_current_call(self):
        key = self.bind()
        page = ['https://riset.example', '/other']
        self.assertIsNone(runner._page_binding(lambda _: page, None, 'riset', key, '1'))
        page[1] = '/riset'
        self.assertIsNone(runner._page_binding(lambda _: page, lambda _: self.install(version='2'),
                                               'riset', key, '1'))
        self.assertEqual(runner._page_binding(lambda _: page, None, 'riset', key, '2')['job'], 'hitung_baru')
        self.assertFalse(self.marker.exists())

    def test_native_result_may_contain_the_output_marker(self):
        key = self.bind()
        def call(name, code, timeout_s):
            return {'output': 'AUTOMATION {"ids": ["AUTOMATION sample"]}\n'}
        context = runner._Context(call, 'riset', key, '1')
        self.assertEqual(context.browser('result = {}'), {'ids': ['AUTOMATION sample']})

    def test_concurrent_counts_scoped_to_binding_and_invalid_batch_rolls_back(self):
        key, other = self.bind(), self.bind()
        with ThreadPoolExecutor(max_workers=4) as pool:
            counts = list(pool.map(lambda _: runner._record_new(key, ['A17', 'A17']), range(4)))
        self.assertEqual(sorted(counts), [0, 0, 0, 1])
        self.assertEqual(runner._record_new(other, ['A17']), 1)
        with self.assertRaises(ValueError):
            runner._record_new(key, ['A18', None])
        self.assertEqual(runner._record_new(key, ['A18']), 1)
        self.assertNotIn(b'A17', (_sites().parent / 'automations.sqlite3').read_bytes())

    def test_model_work_is_deduplicated_without_blocking_another_job(self):
        key, counter = self.bind(), self.bind()
        calls = []
        def consume(ids):
            calls.append(ids)
            self.assertEqual(runner._record_new(counter, ids), 2)
            return 'processed'

        def run(_):
            context = runner._Context(None, 'riset', key, '1')
            return context.process_new(['A17', 'A17', 'A18'], consume)

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(run, range(2))), [None, 'processed'])
        self.assertEqual(calls, [['A17', 'A18']])

    def test_failed_or_empty_completion_leaves_all_ids_available(self):
        key = self.bind()
        calls = []
        def complete(messages):
            calls.append(messages)
            if len(calls) == 1:
                raise ConnectionError('private service response')
            return '   ' if len(calls) == 2 else 'done'

        context = runner._Context(None, 'riset', key, '1', complete)
        def run(ids):
            return context.process_new(ids, lambda fresh: context.complete('Summarize', fresh))
        self.assertIsNone(run([]))
        for _ in range(2):
            with self.assertRaisesRegex(RuntimeError, '^model_unavailable$'):
                run(['A17'])
        self.assertEqual(run(['A17']), 'done')
        self.assertIsNone(run(['A17']))
        self.assertEqual(run(['A17', 'A18']), 'done')
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[-1], [{'role': 'system', 'content': 'Summarize'},
                                     {'role': 'user', 'content': '["A18"]'}])

    def test_revocation_during_model_call_discards_result_and_progress(self):
        key = self.bind()
        def complete(messages):
            disable_site('riset')
            return 'stale'
        context = runner._Context(None, 'riset', key, '1', complete)
        with self.assertRaises(runner._Inactive):
            context.process_new(['A17'], lambda ids: context.complete('Summarize', ids))
        restore_site(lambda _: True, 'riset', '1')
        self.assertEqual(runner._record_new(key, ['A17']), 1)

    def test_no_result_or_interruption_keeps_entry_pending(self):
        context = runner._Context(None, 'riset', self.bind(), '1')
        def interrupt(ids):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            context.process_new(['A17'], interrupt)
        self.assertIsNone(context.process_new(['A17'], lambda _: None))
        self.assertEqual(context.process_new(['A17'], list), ['A17'])

    def test_uncertain_click_blocks_competitors_until_evidence_survives_reinstall(self):
        key = self.bind(account='shop')
        clicked = []
        def execute(job, event, evidence, action):
            return runner._effect('riset', job, '1', 'mark', 'target', event, lambda: evidence, action)['status']
        def broken():
            clicked.append(1)
            raise ConnectionError()
        with self.assertRaises(ConnectionError):
            execute(key, 'e1', 'ready', broken)
        remove_site('riset')
        self.install()
        other = self.bind(account='shop', profile='Other')
        self.assertEqual(execute(other, 'e1', 'ready', broken), 'held')
        self.assertEqual(execute(other, 'e2', 'ready', broken), 'held')
        self.assertEqual(execute(other, 'e1', 'verified', broken), 'verified')
        self.assertEqual(execute(other, 'e1', 'ready', broken), 'verified')
        self.assertEqual(execute(other, 'e2', 'ready', lambda: clicked.append(2)), 'held')
        self.assertEqual(clicked, [1, 2])

    def test_disabled_before_intent_does_not_click(self):
        key = self.bind()
        def inspect():
            disable_site('riset')
            return 'ready'
        result = runner._effect('riset', key, '1', 'mark', 'target', 'e1', inspect,
                                lambda: self.fail('clicked'))
        self.assertEqual(result, {'status': 'inactive'})

    def test_concurrent_bindings_share_one_intent_and_accounts_are_independent(self):
        keys = [self.bind(account='shop', profile=p) for p in ['Default', 'Other']]
        clicked = []
        def run(key):
            return runner._effect('riset', key, '1', 'mark', 'row', 'e1', lambda: 'ready',
                                  lambda: clicked.append(1))
        with ThreadPoolExecutor() as pool:
            self.assertEqual(list(pool.map(run, keys)), [{'status': 'held'}] * 2)
        self.assertEqual(clicked, [1])
        run(self.bind(account='peer'))
        self.assertEqual(clicked, [1, 1])
