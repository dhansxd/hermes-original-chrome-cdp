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

    inventory = dict(success=True, device='local', profiles=[
        {'id': 'Default', 'name': 'Work'}, {'id': 'Profile 2', 'name': 'Work'}, {'id': 'Profile 3', 'name': 'Home'}])

    def select(self, profiles, **options):
        return runner.set_automation_profiles('riset', 'hitung_baru', url=self.options['url'],
                                              inventory=self.inventory, profiles=profiles, **options)

    def test_select_one_some_all_and_pause_preserves_scripts_and_progress(self):
        key = self.bind()
        script = f'site-automation-{key}.py'
        counter = runner._Context(None, 'riset', key, '1')
        self.assertEqual(counter.record_new(['A17']), 1)
        self.assertEqual(self.select(['Default'])['active'], {'Default': script})
        pair = self.select(['Profile 2', 'Default'])['active']
        self.assertEqual(set(pair), {'Profile 2', 'Default'})
        self.assertEqual(pair['Default'], script)
        everyone = self.select('all')['active']
        self.assertEqual(set(everyone), {'Default', 'Profile 2', 'Profile 3'})
        self.assertEqual(self.select(['Profile 2', 'Default'])['active'], pair)
        paused = self.select([])
        self.assertEqual(paused['active'], {})
        self.assertCountEqual(paused['paused'], everyone.values())
        self.inactive(key)
        with self.assertRaises(runner._Inactive):
            counter.record_new(['A18'])
        self.install(version='2')
        self.inactive(key)
        disable_site('riset')
        restore_site(lambda _: True, 'riset', '1')
        self.inactive(key)
        self.assertEqual(self.select('all')['active'], everyone)
        self.assertEqual(counter.record_new(['A17', 'A18']), 1)
        self.assertEqual(len(list((self.home / 'scripts').glob('*.py'))), 3)
        remove_site('riset')
        self.install()
        self.inactive(key)
        self.assertNotEqual(self.select(['Default'])['active']['Default'], script)

    def test_profile_choice_separates_accounts_devices_functions_urls_and_inputs(self):
        others = [self.bind(name='ringkas_baru'), self.bind(device='remote'),
                  self.bind(url=self.options['url'] + '?other'), self.bind(inputs={'feed': 'other'})]
        accounts = {'Default': 'shop', 'Profile 2': 'peer'}
        first = self.select(list(accounts), accounts=accounts)['active']
        key = Path(first['Default']).stem.split('-')[-1]
        self.assertEqual(runner._automation('riset', key)[0]['account'], 'shop')
        changed = self.select(['Default'], accounts={'Default': 'other'})['active']
        self.assertNotEqual(changed['Default'], first['Default'])
        self.inactive(key)
        rows = runner.list_automation_profiles('riset', 'hitung_baru', url=self.options['url'], device='local')
        self.assertCountEqual([(r['profile'], r['account'], r['enabled']) for r in rows],
                              [('Default', 'shop', False), ('Profile 2', 'peer', False), ('Default', 'other', True)])
        self.assertEqual(self.select(list(accounts), accounts=accounts)['active'], first)
        for other in others:
            self.assertIsNotNone(runner._automation('riset', other))
        self.assertFalse(self.marker.exists())
        self.assertNotIn('shop', (self.home / 'scripts' / first['Default']).read_text())

    def test_invalid_selection_and_incomplete_account_map_leave_every_job_unchanged(self):
        first = self.select(['Default'], accounts={'Default': 'shop'})
        for profiles, accounts in [(['Default'], None), ('all', None), (['Work'], {}),
                                   (['Profile 2', 'Missing'], {}), ('all', {'Default': 'shop'}),
                                   (['Profile 2'], {'Profile 2': ''}), (['Profile 2'], {'Profile 2': None})]:
            with self.subTest(profiles=profiles, accounts=accounts), self.assertRaises(ValueError):
                self.select(profiles, accounts=accounts)
        self.assertEqual(self.select(['Default'], accounts={'Default': 'shop'}), first)
        self.assertEqual(len(list((self.home / 'scripts').glob('*.py'))), 1)

    def test_pausing_before_effect_preserves_current_tab_steps_and_manual_controls(self):
        key = self.bind(account='shop')
        def inspect():
            self.select([])
            return 'ready'
        result = runner._effect('riset', key, '1', 'mark', 'target', 'e1', inspect,
                                lambda: self.fail('acted after pause'))
        self.assertEqual(result, {'status': 'inactive'})
        self.inactive(key)
        page = {'location.origin': 'https://riset.example', 'location.pathname': '/riset',
                "document.querySelector('main').dataset.current": 'latest'}
        self.assertEqual(runner.run_site_step(page.__getitem__, 'riset', 'tampilan', {}),
                         {'status': 'ok', 'view': 'latest'})
        self.assertIn('terbaru', next(site_manifests('https://riset.example'))['controls'])

    def test_concurrent_selection_reuses_launchers_and_partial_creation_rolls_back(self):
        before = self.select(['Default'])
        original = runner._launcher

        def fail_second(kind, package, file):
            if json.loads(file.read_text())['profile'] == 'Profile 3':
                raise OSError('no space')
            return original(kind, package, file)

        with patch.object(runner, '_launcher', fail_second), self.assertRaises(OSError):
            self.select(['Profile 2', 'Profile 3'])
        self.assertEqual(self.select(['Default']), before)
        self.assertEqual(len(list((_sites() / 'riset/.jobs').glob('*.json'))), 1)
        with ThreadPoolExecutor(max_workers=3) as pool:
            choices = list(pool.map(self.select, ['all'] * 3))
        self.assertEqual(choices, [choices[0]] * 3)
        self.assertEqual(len(list((self.home / 'scripts').glob('*.py'))), 3)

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
