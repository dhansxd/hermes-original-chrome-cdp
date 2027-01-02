import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.catalog import Catalog, scope
from original_engine.effects import effect
from original_engine.router import Router, Intent
from original_engine.task import Identity, Task
from site_packages import PackageView, disable_site, install_site, remove_site, site_manifests


class Cases(unittest.TestCase):
    origin = 'https://reports.example'
    other = 'https://two.example'
    locator = 'main:nth-of-type(1)>button:nth-of-type(3)'

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, BU_NAME='unrelated', HERMES_HOME=str(self.home / 'wrong')))
        self.view = PackageView(self.home)
        self.catalog = Catalog(self.home)
        self.intent = Intent(self.origin, 'report', 'Report', 'Report ready')
        self.page = dict(
            origin=self.origin, path='/report', language='id', layout='wide', frame='main', document='1'
        )
        self.variant = scope(self.page, 'report', 'button', 'Report', '')
        self.marker = self.home / 'executed'
        self.package = dict(
            format=2,
            id='app',
            version='1',
            origins=[self.origin, self.other],
            paths=['/report'],
            controls={'report': {'selectors': ['#show']}},
            automations=['report'],
        )

    def install(self, **overrides):
        source = self.home / 'src'
        source.mkdir(exist_ok=True)
        (source / 'manifest.json').write_text(json.dumps(self.package | overrides))
        (source / 'automation.py').write_text(
            'from pathlib import Path\nPath(' + repr(str(self.marker)) + ').touch()\n'
            'def report(context, inputs): return None'
        )
        with PackageView(self.home).activate():
            install_site(lambda _: True, source)

    def test_repeated_import_keeps_one_inactive_suggestion(self):
        items = [dict(variant=self.variant, action='report', locator=self.locator)]
        for _ in range(2):
            self.catalog.suggest(self.origin, items)
        with self.catalog.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM controls').fetchone()[0], 1)
        self.assertIsNone(self.catalog.lookup(self.origin, self.variant))

    def test_replacement_asks_only_when_automations_are_retired(self):
        from plugin import approve_browser_step, TOOL

        self.install()
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        router = Router(Identity(self.home, 'chat', 'jobs', 'local', 'Default'), engine)
        router.profile_list = Mock(return_value=[Mock(id='Default'), Mock(id='Profile 1')])
        job = dict(origin=self.origin, package='app', job='report')
        router.manage('set_automation_profiles', **job, profiles='all')

        def approve(operation, **details):
            data = dict(action='catalog', catalog=dict(operation=operation, **details))
            return approve_browser_step(TOOL, data, workspace=self.home)

        self.assertIsNone(approve('set_automation_profiles', **job, profiles='all'))
        self.assertEqual(approve('set_automation_profiles', **job, profiles=['Default'])['action'], 'approve')
        self.assertIsNone(approve('restore_site', package='app', version='1'))
        source = self.home / 'src'
        self.assertIsNone(approve('install_site', path=str(source)))
        (source / 'manifest.json').write_text(json.dumps(dict(self.package, version='2', automations=[])))
        self.assertEqual(approve('install_site', path=str(source))['action'], 'approve')
        self.assertFalse(self.marker.exists())

    def test_job_selection_reuses_launchers_without_importing_or_scheduling(self):
        self.install()
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        router = Router(Identity(self.home, 'chat', 'jobs', 'local', 'Default'), engine)
        router.profile_list = Mock(return_value=[Mock(id='Default'), Mock(id='Profile 1')])
        job = dict(origin=self.origin, package='app', job='report', inputs={'range': 'week'})
        change = router.manage('set_automation_profiles', **job, profiles='all')
        router.profile_list.assert_called_once_with('local')
        scripts = change['active']
        self.assertEqual(set(scripts), {'Default', 'Profile 1'})
        for script in scripts.values():
            self.assertTrue((Path(os.environ['HERMES_HOME']) / 'scripts' / script).is_file())
        change = router.manage('set_automation_profiles', **job, profiles=['Default'])
        self.assertEqual(change['active'], {'Default': scripts['Default']})
        self.assertEqual(change['paused'], [scripts['Profile 1']])
        rows = router.manage('list_automation_profiles', **job)['profiles']
        self.assertEqual({r['profile']: r['enabled'] for r in rows}, {'Default': True, 'Profile 1': False})
        self.assertFalse(self.marker.exists())
        self.assertFalse(engine.upstream.called)

    def test_chrome_ui_uses_browser_use_without_web_packages(self):
        engine = Mock(target='tab')
        page = dict(self.page, origin='chrome://settings', path='/manageProfile')
        engine.ui.return_value = dict(status='page', page=page)
        engine.upstream.return_value = dict(status='dispatched', output='settings')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        self.assertEqual(router.capabilities()['packages'], [])
        intent = Intent(page['origin'], 'inspect_tab', 'Page', 'ready', effect='read', cli={'helper': 'page_info'})
        self.assertEqual(router.run(intent)['status'], 'verified')
        engine.upstream.assert_called_once_with(page, intent.cli)

    def test_reading_frame_controls_stays_in_the_same_frame_with_a_top_level_package(self):
        self.install()
        engine = Mock(target='tab')
        page = dict(self.page, frame='same:Report', parent='/')
        engine.ui.side_effect = [dict(status='page', page=page), dict(status='verified', content=[]),
                                 dict(status='page', page=page)]
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        intent = Intent.parse(dict(origin=self.origin, action='read_controls', effect='read', frame='Report'))
        self.assertEqual(router.run(intent)['status'], 'verified')
        self.assertEqual([(c.args[0]['mode'], c.args[0]['frame']) for c in engine.ui.call_args_list],
                         [('page', 'Report'), ('controls', 'Report'), ('page', 'Report')])
        self.assertFalse(self.marker.exists())

    def test_first_public_action_builds_one_site_extension_without_packages(self):
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.upstream.return_value = dict(status='dispatched', output='ok')
        engine.ui.return_value['page'] = dict(self.page, path='/period-marker-437')
        router = Router(Identity(self.home, 'chat', 'one', 'local', 'Default'), engine)
        self.assertEqual(router.run(Intent.parse(dict(cli=dict(helper='page_info'))))['status'], 'dispatched')
        first = self.catalog.extension(self.origin)
        self.assertEqual((first['origin'], first['version'], first['source']), (self.origin, '1', 'learned'))
        self.assertFalse(self.catalog.list(self.origin))
        self.assertFalse((self.home / 'sites').exists())
        second = Router(Identity(self.home, 'other', 'two', 'local', 'Other'), engine)
        self.assertEqual(second.capabilities()['site_extension'], first)
        self.catalog.record(self.origin, self.variant, 'report', self.locator, 'first-doc', 0)
        candidate = second.capabilities()['site_extension']
        self.assertEqual((candidate['id'], candidate['version']), (first['id'], '2'))
        self.assertEqual(second.capabilities()['learned'][0]['state'], 'candidate')
        self.catalog.record(self.origin, self.variant, 'report', self.locator, 'first-doc', 0)
        self.assertEqual(self.catalog.extension(self.origin), candidate)
        self.catalog.record(self.origin, self.variant, 'report', self.locator, 'next-doc', 0)
        latest = second.manage('list_sites', self.origin)['site_extension']
        self.assertEqual((latest['id'], latest['version']), (first['id'], '3'))
        self.assertEqual(second.capabilities()['learned'][0]['state'], 'active')
        self.assertEqual(second.capabilities()['packages'], [])
        self.assertNotIn(b'first-doc', self.catalog.path.read_bytes())
        self.assertNotIn(b'period-marker-437', self.catalog.path.read_bytes())

    def test_learning_does_not_override_existing_site_scope_or_foreign_origins(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        self.install()
        engine.ui.return_value = dict(status='page', page=self.page)
        self.assertIsNone(router.capabilities()['site_extension'])
        self.assertFalse(self.marker.exists())
        for origin in ('chrome://settings', 'about:', 'file://'):
            engine.ui.return_value = dict(status='page', page=dict(self.page, origin=origin))
            self.assertIsNone(router.capabilities()['site_extension'])
        engine.ui.return_value = dict(status='dialog_pending', cli_helpers=['page_info'], cli_parameters={})
        self.assertNotIn('site_extension', router.capabilities())
        engine.ui.return_value = dict(status='page', page=dict(self.page, origin=self.origin + ':8443'))
        other = router.capabilities()['site_extension']
        self.assertEqual(other['origin'], self.origin + ':8443')
        self.assertIsNone(self.catalog.extension(self.origin))

    def test_site_extension_pause_forget_and_concurrent_first_visits(self):
        from concurrent.futures import ThreadPoolExecutor

        def visit(_):
            engine = Mock(target='tab')
            engine.ui.return_value = dict(status='page', page=self.page)
            router = Router(Identity(self.home, 'chat', 'new', 'local', 'Default'), engine)
            return router.capabilities()['site_extension']

        self.catalog.configure(self.origin, 'pause')
        self.assertIsNone(visit(0))
        self.catalog.configure(self.origin, 'resume')
        with ThreadPoolExecutor(max_workers=4) as pool:
            sites = list(pool.map(visit, range(8)))
        self.assertEqual(len(set(s['id'] for s in sites)), 1)
        self.catalog.configure(self.origin, 'pause')
        self.assertTrue(visit(0)['paused'])
        self.catalog.configure(self.origin, 'forget')
        self.assertIsNone(visit(0))
        self.catalog.configure(self.origin, 'resume')
        self.assertNotEqual(visit(0)['id'], sites[0]['id'])

    def test_extension_revision_restores_known_choices_without_activating_imports(self):
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        router = Router(Identity(self.home, 'chat', 'learn', 'local', 'Default'), engine)
        router.capabilities()
        for doc in ('a', 'b'):
            self.catalog.record(self.origin, self.variant, 'report', self.locator, doc, 0)
        result = router.manage('export', self.origin)
        saved = result['site_extension']
        other = 'button:nth-of-type(8)'
        for doc in ('c', 'd'):
            self.catalog.record(self.origin, self.variant, 'report', other, doc, 0)
        def restore(package):
            return router.manage('restore', self.origin, package=package, version=saved['version'])
        with self.assertRaises(ValueError):
            restore('different')
        self.assertEqual(self.catalog.lookup(self.origin, self.variant)['locator'], other)
        latest = restore(saved['id'])['site_extension']
        self.assertGreater(int(latest['version']), int(saved['version']))
        self.assertEqual(self.catalog.lookup(self.origin, self.variant)['locator'], self.locator)
        self.assertEqual(router.manage('export', self.origin)['controls'], result['controls'])
        engine.ui.return_value = dict(status='page', page=dict(self.page, origin=self.other))
        router.manage('import', self.other, suggestions=result['controls'])
        self.assertFalse(self.catalog.lookup(self.other, self.variant))
        engine.ui.return_value = dict(status='page', page=self.page)
        ident = self.catalog.lookup(self.origin, self.variant)['id']
        self.catalog.mark(self.origin, ident, 'disabled')
        with self.assertRaises(ValueError):
            restore(saved['id'])
        self.assertFalse(self.catalog.lookup(self.origin, self.variant))
        self.catalog.configure(self.origin, 'forget', ident)
        with self.assertRaises(ValueError):
            restore(saved['id'])

    def test_recipe_export_import_and_restore_use_the_same_control_version(self):
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        router = Router(Identity(self.home, 'chat', 'learn', 'local', 'Default'), engine)
        router.capabilities()
        names = ['report', 'expand']
        variants = [self.variant, scope(self.page, 'expand', 'button', 'Expand', '')]
        for doc in ('a', 'b'):
            self.catalog.record(self.origin, variants[0], names[0], self.locator, doc, 0)
        second = 'button:nth-of-type(2)'
        self.catalog.record(self.origin, variants[1], names[1], second, 'a', 0)
        self.catalog.sequence(self.origin, 'one', names, variants=variants)
        self.catalog.sequence(self.origin, 'two', names, variants=variants)
        draft = self.catalog.extension(self.origin)
        self.catalog.record(self.origin, variants[1], names[1], second, 'b', 0)
        self.catalog.sequence(self.origin, 'three', names, variants=variants)
        saved = router.manage('export', self.origin)
        revision = saved['site_extension']
        steps, = saved['recipes']
        self.assertEqual(steps, [dict(action=n, variant=v) for n, v in zip(names, variants)])
        other = Router(Identity(self.home / 'other', 'chat', 'import', 'local', 'Default'), engine)
        other.capabilities()
        with self.assertRaises(ValueError):
            other.manage('import', self.origin, suggestions=saved['controls'],
                         recipes=[[steps[0], dict(steps[1], value='not shareable')]])
        self.assertEqual(other.catalog.list(self.origin), [])
        other.manage('import', self.origin, suggestions=saved['controls'], recipes=saved['recipes'])
        self.assertTrue(other.catalog.drafts(self.origin))
        self.assertEqual(other.catalog.recipes(self.origin), {})
        self.assertEqual(other.manage('export', self.origin)['recipes'], [])
        # Re-import cannot downgrade a validated sequence. An explicit rollback
        # can return to its draft, then restore a later validated revision.
        router.manage('import', self.origin, suggestions=saved['controls'], recipes=saved['recipes'])
        self.assertEqual(router.manage('export', self.origin)['recipes'], [steps])
        self.assertEqual(router.manage('export', self.origin)['recipes'], [steps])
        router.manage('restore', self.origin, package=draft['id'], version=draft['version'])
        self.assertFalse(self.catalog.recipes(self.origin))
        self.assertTrue(self.catalog.drafts(self.origin))
        router.manage('restore', self.origin, package=revision['id'], version=revision['version'])
        self.assertEqual(router.manage('export', self.origin)['recipes'], [steps])
        self.catalog.mark(self.origin, self.catalog.lookup(self.origin, self.variant)['id'], 'disabled')
        with self.assertRaises(ValueError):
            router.manage('restore', self.origin, package=revision['id'], version=revision['version'])
        self.assertFalse(self.catalog.recipes(self.origin))

    def test_capabilities_include_cli_names_without_a_second_command(self):
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page, cli_helpers=['js', 'page_info'],
                                      cli_parameters={'js': '(expression)'})
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        info = router.capabilities()
        self.assertEqual(info['origin'], self.origin)
        self.assertNotIn('path', info)
        self.assertEqual(info['cli_helpers'], ['js', 'page_info'])
        self.assertEqual(info['cli_parameters'], {'js': '(expression)'})
        engine.ui.assert_called_once_with(dict(mode='page', cli_helpers=True))
        self.assertNotIn('cli_helpers', self.page)
        engine.upstream.assert_not_called()

    def test_site_management_reuses_installer_and_preserves_the_task_version(self):
        self.install()
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.upstream.return_value = dict(status='dispatched', output=True)
        owner = Identity(self.home, 'chat', 'manage', 'local', 'Default')
        router = Router(owner, engine)
        self.assertEqual(router.capabilities()['packages'][0]['version'], '1')
        folder = self.home / 'src'
        (folder / 'manifest.json').write_text(json.dumps(dict(self.package, version='2')))
        update = router.manage('install_site', self.origin, path=str(folder))
        self.assertEqual(update['version'], '2')
        self.assertEqual(engine.upstream.call_args.args[1]['helper'], 'js')
        self.assertEqual(router.capabilities()['packages'][0]['version'], '1')
        self.assertEqual(Router(owner, engine).capabilities()['packages'][0]['version'], '2')
        router.manage('restore_site', self.origin, package='app', version='1')
        self.assertEqual(Router(owner, engine).capabilities()['packages'][0]['version'], '1')
        router.manage('disable_site', self.origin, package='app')
        self.assertFalse(any(p['enabled'] for p in router.manage('list_sites', self.origin)['packages']))
        router.manage('remove_site', self.origin, package='app')
        self.assertEqual(router.manage('list_sites', self.origin)['packages'], [])
        self.assertFalse(self.marker.exists())

    def test_bound_view_pins_without_host_and_never_runs_on_lookup(self):
        self.install()
        self.assertFalse(self.view.packages(self.origin, '/other'))
        self.assertEqual(self.view.packages(self.origin, '/report')[0]['version'], '1')
        with self.view.activate():
            self.install(version='2')
            self.assertEqual(next(site_manifests(self.origin))['version'], '1')
        self.assertEqual(PackageView(self.home).packages(self.origin, '/report')[0]['version'], '2')
        with self.assertRaisesRegex(ValueError, 'Inactive'):
            self.view.step(self.origin, '/report', 'app', 'report')
        self.assertFalse((self.home / 'wrong').exists())
        self.assertFalse(self.marker.exists())

    def test_read_site_matches_the_pinned_legacy_account_and_item_without_a_click(self):
        catalog = dict(account=dict(selector='header', attribute='data-account'),
                       item=dict(selector='article', attribute='data-id'), control='input')
        source = self.home / 'mail.json'
        source.write_text(json.dumps(dict(format=1, id='mail', version='1',
                                          origins=[self.origin], catalog=catalog)))
        with self.view.activate():
            install_site(lambda _: True, source)
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        page = dict(status='page', page=self.page)
        engine.ui.return_value = page
        info = router.capabilities()['packages'][0]
        self.assertEqual(info['requires'], {'read_site': ['account', 'target']})
        self.assertNotIn('catalog', info)
        args = dict(origin=self.origin, action='read_site', effect='read', account='shop')
        self.assertEqual(router.run(Intent.parse(args))['status'], 'target_required')
        intent = Intent.parse(dict(args, object='new'))
        engine.ui.side_effect = [page, dict(status='matched'), page]
        self.assertEqual(router.run(intent), dict(route='control', package='mail', version='1',
                                                  status='verified', evidence='matched'))
        query = engine.ui.call_args_list[-2].args[0]
        self.assertEqual(query, dict(mode='match', page=self.page, account='shop', object='new',
                                     control=dict(account=catalog['account'], target=catalog['item'],
                                                  selectors=['input'])))
        for status in ('account_mismatch', 'ambiguous_target', 'missing_target', 'no_control'):
            engine.ui.side_effect = [page, dict(status=status)]
            self.assertEqual(router.run(intent), dict(status=status))
        engine.read_page.assert_not_called()
        engine.upstream.assert_not_called()

    def test_restore_never_adds_origins_or_reactivates_stale_view(self):
        self.install()
        self.view.packages(self.origin, '/report')
        with self.view.activate():
            disable_site('app')
        self.view.restore(lambda _: True, 'app', '1', origins=[self.origin])
        with self.assertRaises(ValueError):
            self.view.packages(self.origin, '/report')
        new = PackageView(self.home)
        self.assertFalse(new.packages(self.other, '/report'))
        self.assertTrue(new.packages(self.origin, '/report'))
        with new.activate():
            remove_site('app')
        self.install()
        with self.assertRaises(ValueError):
            new.packages(self.origin, '/report')

    def test_changed_digest_is_not_a_miss(self):
        self.install()
        (self.home / 'sites/app/1/automation.py').write_text('raise RuntimeError')
        with self.assertRaises(ValueError):
            self.view.packages(self.origin, '/report')

    def test_proof_required_per_document_and_private_metadata_absent(self):
        marker = 'personal-marker'
        page = dict(self.page, path='/customers/' + marker)
        variant = scope(page, 'report', 'button', marker, '')
        other = scope(dict(page, language='en'), 'report', 'button', marker, '')
        for document, expected in [('1', 'candidate'), ('1', 'candidate'), ('2', 'active')]:
            self.assertEqual(
                self.catalog.record(self.origin, variant, 'report', self.locator, document, 0), expected
            )
        self.assertFalse(self.catalog.lookup(self.origin, other))
        self.assertFalse(self.catalog.lookup(self.other, variant))
        exported = self.catalog.export(self.origin)
        self.assertEqual(len(exported), 1)
        self.assertNotIn(marker.encode(), self.catalog.path.read_bytes())
        self.catalog.suggest(self.other, exported)
        self.assertFalse(self.catalog.lookup(self.other, variant))
        self.assertEqual(self.catalog.list(self.other)[0]['state'], 'inactive')
        with self.assertRaises(ValueError):
            self.catalog.suggest(self.origin, [dict(exported[0], locator='button[data-secret]')])

    def test_forget_one_control_neither_forgets_neighbors_nor_revives_an_older_locator(self):
        engine = Mock()
        engine.ui.return_value = dict(status='page', page=self.page)
        router = Router(Identity(self.home, 'chat', 'edit', 'local', 'Default'), engine)
        self.catalog.record(self.origin, self.variant, 'report', self.locator, 'a', 0)
        old = self.catalog.lookup(self.origin, self.variant)
        self.catalog.record(self.origin, self.variant, 'report', 'button:nth-of-type(4)', 'b', 0)
        current = self.catalog.lookup(self.origin, self.variant)
        self.catalog.record(self.origin, 'other', 'other', self.locator, 'a', 0)
        router.manage('forget', self.origin, current['id'])
        self.assertIsNone(self.catalog.lookup(self.origin, self.variant))
        self.assertTrue(self.catalog.lookup(self.origin, 'other'))
        self.assertEqual(self.catalog.policy(self.origin), (0, 1))
        router.manage('restore', self.origin, old['id'])
        self.assertEqual(self.catalog.lookup(self.origin, self.variant)['id'], old['id'])

    def test_forget_and_pause_beat_inflight_observation_not_effects(self):
        self.catalog.configure(self.origin, 'pause')
        for generation in (0, 1):
            self.assertIsNone(
                self.catalog.record(self.origin, self.variant, 'report', self.locator, '1', generation)
            )
        self.catalog.configure(self.origin, 'resume')
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '1', 2)
        item = self.catalog.lookup(self.origin, self.variant)
        self.catalog.mark(self.origin, item['id'], 'disabled')
        self.assertTrue(self.catalog.blocked(self.origin, self.variant))
        self.catalog.restore(self.origin, item['id'])
        self.assertTrue(self.catalog.lookup(self.origin, self.variant))
        args = (self.home, self.origin, 'account', 'draft', 'object', 'command')
        action = Mock()
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=action)['status'], 'held'
        )
        self.catalog.configure(self.origin, 'forget')
        self.assertFalse(self.catalog.list(self.origin))
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=action)['status'], 'held'
        )
        action.assert_called_once()

    def test_first_navigation_learns_only_the_public_landing_origin(self):
        task = Task(Identity(self.home, 'chat', 'run', 'local', 'Default'), sys.executable, Mock())
        engine = task.engine
        engine.proc = Mock()
        engine.target = 'first'
        engine.relay.dialog_sessions = set()
        engine.relay._inventory.return_value = [dict(type='page', targetId='first')]
        engine.surface = Mock()
        engine.surface.check.return_value = None
        engine.ui = Mock(return_value=dict(status='page', page=self.page))
        engine.navigate = Mock(return_value=dict(target='first', state=dict(origin=self.origin)))
        task.perform('open', url=self.other + '/redirect')
        first = self.catalog.extension(self.origin)
        self.assertEqual(first['version'], '1')
        self.assertIsNone(self.catalog.extension(self.other))
        engine.inspect = Mock(return_value=dict(target='first', state=dict(
            origin=self.other, interruption='private_or_verification')))
        task.perform('inspect')
        self.assertIsNone(self.catalog.extension(self.other))
        engine.inspect.return_value = dict(target='first', state=dict(origin=self.other))
        task.perform('inspect')
        self.assertEqual(self.catalog.extension(self.other)['version'], '1')
        self.assertEqual(self.catalog.extension(self.origin), first)

    def test_recipes_do_not_skip_an_open_or_join_different_tabs(self):
        task = Task(Identity(self.home, 'chat', 'run', 'local', 'Default'), sys.executable, Mock())
        engine = task.engine
        engine.proc = Mock()
        engine.target = 'first'
        engine.relay.dialog_sessions = set()
        engine.relay._inventory.return_value = [dict(type='page', targetId='first')]
        engine.surface = Mock()
        engine.surface.check.return_value = None

        def step(action):
            engine.ui = Mock(side_effect=[
                dict(status='page', page=self.page), dict(status='ready'),
                dict(status='matched', locator=self.locator), dict(status='dispatched'), dict(status='verified'),
            ])
            self.assertEqual(task.router.run(Intent(self.origin, action, action, 'Done'))['learning'], 'candidate')

        step('report')
        engine.ui = Mock(return_value=dict(status='page', page=self.page))
        engine.navigate = Mock(return_value=dict(target='first', state={}))
        task.perform('open', url=self.origin + '/report')
        step('expand')
        engine.target = 'second'
        step('separate')
        engine.target = 'first'
        step('summary')
        with self.catalog.db() as db:
            saved = [json.loads(row[0]) for row in db.execute('SELECT steps FROM recipes')]
        self.assertEqual([[s['action'] for s in seq] for seq in saved], [['expand', 'summary']])
        self.assertEqual(len(self.catalog.list(self.origin)), 4)

    def test_recipes_cannot_span_forget_in_another_task(self):
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'run', 'local', 'Default'), engine)

        def step(intent):
            engine.ui.side_effect = [
                dict(status='page', page=self.page), dict(status='ready'),
                dict(status='matched', locator=self.locator), dict(status='dispatched'), dict(status='verified'),
            ]
            self.assertEqual(router.run(intent)['learning'], 'candidate')

        def forget():
            self.catalog.configure(self.origin, 'forget')
            self.catalog.configure(self.origin, 'resume')

        def sequences():
            with self.catalog.db() as db:
                return [[s['action'] for s in json.loads(row[0])] for row in db.execute(
                    'SELECT steps FROM recipes WHERE site=?', (self.origin,)
                )]

        step(self.intent)
        forget()
        step(Intent(self.origin, 'expand', 'Show details', 'Details'))
        self.assertEqual(sequences(), [])
        step(Intent(self.origin, 'summary', 'Show summary', 'Summary'))
        self.assertEqual(sequences(), [['expand', 'summary']])

        # A different writer can forget even between recording a verified
        # control and publishing the corresponding sequence.
        publish = router.catalog.sequence

        def interrupt(*args, **kwargs):
            forget()
            publish(*args, **kwargs)

        with patch.object(router.catalog, 'sequence', side_effect=interrupt):
            step(Intent(self.origin, 'chart', 'Show chart', 'Chart'))
        self.assertEqual(sequences(), [])

    def test_disable_during_stale_check_never_overwrites_revocation_or_repairs(self):
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        item = self.catalog.lookup(self.origin, self.variant)
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        repairs = []

        def ui(spec):
            if spec['mode'] == 'page':
                return dict(status='page', page=self.page)
            if spec['mode'] == 'proof':
                return dict(status='ready')
            if spec.get('locator'):
                self.catalog.mark(self.origin, item['id'], 'disabled')
                return dict(status='stale')
            repairs.append(spec['mode'])
            return dict(status='no_control')

        engine.ui.side_effect = ui
        result = router.run(self.intent)
        self.assertEqual(self.catalog.list(self.origin)[0]['state'], 'disabled')
        self.assertEqual(repairs, [])
        self.assertEqual(result['status'], 'inactive')

    def test_late_observation_cannot_override_a_newer_catalog_policy(self):
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        item = self.catalog.lookup(self.origin, self.variant)
        self.catalog.mark(self.origin, item['id'], 'disabled')
        self.catalog.restore(self.origin, item['id'])
        for state in ('stale', 'quarantined'):
            self.assertFalse(self.catalog.mark(self.origin, item['id'], state, generation=0))
        self.assertEqual(self.catalog.list(self.origin)[0]['state'], 'candidate')
        self.assertTrue(self.catalog.mark(self.origin, item['id'], 'stale', generation=2))

    def test_reveal_cannot_continue_after_revocation_loss_of_target_or_pause(self):
        for change in ('pause', 'target', 'malformed', 'policy'):
            with self.subTest(change=change):
                engine = Mock(target='first')
                router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
                active = True

                def ui(spec):
                    nonlocal active
                    if spec['mode'] == 'page':
                        return dict(status='page', page=self.page)
                    if spec['mode'] == 'proof':
                        return dict(status='ready')
                    if spec['mode'] == 'resolve':
                        return dict(status='matched', locator='a:nth-of-type(1)')
                    self.assertEqual(spec['mode'], 'act')
                    self.assertNotIn('afterReveal', spec)
                    if change == 'target':
                        engine.target = 'other'
                    if change == 'pause':
                        active = False
                    if change == 'policy':
                        self.catalog.configure(self.origin, 'pause')
                    return dict(status='revealed', mark=('x' * 64 if change == 'malformed' else 'a' * 64))

                engine.ui.side_effect = ui
                result = router.run(
                    Intent(self.origin, 'report', 'Report', 'Ready', role='link'), active=lambda: active
                )
                self.assertEqual(result, dict(status='inactive', route='dom'))
                self.assertEqual(self.catalog.list(self.origin), [])

    def test_only_one_followup_and_no_automatic_repair_after_reveal(self):
        item = Intent(self.origin, 'report', 'Report', 'Ready', role='link')
        variant = scope(self.page, item.action, item.role, item.label, item.area)
        self.catalog.record(self.origin, variant, 'report', 'a:nth-of-type(1)', '0', 0)
        for final in ('verified', 'stale', 'no_control', 'revealed'):
            with self.subTest(final=final):
                engine = Mock(target='first')
                router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
                engine.ui.side_effect = [
                    dict(status='page', page=self.page),
                    dict(status='revealed', mark='d' * 64),
                    dict(status=final),
                ]
                self.assertEqual(router.run(item), dict(status='state_changed', route='learned'))
                first, second = [call.args[0] for call in engine.ui.call_args_list[1:]]
                self.assertEqual(second, dict(first, afterReveal='d' * 64))
                self.assertEqual(self.catalog.list(self.origin)[0]['successes'], 1)

    def test_only_pre_dispatch_locator_misses_can_repair(self):
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        for failure in (
            'dialog_pending',
            'obstructed',
            'inactive',
            'document_changed',
            'unconfirmed',
            'state_changed',
            'outcome_unknown',
            'verified',
            'ambiguous',
        ):
            with self.subTest(failure=failure):
                engine = Mock()
                router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
                engine.ui.side_effect = [dict(status='page', page=self.page), dict(status=failure)]
                reply = router.run(self.intent)
                self.assertEqual(reply, dict(route='learned', status=failure))
                self.assertEqual([c.args[0]['mode'] for c in engine.ui.call_args_list], ['page', 'act'])
                self.assertEqual(self.catalog.list(self.origin)[0]['successes'], 1)

    def test_no_recipe_until_two_distinct_tasks(self):
        for task in ('one', 'one'):
            self.catalog.sequence(self.origin, task, ['report', 'expand'])
        self.assertFalse(self.catalog.drafts(self.origin))
        self.catalog.sequence(self.origin, 'two', ['report', 'expand'])
        self.assertEqual(len(self.catalog.drafts(self.origin)), 1)
        self.assertFalse((self.home / 'scripts').exists())

    def test_read_content_without_package_is_not_an_editor_assertion(self):
        engine = Mock()
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.read_page.return_value = dict(status='verified', content='Public report')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        intent = Intent(self.origin, 'read_page', 'Content', 'ready', effect='read')
        self.assertEqual(router.run(intent)['content'], 'Public report')
        engine.read_page.assert_called_once_with(self.page, '')
        engine.upstream.assert_not_called()

    def test_public_read_does_not_require_guessing_a_label_or_receipt(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        args = dict(origin=self.origin, action='read_controls', effect='read')
        page = dict(status='page', page=self.page)
        controls = [dict(role='link', label='Reports'), dict(role='button', label='Open')]
        engine.ui.side_effect = [page, dict(status='verified', content=controls), page]
        self.assertEqual(router.run(Intent.parse(args))['content'], controls)
        self.assertEqual(engine.ui.call_args_list[1].args[0],
                         dict(mode='controls', page=self.page, label='', area=''))
        engine.read_page.assert_not_called()
        self.assertEqual(Intent.parse(dict(args, action='read_page')).expect, 'ready')
        info = dict(helper='page_info')
        self.assertEqual(Intent.parse(dict(args, action='info', cli=info)).cli, info)
        for change in (dict(effect='navigate'), dict(effect='interact'),
                       dict(account='team'), dict(action='reports'), dict(expect='Reports')):
            with self.assertRaisesRegex(EngineError, 'invalid_intent'):
                Intent.parse(args | change)

    def test_read_controls_uses_the_requested_label_not_the_whole_page(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        intent = Intent(self.origin, 'read_controls', 'Menu', 'ready', effect='read')
        engine.read_page.side_effect = AssertionError('A label query must not request the page body')
        page = dict(status='page', page=self.page)
        match = dict(status='verified', content=[dict(role='button', label='Main menu')])
        for current in (True, False):
            after = page if current else dict(status='page', page=dict(self.page, document='new'))
            engine.ui.side_effect = [page, match, after]
            reply = router.run(intent)
            self.assertEqual(engine.ui.call_args_list[-2].args[0],
                             dict(mode='controls', page=self.page, area='', label='Menu'))
            if current:
                self.assertEqual(reply, dict(match, route='dom'))
            else:
                self.assertEqual(reply, dict(status='unconfirmed', route='dom'))
        engine.read_page.assert_not_called()
        engine.upstream.assert_not_called()

    def test_hidden_navigation_waits_for_render_without_another_click(self):
        from contextlib import contextmanager

        focused = False

        @contextmanager
        def focus(current_tab):
            nonlocal focused
            self.assertEqual(current_tab()['targetId'], 'tab')
            focused = True
            try:
                yield
            finally:
                focused = False

        for hidden in (True, False):
            engine = Mock(target='tab')
            engine.relay.temporary_focus.side_effect = focus
            calls = []

            def ui(spec):
                calls.append(spec['mode'])
                if spec['mode'] == 'page':
                    return dict(status='page', page=self.page)
                if spec['mode'] == 'proof':
                    return dict(status='verified' if focused else 'ready', hidden=hidden)
                if spec['mode'] == 'resolve':
                    return dict(status='matched', locator=self.locator)
                self.assertFalse(focused)
                return dict(status='dispatched')

            engine.ui.side_effect = ui
            router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine,
                            clock=iter([0, 1, 2]).__next__)
            result = router.run(self.intent)
            self.assertEqual(result['status'], 'verified' if hidden else 'unconfirmed')
            self.assertEqual(calls.count('act'), 1)
            self.assertFalse(focused)
            self.assertEqual(engine.relay.temporary_focus.call_count, int(hidden))

    def test_explore_a_public_control_without_guessing_the_result(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'browse', 'local', 'Default'), engine)
        args = dict(origin=self.origin, action='report', role='button', label='Report')
        page = dict(status='page', page=self.page)
        engine.ui.side_effect = [page, dict(status='ready'), dict(status='matched', locator=self.locator),
                                 dict(status='dispatched'), dict(status='ready')]
        intent = Intent.parse(args)
        reply = router.run(intent)
        self.assertEqual(reply, dict(status='unconfirmed', route='dom', dispatched=True))
        self.assertEqual([c.args[0]['mode'] for c in engine.ui.call_args_list],
                         ['page', 'proof', 'resolve', 'act', 'proof'])
        self.assertFalse(self.catalog.list(self.origin))
        for extra in (dict(expect_role='button'), dict(effect='submit'), dict(effect='interact'),
                      dict(cli=dict(helper='click', code='x')), dict(account='a'), dict(action='dialog.choose')):
            with self.assertRaisesRegex(EngineError, 'invalid_intent'):
                Intent.parse(args | extra)
        self.install()
        router = Router(router.identity, engine)
        engine.ui.side_effect = [page, dict(status='ready'), dict(status='matched', locator=self.locator),
                                 dict(status='dispatched'), dict(status='ready'), page, dict(status='ready')]
        self.assertEqual(router.run(intent), dict(status='unconfirmed', route='control', dispatched=True,
                                                  package='app', version='1'))
        self.assertEqual(router.run(intent)['status'], 'already_dispatched')

    def test_fresh_controls_allow_a_different_click_not_a_replay(self):
        relay = Mock(dialog_sessions=set())
        relay._inventory.return_value = [dict(type='page', targetId='tab')]
        task = Task(Identity(self.home, 'chat', 'work', 'local', 'Default'), sys.executable, relay,
                    clock=iter([0, 2, 3]).__next__)
        engine = task.engine
        engine.proc, engine.target = Mock(), 'tab'
        engine.surface.check = Mock(return_value=None)
        presses = []

        def ui(spec):
            if spec['mode'] == 'page':
                return dict(status='page', page=self.page)
            if spec['mode'] == 'controls':
                return dict(status='verified', content=[dict(role='button', label='Next')])
            if spec['mode'] == 'proof':
                return dict(status='verified' if 'Next' in presses else 'ready')
            if spec['mode'] == 'resolve':
                return dict(status='matched', locator=self.locator)
            self.assertEqual(spec['mode'], 'act')
            presses.append(spec['label'])
            return dict(status='dispatched')

        engine.ui = ui
        first = dict(origin=self.origin, action='open', label='Options', expect='Options menu')
        result = task.perform('act', intent=first)
        self.assertFalse(result['success'])
        self.assertEqual(result['status'], 'unconfirmed')
        self.assertEqual(task.phase, 'unconfirmed')
        controls = task.perform('act', intent=dict(origin=self.origin, action='read_controls', effect='read'))
        self.assertEqual(controls['previous'], 'unconfirmed')
        self.assertEqual(task.phase, 'active')
        self.assertFalse(self.catalog.list(self.origin))
        retry = task.perform('act', intent=dict(first, action='click'))
        self.assertEqual(retry['status'], 'already_dispatched')
        self.assertTrue(task.perform('act', intent=dict(first, label='Next', expect='Done'))['success'])
        self.assertEqual(presses, ['Options', 'Next'])

    def test_missing_control_receipt_shows_current_matches_without_confirming_or_repeating(self):
        engine = Mock(target='tab')
        intent = Intent(self.origin, 'open', 'Open', 'Reports', expect_role='link')
        page = dict(status='page', page=self.page)
        matches = [dict(role='button', label='View reports')]
        for current in (True, False):
            router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine,
                            clock=iter([0, 2]).__next__)
            engine.ui.reset_mock()
            engine.ui.side_effect = [
                page, dict(status='ready'), dict(status='matched', locator=self.locator),
                dict(status='dispatched'), dict(status='ready'), dict(status='verified', content=matches),
                page if current else dict(status='page', page=dict(self.page, document='new')),
            ]
            reply = router.run(intent)
            self.assertEqual(reply['status'], 'unconfirmed')
            self.assertEqual(reply.get('content'), matches if current else None)
            self.assertEqual([c.args[0]['mode'] for c in engine.ui.call_args_list].count('act'), 1)
            self.assertEqual(engine.ui.call_args_list[-2].args[0],
                             dict(mode='controls', page=self.page, label='Reports', area=''))
        self.assertFalse(self.catalog.list(self.origin))
        engine.read_page.assert_not_called()
        engine.upstream.assert_not_called()

    def test_foreground_menu_does_not_unlock_the_page_behind_it(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)

        def ui(spec):
            if spec['mode'] == 'page':
                if not spec.get('front'):
                    return dict(status='dialog_pending')
                return dict(status='page', page=dict(self.page, front=True))
            self.assertTrue(spec['page']['front'])
            return dict(status='verified' if spec['mode']=='controls' else 'ready'
                        if spec['mode']=='proof' else 'no_control')

        engine.ui.side_effect = ui
        search = Intent(self.origin, 'read_controls', 'Reports', 'ready', effect='read')
        self.assertEqual(router.run(search)['status'], 'verified')
        link = Intent(self.origin, 'reports', 'Reports', 'Reports', role='link')
        self.assertEqual(router.run(link)['status'], 'no_control')
        for other in (dict(role='button'), dict(cli={'helper':'press_key'}), dict(account='user'),
                      dict(action='read_page', effect='read', expect='ready')):
            with self.assertRaisesRegex(EngineError, 'dialog_pending'):
                router.run(Intent(**(vars(link) | other)))
        engine.read_page.assert_not_called()
        engine.upstream.assert_not_called()

    def test_capabilities_separate_declared_scheduled_and_interactive_without_execution(self):
        from original_engine import jobs
        self.install(controls=dict(report=dict(selectors=['#show'],
                                               account=dict(selector='header', attribute='data-account'))))
        engine = Mock()
        engine.ui.return_value = dict(status='page', page=self.page)
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        args = self.home, self.origin, '/report', 'app', 'report'
        for effect, expected in [(None, {}), ('scheduled', {}), ('draft', {'report':['draft']}),
                                 ('scheduled', {'report':['draft']}), ('revoke', {})]:
            if effect:
                jobs.review(*args, effect)
            package = router.capabilities()['packages'][0]
            self.assertEqual(package['automations'], ['report'])
            self.assertEqual(package['controls'], ['report'])
            self.assertEqual(package['requires'], {'report': ['account']})
            self.assertEqual(package['interactive_effects'], expected)
            self.assertFalse(self.marker.exists())
        engine.upstream.assert_not_called()

    def test_named_editor_uses_the_cli_helper_instead_of_a_button_press(self):
        control = {'selectors': ['[contenteditable]']}
        self.install(controls={'editor': control})
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.upstream.return_value = dict(status='dispatched')
        router = Router(Identity(self.home, 'chat', 'edit', 'local', 'Default'), engine)
        call = dict(helper='fill_input', args=['draft'])
        intent = Intent.parse(dict(origin=self.origin, action='editor', effect='interact', cli=call))
        result = router.run(intent)
        self.assertEqual(result['control'], 'editor')
        self.assertEqual(result['status'], 'dispatched')
        engine.upstream.assert_called_once_with(self.page, call, preflight=dict(
            mode='preflight', page=self.page, area='', effect='interact', expect='',
            control=control, account='', object=''))
        self.assertFalse(any(c.args[0]['mode']=='act' for c in engine.ui.call_args_list))

    def test_public_interaction_checks_completion_in_same_document(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'work', 'local', 'Default'), engine)
        def ui(spec):
            return dict(status='page', page=self.page) if spec['mode']=='page' else dict(status='verified')
        engine.ui.side_effect = ui
        for effect in ('interact', 'navigate'):
            intent = Intent(self.origin, 'next', 'Next', 'Done', effect=effect, cli={'helper': 'click'})
            self.assertEqual(router.run(intent)['status'], 'verified')
            self.assertEqual(engine.ui.call_args.args[0]['effect'], effect)
        engine.upstream.assert_not_called()

    def test_cli_gesture_uses_its_arguments_not_a_fictitious_button_label(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'gesture', 'local', 'Default'), engine)
        call = dict(helper='scroll', args=[480, 600, 600])
        args = dict(origin=self.origin, action='scroll', effect='interact', cli=call,
                    expect='Add', expect_role='button')
        page = dict(status='page', page=self.page)
        engine.ui.side_effect = [page, page, dict(status='ready'), dict(status='verified')]
        engine.upstream.return_value = dict(status='dispatched')
        self.assertEqual(router.run(Intent.parse(args))['status'], 'verified')
        engine.upstream.assert_called_once_with(self.page, call, preflight=dict(
            mode='preflight', page=self.page, area='', effect='interact', expect='Add', expect_role='button'))
        for bad in (dict(args, expect=''), dict(args, cli=None)):
            with self.assertRaisesRegex(EngineError, 'invalid_intent'):
                Intent.parse(bad)

    def test_single_cli_click_uses_installed_flow_or_button_without_replaying_the_point(self):
        self.install()
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'click', 'local', 'Default'), engine)
        call = dict(helper='click_at_xy', args=[10, 20])
        hit = dict(status='matched', role='button', label='Report', actions=['report'])
        page = dict(status='page', page=self.page)
        flow = Mock(return_value='dispatched')
        router.automations['app', '1', 'report', 'navigate'] = flow
        engine.ui.side_effect = [page, hit, dict(status='ready'), dict(status='ready'), dict(status='verified')]
        result = router.run(Intent.parse(dict(cli=call, expect='Report ready')))
        self.assertEqual((result['route'], result['status']), ('automation', 'verified'))
        flow.assert_called_once()
        engine.ui.side_effect = [page, hit, dict(status='ready'), dict(status='matched', locator=self.locator),
                                 dict(status='dispatched'), dict(status='ready')]
        result = router.run(Intent.parse(dict(cli=call)))
        self.assertEqual((result['route'], result['status']), ('control', 'unconfirmed'))
        flow.assert_called_once()
        engine.upstream.assert_not_called()

    def test_click_matches_local_semantics_but_not_conflicts_or_other_gestures(self):
        from original_engine.harness import EngineError
        self.catalog.record(self.origin, self.variant, 'report', self.locator, 'first', 0)
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'click', 'local', 'Default'), engine)
        call = dict(helper='click_at_xy', kwargs={'x': 5, 'y': 6})
        page = dict(status='page', page=self.page)
        hit = dict(status='matched', role='button', label='Report', actions=[])
        engine.ui.side_effect = [page, hit, dict(status='dispatched'), dict(status='verified')]
        result = router.run(Intent.parse(dict(cli=call, expect='Report ready')))
        self.assertEqual((result['route'], result['status']), ('learned', 'verified'))
        self.assertEqual(engine.ui.call_args_list[2].args[0]['locator'], self.locator)
        engine.ui.side_effect = [page, dict(hit, actions=['one', 'two'])]
        with self.assertRaisesRegex(EngineError, 'ambiguous_control'):
            router.run(Intent.parse(dict(cli=call)))
        engine.upstream.assert_not_called()
        right = dict(helper='click_at_xy', args=[5, 6, 'right'])
        engine.ui.side_effect = [page, page]
        engine.upstream.return_value = dict(status='dispatched')
        router.run(Intent.parse(dict(cli=right)))
        engine.upstream.assert_called_once_with(self.page, right)

    def test_public_cli_timeout_survives_router_restart_and_reconciles_without_replay(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        owner = Identity(self.home, 'chat', 'compose', 'local', 'Default')
        state = 'ready'
        engine.ui.side_effect = lambda spec: (dict(status='page', page=self.page)
                                              if spec['mode'] == 'page' else dict(status=state))
        engine.upstream.side_effect = TimeoutError
        request = Intent.parse(dict(effect='submit', action='send', expect='Sent',
                                    cli=dict(helper='press_key', args=['Enter'])))
        with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
            Router(owner, engine).run(request)
        retry = Intent.parse(dict(effect='submit', action='send', expect='Sent',
                                  cli=dict(code='print("changed approach")')))
        self.assertEqual(Router(owner, engine).run(retry)['status'], 'held')
        state = 'verified'
        self.assertEqual(Router(owner, engine).run(retry)['status'], 'verified')
        engine.upstream.assert_called_once()
        self.assertNotIn(b'changed approach', (self.home / 'automations.sqlite3').read_bytes())

    def test_changed_strategy_checks_the_original_scoped_receipt_only(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'draft', 'local', 'Default'), engine)
        state = 'ready'
        engine.ui.side_effect = lambda spec: (dict(status='page', page=self.page)
                                              if spec['mode'] == 'page' else dict(status=state))
        engine.upstream.side_effect = TimeoutError
        args = dict(origin=self.origin, effect='draft', account='team', object='doc', event='original',
                    expect='Draft saved', action='write', label='Save')
        with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
            router.run(Intent.parse(dict(args, cli=dict(helper='press_key', args=['Enter']))))
        self.assertFalse(router.can_reconcile(Intent.parse(dict(args, event='different'))))
        state = 'verified'
        self.assertEqual(router.reconcile(Intent.parse(args), lambda: True), 'verified')
        engine.upstream.assert_called_once()

    def test_no_receipt_is_not_a_second_dispatch_after_restart(self):
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.upstream.return_value = dict(status='dispatched')
        owner = Identity(self.home, 'chat', 'compose', 'local', 'Default')
        request = Intent.parse(dict(effect='transfer', cli=dict(helper='upload_file', args=['#file', 'report'])))
        self.assertEqual(Router(owner, engine).run(request)['status'], 'dispatched')
        self.assertEqual(Router(owner, engine).run(request)['status'], 'held')
        engine.upstream.assert_called_once()

    def test_public_cli_effect_labels_work_without_event_metadata(self):
        for kind in ('draft', 'submit', 'transfer'):
            for cli in (dict(helper='type_text', args=['text']), dict(code='print(page_info())')):
                for expect in ('', 'Saved'):
                    with self.subTest(effect=kind, cli=next(iter(cli)), expect=expect):
                        engine = Mock(target='tab')
                        router = Router(Identity(self.home, 'chat', 'cli', 'local', 'Default'), engine)
                        page = dict(status='page', page=self.page)
                        engine.ui.side_effect = [page, page, dict(status='verified')]
                        engine.upstream.return_value = dict(status='dispatched')
                        args = dict(effect=kind, cli=cli)
                        if expect:
                            args['expect'] = expect
                        result = router.run(Intent.parse(args))
                        self.assertEqual(result['route'], 'browser_use')
                        self.assertEqual(result['status'], 'verified' if expect else 'dispatched')
                        engine.upstream.assert_called_once()
                        self.assertEqual(engine.upstream.call_args.args, (self.page, cli))
                        self.assertIsNone(router.outstanding)

    def test_cli_tracked_effects_reject_partial_scope(self):
        from original_engine.harness import EngineError

        for kind in ('draft', 'submit', 'transfer'):
            for cli in (dict(helper='type_text', args=['example']), dict(code='print(page_info())')):
                args = dict(cli=cli, effect=kind, expect='Saved', account='editor', object='report', event='one')
                with self.subTest(effect=kind, cli=next(iter(cli))):
                    for missing in (('account', 'object'), ('account', 'event'), ('object', 'event'),
                                    ('event',), ('account',), ('object',)):
                        with self.assertRaisesRegex(EngineError, 'missing_effect_scope'):
                            Intent.parse({k: v for k, v in args.items() if k not in missing})
                    self.assertEqual(Intent.parse(args).cli, cli)
                    with self.assertRaises(EngineError):
                        Intent.parse(dict(args, expect=''))

    def test_cli_implicit_origin_reconciles_only_the_same_request_without_replay(self):
        from original_engine.harness import EngineError

        for kind in ('draft', 'submit', 'transfer'):
            with self.subTest(kind=kind):
                engine = Mock(target='tab')
                state = 'ready'
                page = self.page
                engine.ui.side_effect = lambda s: (dict(status='page', page=page)
                                                   if s['mode'] == 'page' else dict(status=state))
                engine.upstream.side_effect = TimeoutError
                router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
                args = dict(effect=kind, cli=dict(helper='press_key', args=['Enter']), account='editor',
                            object='report', event='one', expect='Saved')
                with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
                    router.run(Intent.parse(args))
                self.assertTrue(router.can_reconcile(Intent.parse(args)))
                for field in ('origin', 'account', 'object', 'event'):
                    self.assertFalse(router.can_reconcile(Intent.parse({**args, field: 'other'})))
                original = Intent.parse(args)
                self.assertEqual(router.reconcile(original, lambda: True), 'held')
                scheduled = Mock()
                same = (self.home, self.origin, 'editor', kind, 'report', 'one')
                self.assertEqual(effect(*same, active=lambda: True, inspect=lambda: 'ready',
                                        act=scheduled)['status'], 'held')
                page = dict(self.page, origin=self.other)
                state = 'verified'
                self.assertEqual(router.reconcile(original, lambda: True), 'held')
                page = self.page
                self.assertEqual(router.reconcile(original, lambda: True), 'verified')
                self.assertEqual(effect(*same, active=lambda: True, inspect=lambda: 'ready',
                                        act=scheduled)['status'], 'verified')
                scheduled.assert_not_called()
                engine.upstream.assert_called_once()

    def test_new_event_cannot_claim_a_pending_events_receipt(self):
        args = (self.home, self.origin, 'editor', 'submit', 'report')
        send = Mock()
        def run(event, state):
            return effect(*args, event, active=lambda: True, inspect=lambda: state, act=send)['status']
        self.assertEqual(run('first', 'ready'), 'held')
        self.assertEqual(run('second', 'verified'), 'held')
        self.assertEqual(run('first', 'verified'), 'verified')
        send.assert_called_once()
        self.assertEqual(run('second', 'ready'), 'held')
        self.assertEqual(send.call_count, 2)

    def test_public_controls_and_cli_on_a_form_share_the_current_page(self):
        from original_engine.harness import _CLIENT

        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'form', 'local', 'Default'), engine)
        page = dict(self.page, form=True)

        def ui(query):
            if query['mode'] == 'controls':
                self.assertEqual(query['page'], page)
                return dict(status='verified', content=[dict(role='button', label='Continue')])
            if query.get('browse'):
                return dict(status='page', page=page)
            return dict(status='private_or_verification')

        engine.ui.side_effect = ui
        read = Intent.parse(dict(origin=self.origin, action='read_controls', effect='read', label='Continue'))
        self.assertEqual(router.run(read)['content'][0]['label'], 'Continue')

        def upstream(selected, call):
            self.assertEqual(selected, page)
            request = dict(operation='cli', target='tab', page=selected, call=call)
            worker = dict(request=request, json=json, switch_tab=Mock(), current_tab=lambda: dict(targetId='tab'),
                          list_tabs=lambda: [dict(targetId='tab', owner='you')],
                          js=lambda expr: ui(json.loads(expr[len(worker['_OC_QUERY']) + 1:-1])))
            with patch('sys.stdout'):
                exec(_CLIENT, worker)
            return worker['reply']['state']

        engine.upstream.side_effect = upstream
        reply = router.run(Intent.parse(dict(cli=dict(code='print("public")'))))
        self.assertEqual(reply['output'], 'public\n')

    def test_cli_operations_do_not_need_site_metadata_or_catalog_names(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'cli', 'local', 'Default'), engine)
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.upstream.return_value = dict(status='dispatched', output=1)
        for args in (dict(cli=dict(code='print(page_info())')),
                     dict(action='step2', effect='interact', cli=dict(helper='scroll', args=[1,2])),
                     dict(action='read_author', cli=dict(helper='js', args=['document.title'])),
                     dict(cli=dict(helper='type_text', args=['text']))):
            result = router.run(Intent.parse(args))
            self.assertEqual(result, dict(route='browser_use', status='dispatched', output=1))
            engine.upstream.assert_called_with(self.page, args['cli'])
        self.assertEqual(engine.upstream.call_count, 4)
        self.assertEqual(router.run(Intent.parse(dict(origin=self.other, cli=dict(helper='scroll')))),
                         dict(status='origin_changed'))
        self.assertEqual(engine.upstream.call_count, 4)

    def test_browser_tabs_on_an_empty_document_need_no_site_match(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'cli', 'local', 'Default'), engine)
        engine.upstream.return_value = dict(status='dispatched', output=[])
        router.run(Intent.parse(dict(cli=dict(helper='list_tabs'))))
        engine.ui.assert_not_called()
        engine.upstream.assert_called_once_with(None, dict(helper='list_tabs'))

    def test_tab_metadata_is_not_a_receipt_after_switch_or_failure(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'cli', 'local', 'Default'), engine)
        intent = Intent.parse(dict(effect='read', cli=dict(helper='current_tab')))
        engine.upstream.return_value = dict(status='helper_unavailable')
        self.assertEqual(router.run(intent)['status'], 'helper_unavailable')

        def switch(page, call):
            engine.target = 'other'
            return dict(status='dispatched', output={'targetId': 'tab'})

        engine.upstream.side_effect = switch
        self.assertEqual(router.run(intent), dict(route='browser_use', status='inactive'))
        self.assertEqual(engine.upstream.call_count, 2)
        engine.ui.assert_not_called()

    def test_public_cli_gesture_can_continue_from_a_fresh_read_without_replay(self):
        relay = Mock(dialog_sessions=set())
        relay._inventory.return_value = [dict(type='page', targetId='tab')]
        task = Task(Identity(self.home, 'chat', 'gesture', 'local', 'Default'), sys.executable, relay)
        engine = task.engine
        engine.proc, engine.target = Mock(), 'tab'
        engine.surface.check = Mock(return_value=None)
        engine.ui = Mock(side_effect=lambda spec: (dict(status='page', page=self.page)
                                                  if spec['mode'] == 'page' else dict(status='ready')))
        engine.upstream = Mock(return_value=dict(status='dispatched', output=None))
        gesture = dict(origin=self.origin, action='scroll', effect='interact', expect='More',
                       cli=dict(helper='scroll', args=[320, 460, 500]))
        result = task.perform('act', intent=gesture)
        self.assertEqual((result['success'], result['status']), (False, 'unconfirmed'))
        self.assertTrue(result['dispatched'])
        self.assertEqual(task.phase, 'unconfirmed')
        engine.read_page = Mock(side_effect=[dict(status='empty'), dict(status='verified', content='New text')])
        read = dict(origin=self.origin, action='read_page', effect='read')
        self.assertFalse(task.perform('act', intent=read)['success'])
        self.assertEqual(task.phase, 'unconfirmed')
        self.assertEqual(task.perform('act', intent=read)['previous'], 'unconfirmed')
        self.assertEqual(task.phase, 'active')
        engine.upstream.assert_called_once()

    def test_cli_navigation_can_continue_on_the_observed_destination_without_replay(self):
        relay = Mock(dialog_sessions=set())
        relay._inventory.return_value = [dict(type='page', targetId='tab')]
        task = Task(Identity(self.home, 'chat', 'navigation', 'local', 'Default'), sys.executable, relay)
        engine = task.engine
        engine.proc, engine.target = Mock(), 'tab'
        engine.surface.check = Mock(return_value=None)
        source = dict(status='page', page=self.page)
        destination = dict(status='page', page=dict(self.page, origin=self.other, document='2'))
        engine.ui = Mock(side_effect=[source, source, dict(status='ready'), dict(status='origin_changed'),
                                      destination, destination])
        engine.upstream = Mock(return_value=dict(status='dispatched'))
        intent = dict(origin=self.origin, action='navigate', label=self.other, expect='Report',
                      cli=dict(helper='goto_url', args=[self.other]))
        result = task.perform('act', intent=intent)
        self.assertFalse(result['success'])
        self.assertEqual(task.phase, 'unconfirmed')
        engine.read_page = Mock(return_value=dict(status='verified', content='New page'))
        read = dict(origin=self.other, action='read_page', effect='read')
        self.assertEqual(task.perform('act', intent=read)['previous'], 'unconfirmed')
        self.assertEqual(task.phase, 'active')
        engine.upstream.assert_called_once()

    def test_unconfirmed_scoped_gesture_is_not_public_exploration(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'gesture', 'local', 'Default'), engine)
        page = dict(status='page', page=self.page)
        engine.ui.side_effect = [page, page, dict(status='ready'), dict(status='ready')]
        engine.upstream.return_value = dict(status='dispatched')
        intent = Intent(self.origin, 'next', 'Next', 'Report', effect='interact', account='team',
                        cli=dict(helper='press_key', args=['ArrowDown']))
        result = router.run(intent)
        self.assertEqual(result['status'], 'unconfirmed')
        self.assertNotIn('dispatched', result)

    def test_public_control_receipt_is_explicit_and_checked_before_click(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        args = dict(vars(self.intent), expect='Reports', expect_role='link')
        for cli in (None, dict(helper='press_key', args=['Enter'])):
            engine.ui.side_effect = lambda spec: (dict(status='page', page=self.page)
                                                  if spec['mode']=='page' else dict(status='verified'))
            self.assertEqual(router.run(Intent.parse(dict(args, cli=cli)))['status'], 'verified')
            spec = engine.ui.call_args.args[0]
            self.assertEqual((spec['mode'], spec['expect_role'], spec['expect']), ('proof','link','Reports'))
        engine.upstream.assert_not_called()
        for change in (dict(expect_role='unknown'), dict(account='team'),
                       dict(effect='submit', account='team', object='a', event='send')):
            with self.assertRaisesRegex(EngineError, 'invalid_intent'):
                Intent.parse(args | change)

    def test_general_cli_uses_same_document_not_a_replacement_for_failed_action(self):
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.upstream.return_value = dict(status='dispatched', output='Public report')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        intent = Intent(self.origin, 'article', 'Content', 'ready', effect='read', cli={'helper':'page_info'})
        self.assertEqual(router.run(intent), dict(route='browser_use', status='verified', output='Public report'))
        engine.upstream.assert_called_once_with(self.page, intent.cli)

    def test_late_public_read_keeps_no_output_after_context_changes(self):
        for cli in (None, {'helper': 'page_info'}):
            for change in ('target', 'document', 'cancel', 'during_check'):
                with self.subTest(cli=cli, change=change):
                    engine = Mock(target='tab')
                    engine.ui.return_value = dict(status='page', page=self.page)
                    router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
                    intent = Intent(self.origin, 'article', 'Content', 'ready', effect='read', cli=cli)
                    active = True

                    def delayed(*args):
                        nonlocal active
                        if change == 'target':
                            engine.target = 'other'
                        elif change == 'document':
                            engine.ui.return_value = dict(status='page', page=dict(self.page, document='next'))
                        elif change == 'cancel':
                            active = False
                        else:
                            def observed(spec):
                                engine.target = 'other'
                                return dict(status='page', page=self.page)
                            engine.ui.side_effect = observed
                        if cli:
                            return dict(status='dispatched', output='late result')
                        return dict(status='verified', content='late result', route='dom')

                    read = engine.upstream if cli else engine.read_page
                    read.side_effect = delayed
                    result = router.run(intent, active=lambda: active)
                    read.assert_called_once()
                    self.assertNotIn('late result', str(result))
                    self.assertEqual(result['status'], 'unconfirmed' if change == 'document' else 'inactive')

    def test_cli_read_not_replaced_by_learned_navigation_with_same_name(self):
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        engine = Mock(target='tab')
        engine.ui.return_value = dict(status='page', page=self.page)
        engine.upstream.return_value = dict(status='dispatched', output='Report text')
        router = Router(Identity(self.home, 'chat', 'read', 'local', 'Default'), engine)
        intent = Intent(self.origin, 'report', 'Report', 'ready', effect='read', cli={'helper':'page_info'})
        self.assertEqual(router.run(intent)['output'], 'Report text')
        self.assertEqual(router.run(Intent(**dict(vars(intent), parameters={'period':'March'})))['status'],
                         'read_contract_required')
        engine.upstream.assert_called_once_with(self.page, intent.cli)

    def test_delayed_write_receipt_survives_inspection_without_a_second_dispatch(self):
        self.install(controls={})
        for kind, cli in [('draft', None), ('transfer', {'helper': 'upload'})]:
            with self.subTest(kind=kind):
                relay = Mock(dialog_sessions=set())
                relay._inventory.return_value = [dict(type='page', targetId='tab')]
                task = Task(Identity(self.home, 'chat', kind, 'local', 'Default'), sys.executable, relay)
                engine = task.engine
                engine.proc, engine.target = Mock(), 'tab'
                engine.resumable = Mock(return_value=True)
                engine.surface.check = Mock(return_value=None)
                state = 'ready'

                def observe(spec):
                    if spec['mode'] == 'page':
                        return dict(status='page', page=self.page)
                    self.assertEqual(spec['mode'], 'proof')
                    return dict(status=state)

                engine.ui = Mock(side_effect=observe)
                sent = Mock(return_value='dispatched')
                task.router.automations[('app', '1', 'report', 'draft')] = sent
                engine.upstream = Mock(return_value=dict(status='dispatched'))
                task.router.clock = Mock(side_effect=[0, 2])
                intent = dict(vars(self.intent), effect=kind, account='team', object='item', event='one', cli=cli)
                self.assertEqual(task.perform('act', intent=intent)['status'], 'held')
                self.assertEqual(task.phase, 'unconfirmed')
                self.assertTrue(task.perform('capabilities')['success'])
                self.assertEqual(task.phase, 'unconfirmed')
                self.assertEqual(task.perform('act', intent=intent)['status'], 'held')
                other = Router(task.identity, engine)
                other.automations.update(task.router.automations)
                self.assertEqual(other.run(Intent.parse(intent))['status'], 'held')
                self.assertIsNone(other.outstanding)
                if cli:
                    relay.disconnected = True
                    relay.private_phase = relay.private_residue = False
                    relay.reconnect_active.return_value = relay._inventory.return_value
                    task._tabs = {'tab', 'other'}
                    fresh = MagicMock(target='tab', relay=relay, ui=Mock(side_effect=observe))
                    fresh.aborted.is_set.return_value = False
                    fresh.surface.check.return_value = None
                    engine.replacement = Mock(return_value=fresh)
                    task.recover_page('other')
                    relay.reconnect_active.assert_not_called()
                    self.assertIsNone(task.recover_page())
                    engine.replacement.assert_called_once_with('tab')
                    self.assertEqual(task.phase, 'unconfirmed')
                state = 'verified'
                reply = task.perform('act', intent=intent)
                self.assertEqual((reply['route'], reply['status'], reply['submits']), ('reconcile', 'verified', 0))
                self.assertEqual(task.phase, 'active')
                self.assertEqual(engine.upstream.call_count + sent.call_count, 1)
                if cli:
                    fresh.upstream.assert_not_called()

    def test_cli_effect_requires_account_and_object_for_its_receipt_without_a_package(self):
        engine = Mock(target='tab')
        state = 'account_mismatch'

        def inspect(spec):
            if spec['mode'] == 'page':
                return dict(status='page', page=self.page)
            self.assertEqual((spec.get('account'), spec.get('object')), ('acct', 'file'))
            return dict(status=state)

        engine.ui.side_effect = inspect
        router = Router(Identity(self.home, 'chat', 'move', 'local', 'Default'), engine)
        intent = Intent(self.origin, 'send_file', 'Attach', 'Attached', effect='transfer',
                        account='acct', object='file', event='original', cli={'helper':'upload'})
        self.assertEqual(router.run(intent)['status'], 'account_mismatch')
        engine.upstream.assert_not_called()
        state = 'ready'
        engine.upstream.return_value = dict(status='dispatched')
        self.assertEqual(router.run(intent)['status'], 'held')
        check = engine.upstream.call_args.kwargs['preflight']
        self.assertEqual((check['account'], check['object']), ('acct', 'file'))
        state = 'verified'
        self.assertEqual(router.reconcile(intent, lambda: True), 'verified')
        engine.upstream.assert_called_once()

    def test_cli_rejection_before_start_allows_correction_not_a_second_transfer(self):
        engine = Mock(target='tab')
        engine.ui.side_effect = lambda spec: (dict(status='page', page=self.page)
                                             if spec['mode'] == 'page' else dict(status='ready'))
        router = Router(Identity(self.home, 'chat', 'move', 'local', 'Default'), engine)
        intent = Intent(self.origin, 'send_file', 'Attach', 'Attached', effect='transfer',
                        account='acct', object='file', event='original', cli={'helper':'upload'})
        for error, output in [('helper_unavailable', ''), ('helper_arguments_mismatch', 'upload(path)')]:
            engine.upstream.return_value = dict(status=error, output=output)
            reply = router.run(intent)
            self.assertEqual((reply['status'], reply['output']), (error, output))
            self.assertIsNone(router.outstanding)
        corrected = Intent(**dict(vars(intent), cli={'helper':'upload', 'args':['report.txt']}))
        engine.upstream.return_value = dict(status='dispatched')
        self.assertEqual(router.run(corrected)['status'], 'held')
        self.assertTrue(router.can_reconcile(corrected))
        other = Router(router.identity, engine)
        self.assertEqual(other.run(corrected)['status'], 'held')
        self.assertEqual(engine.upstream.call_count, 3)

    def test_lost_cli_transfer_receipt_reconciles_without_dispatching_again(self):
        from original_engine.harness import EngineError
        engine = Mock(target='tab')
        state = 'ready'
        engine.ui.side_effect = lambda spec: (dict(status='page', page=self.page)
                                             if spec['mode'] == 'page' else dict(status=state))
        engine.upstream.side_effect = TimeoutError
        router = Router(Identity(self.home, 'chat', 'move', 'local', 'Default'), engine)
        intent = Intent(self.origin, 'send_file', 'Attach', 'Attached', effect='transfer',
                        account='acct', object='file', event='original', cli={'helper':'upload'})
        with self.assertRaisesRegex(EngineError, 'outcome_unknown'):
            router.run(intent)
        self.assertTrue(router.can_reconcile(intent))
        self.assertEqual(router.reconcile(intent, lambda:True), 'held')
        state = 'verified'
        self.assertEqual(router.reconcile(intent, lambda:True), 'verified')
        self.assertFalse(router.can_reconcile(intent))
        state = 'ready'
        self.assertEqual(router.run(intent)['status'], 'verified')
        engine.upstream.assert_called_once()

    def test_age_and_uncertain_match_do_not_disable_control(self):
        self.catalog.clock = lambda: 1
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '1', 0)
        self.catalog.clock = lambda: 99999999
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'revisit', 'local', 'Default'), engine)
        engine.ui.side_effect = [dict(status='page', page=self.page), dict(status='ambiguous_control')]
        self.assertEqual(router.run(self.intent)['status'], 'ambiguous_control')
        self.assertEqual(self.catalog.lookup(self.origin, self.variant)['state'], 'active')

    def test_repair_keeps_proven_locator_and_ready_recipe_across_revisits(self):
        moved = 'main:nth-of-type(1)>button:nth-of-type(4)'
        names = ['report', 'expand']
        variants = [self.variant, scope(self.page, 'expand', 'button', 'Show details', '')]
        for doc in ('first', 'second'):
            for name, variant in zip(names, variants):
                self.catalog.record(self.origin, variant, name, self.locator, doc, 0)
            self.catalog.sequence(self.origin, doc, names, variants=variants)
        prior = self.catalog.lookup(self.origin, self.variant)
        recipe, = self.catalog.recipes(self.origin)
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'move', 'local', 'Default'), engine)
        engine.ui.side_effect = [
            dict(status='page', page=self.page), dict(status='stale'),
            dict(status='matched', locator=moved), dict(status='dispatched'), dict(status='verified'),
        ]
        self.assertEqual(router.run(self.intent), dict(route='dom_repair', status='verified', learning='candidate'))
        self.assertEqual([c.args[0]['mode'] for c in engine.ui.call_args_list],
                         ['page', 'act', 'resolve', 'act', 'proof'])
        catalog = Catalog(self.home)
        self.assertEqual(catalog.list(self.origin)[0]['state'], 'active')
        self.assertIn(recipe, catalog.recipes(self.origin))
        self.assertEqual(catalog.lookup(self.origin, self.variant)['locator'], moved)
        self.assertEqual(catalog.record(self.origin, self.variant, 'report', moved, '1', 0), 'candidate')
        self.assertEqual(catalog.record(self.origin, self.variant, 'report', moved, '2', 0), 'active')
        self.assertEqual(catalog.record(self.origin, self.variant, 'report', self.locator, '3', 0), 'active')
        self.assertEqual(catalog.lookup(self.origin, self.variant)['id'], prior['id'])
        self.assertEqual([c['state'] for c in catalog.list(self.origin)], ['active'] * 3)
        for status in ('stale', 'quarantined'):
            self.assertFalse(catalog.mark(self.origin, prior['id'], status, generation=0))
        self.assertEqual(catalog.lookup(self.origin, self.variant)['state'], 'active')

    def test_existing_catalog_without_choice_retains_active_version_and_ignores_import(self):
        with self.catalog.db() as db:
            db.execute('DROP TABLE control_choice')
            db.execute("INSERT INTO controls VALUES (NULL,?,?,?,?, 'active', NULL, 2, 7, 'local')",
                       (self.origin, self.variant, 'report', self.locator))
        catalog = Catalog(self.home)
        before = catalog.lookup(self.origin, self.variant)
        self.assertEqual((before['state'], before['successes'], before['last_seen']), ('active', 2, 7))
        catalog.suggest(self.origin, [dict(variant=self.variant, action='report', locator='button:nth-of-type(2)')])
        self.assertEqual(catalog.lookup(self.origin, self.variant), before)
        self.assertEqual(catalog.record(self.origin, self.variant, 'report', self.locator, '3', 0), 'active')
        self.assertEqual([c['state'] for c in catalog.list(self.origin)], ['active', 'inactive'])

    def test_disable_after_move_does_not_select_an_older_copy_or_revive_a_recipe(self):
        moved = 'button:nth-of-type(4)'
        for doc in ('first', 'second'):
            self.catalog.record(self.origin, self.variant, 'report', self.locator, doc, 0)
            self.catalog.sequence(self.origin, doc, ['report', 'report'], variants=[self.variant] * 2)
        old = self.catalog.lookup(self.origin, self.variant)
        self.catalog.record(self.origin, self.variant, 'report', moved, 'third', 0)
        current = self.catalog.lookup(self.origin, self.variant)
        self.catalog.mark(self.origin, current['id'], 'disabled')
        self.assertTrue(self.catalog.blocked(self.origin, self.variant))
        self.assertIsNone(self.catalog.lookup(self.origin, self.variant))
        self.assertFalse(self.catalog.recipes(self.origin))
        for generation in (0, 1):
            self.assertIsNone(self.catalog.record(self.origin, self.variant, 'report', moved, '4', generation))
        self.assertEqual([c['state'] for c in self.catalog.list(self.origin)], ['active', 'disabled'])
        self.catalog.restore(self.origin, old['id'])
        self.assertEqual(self.catalog.lookup(self.origin, self.variant)['id'], old['id'])
        code, = self.catalog.recipes(self.origin)
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'recipe', 'local', 'Default'), engine)
        engine.ui.side_effect = [
            dict(status='page', page=self.page), dict(status='stale'), dict(status='matched', locator=moved),
        ]
        recipe = Intent(self.origin, 'summary', 'Summary', 'Done', recipe=code, steps=[vars(self.intent)] * 2)
        self.assertEqual(router.run(recipe), dict(status='inactive', route='dom_repair', completed=0))
        self.assertEqual([c.args[0]['mode'] for c in engine.ui.call_args_list], ['page', 'act', 'resolve'])
        self.assertIsNone(self.catalog.record(self.origin, self.variant, 'report', moved, '5', 2))
        self.assertEqual(len(self.catalog.list(self.origin)), 2)
        self.catalog.configure(self.origin, 'forget')
        self.assertFalse(self.catalog.blocked(self.origin, self.variant))
        self.assertEqual(self.catalog.policy(self.origin), (1, 3))
        self.assertIsNone(self.catalog.record(self.origin, self.variant, 'report', moved, '6', 3))
        self.catalog.configure(self.origin, 'resume')
        self.assertEqual(self.catalog.record(self.origin, self.variant, 'report', moved, '6', 4), 'candidate')

    def test_missing_form_after_navigation_distinguishes_a_click_from_no_dispatch(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'reader', 'local', 'Default'), engine)
        request = Intent(self.origin, 'choose', 'Choose another', 'Sign in', role='link', area='Welcome')
        initial = dict(status='page', page=self.page)
        missing = dict(status='missing_area')
        engine.ui.side_effect = [initial, missing]
        self.assertEqual(router.run(request), dict(route='dom', status='missing_area'))
        engine.ui.side_effect = [initial, dict(status='ready'), dict(status='matched', locator=self.locator),
                                 dict(status='dispatched'), missing]
        self.assertEqual(router.run(request), dict(route='dom', status='missing_area', dispatched=True))
        self.assertEqual(sum(c.args[0]['mode'] == 'act' for c in engine.ui.call_args_list), 1)
        self.assertEqual(self.catalog.list(self.origin), [])

    def test_external_link_uses_navigation_admission_before_one_press(self):
        request = Intent(self.origin, 'reports', 'Reports', 'Latest report', role='link')
        href = self.other + '/public-report'
        for refusal in ('host_url_refused', None):
            with self.subTest(refusal=refusal):
                admit = Mock(return_value=refusal)
                task = Task(Identity(self.home, 'chat', 'reader', 'local', 'Default'),
                            sys.executable, Mock(), admit_navigation=admit)
                task.engine.target = 'tab'
                task.engine.ui = Mock(side_effect=[
                    dict(status='page', page=self.page), dict(status='ready'),
                    dict(status='matched', locator='a:nth-of-type(1)'),
                    dict(status='link_destination', href=href),
                    dict(status='dispatched'), dict(status='verified', landing=href),
                ])
                result = task.router.run(request)
                admit.assert_called_once_with(dict(action='open', url=href))
                self.assertEqual(result['status'], refusal or 'verified')
                calls = [c.args[0] for c in task.engine.ui.call_args_list]
                self.assertEqual([s['mode'] for s in calls if s.get('destination') == href],
                                 [] if refusal else ['act', 'proof'])
                self.assertNotIn(href, str(result))
        self.assertNotIn(href.encode(), self.catalog.path.read_bytes())

    def test_external_link_does_not_repeat_a_click_after_redirect(self):
        task = Task(Identity(self.home, 'chat', 'reader', 'local', 'Default'),
                    sys.executable, Mock(), admit_navigation=lambda _: None)
        task.engine.target = 'tab'
        task.engine.ui = Mock(side_effect=[
            dict(status='page', page=self.page), dict(status='ready'),
            dict(status='matched', locator='a:nth-of-type(1)'),
            dict(status='link_destination', href=self.other + '/report'),
            dict(status='dispatched'), dict(status='origin_changed', origin='https://final.example'),
        ])
        result = task.router.run(Intent(self.origin, 'reports', 'Reports', 'Latest report', role='link'))
        self.assertEqual(result, dict(route='dom', status='origin_changed', dispatched=True,
                                      origin='https://final.example'))
        self.assertIsNone(task.router.last_landing)
        self.assertEqual(self.catalog.list(self.origin), [])

    def test_link_receipt_is_task_local_and_does_not_enter_catalog_or_next_action(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'reader', 'local', 'Default'), engine)
        address = self.origin + '/public-report'
        engine.ui.side_effect = [
            dict(status='page', page=self.page), dict(status='ready'),
            dict(status='matched', locator=self.locator), dict(status='dispatched'),
            dict(status='verified', landing=address), dict(status='page', page=self.page),
            dict(status='page', page=self.page),
        ]
        result = router.run(Intent(self.origin, 'reports', 'Reports', 'Latest report', role='link'))
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(router.last_landing, (address, 'Latest report', ''))
        self.assertNotIn(address, str(result))
        self.assertNotIn(address.encode(), self.catalog.path.read_bytes())
        engine.read_page.return_value = dict(status='verified')
        router.run(Intent(self.origin, 'read_page', 'Read', 'ready', effect='read'))
        self.assertIsNone(router.last_landing)

    def test_parameterized_recipe_uses_current_proofs_without_caching_parameters(self):
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'run', 'local', 'Default'), engine)
        next_step = Intent(self.origin, 'expand', 'Show details', 'Current public marker')
        names = ['report', 'expand']
        variants = [self.variant, scope(self.page, 'expand', 'button', 'Show details', '')]
        for doc in ('first', 'second'):
            for name, variant in zip(names, variants):
                self.catalog.record(self.origin, variant, name, self.locator, doc, 0)
            self.catalog.sequence(self.origin, doc, names, variants=variants)
        code, = self.catalog.recipes(self.origin)
        intent = Intent(self.origin, 'summary', 'Show summary', 'Done', recipe=code,
                        steps=[vars(self.intent), vars(next_step)])
        engine.ui.side_effect = lambda spec: (dict(status='page', page=self.page) if spec['mode'] == 'page'
                                               else dict(status='verified'))
        self.assertEqual(router.run(intent), dict(status='verified', completed=2, route='recipe'))
        # Site recipes can be called with just the site, ID and fresh steps.
        compact = dict(origin=self.origin, recipe=code, steps=[
            dict(action=s.action, origin=s.origin, label=s.label, expect=s.expect)
            for s in (self.intent, next_step)
        ])
        self.assertEqual(router.run(Intent.parse(compact)), dict(status='verified', completed=2, route='recipe'))
        engine.ui.reset_mock()
        wrong = [compact['steps'][0], dict(compact['steps'][1], origin=self.other)]
        self.assertEqual(router.run(Intent.parse(dict(compact, steps=wrong)))['status'], 'recipe_mismatch')
        engine.ui.assert_not_called()
        self.assertNotIn(b'Current public marker', self.catalog.path.read_bytes())
        self.page['language'] = 'en'
        self.assertEqual(router.run(intent)['status'], 'recipe_mismatch')
        self.catalog.mark(self.origin, self.catalog.lookup(self.origin, variants[0])['id'], 'disabled')
        self.assertFalse(self.catalog.recipes(self.origin))

    def test_requested_steps_select_only_a_unique_ready_recipe(self):
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'choose', 'local', 'Default'), engine)
        engine.ui.side_effect = lambda spec: (dict(status='page', page=self.page)
                                              if spec['mode'] == 'page' else dict(status='verified'))
        request = Intent.parse(dict(origin=self.origin, steps=[vars(self.intent)] * 2))
        self.assertEqual(router.run(request)['status'], 'no_recipe')
        for i, variant in enumerate([self.variant, scope(self.page, 'report', 'button', 'Other', '')]):
            for doc in ('a', 'b'):
                self.catalog.record(self.origin, variant, 'report', self.locator, doc, 0)
                self.catalog.sequence(self.origin, doc, ['report'] * 2, variants=[variant] * 2)
            engine.ui.reset_mock()
            if i == 0:
                self.assertEqual(router.run(request), dict(status='verified', completed=2, route='recipe'))
            else:
                self.assertEqual(router.run(request)['status'], 'conflict')
                engine.ui.assert_not_called()

    def test_installed_step_keeps_parameters_and_honors_revocation_without_a_second_setup(self):
        from original_engine import job_worker, jobs

        self.install(controls={})
        source = self.home / 'src'
        (source / 'manifest.json').write_text(json.dumps(dict(self.package, controls={}, version='2')))
        (source / 'automation.py').write_text(
            "def report(context, inputs):\n"
            "    assert context.active() and inputs['period'] == 'week'\n"
            "    return {'status': 'verified', 'count': 2, 'text': 'not public'}\n"
        )
        with self.view.activate():
            install_site(lambda _: True, source)
        engine = Mock(target='tab')
        engine.ui.return_value = {'status': 'page', 'page': self.page}
        router = Router(Identity(self.home, 'chat', 'step', 'local', 'Default'), engine)
        args = dict(origin=self.origin, package='app', action='report', effect='read', expect='verified',
                    parameters={'period': 'week'})
        helpers = {'js': Mock(return_value=[self.origin, '/report', '1']), 'cdp': Mock()}
        with patch.object(jobs, '_worker', side_effect=lambda engine, data: job_worker.run(data, helpers)) as run:
            result = router.run(Intent.parse(args))
            self.assertEqual((result['status'], result['route'], result['version']), ('verified', 'automation', '2'))
            self.assertEqual(result['count'], 2)
            self.assertNotIn('not public', str(result))
            self.assertEqual(router.run(Intent.parse(dict(args, package='other')))['status'], 'inactive')
            jobs.review(self.home, self.origin, '/report', 'app', 'report', 'revoke')
            self.assertEqual(router.run(Intent.parse(args))['status'], 'inactive')
            run.assert_called_once()

    def test_scheduled_and_interactive_reviews_do_not_replace_one_another(self):
        from original_engine import jobs
        self.install()
        args = (self.home, self.origin, '/report', 'app', 'report')
        lookup = (self.view, self.origin, '/report', 'app', '1', 'report')
        jobs.review(*args, 'read')
        before = jobs.reviewed(*lookup)
        jobs.review(*args, 'scheduled', fields=['topic'])
        self.assertEqual(jobs.reviewed(*lookup), before)
        jobs.review(*args, 'draft')
        self.assertEqual(jobs.reviewed(*lookup, scheduled=True)['fields'], ['topic'])
        self.assertEqual(jobs.reviewed(*lookup)['effect'], 'draft')
        jobs.review(*args, 'revoke')
        self.assertIsNone(jobs.reviewed(*lookup))
        self.assertIsNone(jobs.reviewed(*lookup, scheduled=True))

    def test_package_parameters_reach_worker_without_replacing_cdp_or_account(self):
        from original_engine import jobs
        self.install(controls={})
        jobs.review(self.home, self.origin, '/report', 'app', 'report', 'draft')
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), Mock())
        package, = self.view.packages(self.origin, self.page['path'])
        intent = Intent(self.origin, 'report', 'Report', 'Draft ready', effect='draft',
                        account='team', object='file', event='edit', parameters={'files':['a','b']})
        workflow = jobs.workflow(router, self.page, package, intent)
        with patch.object(jobs, '_worker', return_value={'status':'completed'}) as worker:
            self.assertEqual(workflow(None, None, intent, lambda: True), 'dispatched')
            self.assertEqual(worker.call_args.args[1]['inputs'], dict(files=['a','b'], account='team', target='file'))
        with self.assertRaises(RuntimeError):
            Intent.parse(dict(vars(intent), parameters={'account':'other'}))

    def test_workflow_preference_and_conflict(self):
        self.install()
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)

        def ui(spec):
            if spec['mode'] == 'page':
                return dict(status='page', page=self.page)
            if spec['mode'] == 'proof':
                return dict(status='verified' if clicked else 'ready')
            if spec['mode'] == 'resolve':
                return dict(status='matched', locator=self.locator)
            clicked.append('control')
            return dict(status='dispatched')

        engine.ui.side_effect = ui
        clicked = []

        def workflow(identity, source, intent, valid):
            self.assertTrue(valid())
            self.assertTrue(source)
            clicked.append('workflow')
            return 'dispatched'

        router.automations[('app', '1', 'report', 'submit')] = workflow
        self.assertEqual(router.run(self.intent)['route'], 'control')
        self.assertEqual(clicked, ['control'])
        clicked.clear()
        router.automations[('app', '1', 'report', 'navigate')] = workflow
        self.assertEqual(router.run(self.intent)['route'], 'automation')
        self.assertEqual(clicked, ['workflow'])
        self.assertEqual(router.run(self.intent, active=lambda: False)['status'], 'inactive')
        self.assertFalse(self.marker.exists())

    def test_profile_evidence_requires_a_complete_read_or_draft_request(self):
        base = {**vars(self.intent), 'name': 'Studio', 'account': '/account', 'profile_target': 'profile'}
        self.assertEqual(Intent.parse({**base, 'effect': 'read', 'expect': 'ready'}).profile_target, 'profile')
        for missing in ('profile_target', 'account', 'name'):
            with self.assertRaisesRegex(RuntimeError, 'invalid_intent'):
                Intent.parse({**base, 'effect': 'read', 'expect': 'ready', missing: ''})
        self.assertEqual(Intent.parse({**base, 'effect':'draft', 'event':'one', 'object':'row'}).name, 'Studio')
        for effect_scope in ('navigate', 'submit'):
            with self.assertRaisesRegex(RuntimeError, 'invalid_intent'):
                Intent.parse({**base, 'effect': effect_scope, 'event': 'one', 'object': 'row'})

    def test_draft_and_attachment_receipts_stay_scoped_and_are_never_replayed(self):
        from original_engine import jobs, job_worker

        self.install(controls={})
        engine = Mock(target='editor')
        engine.ui.side_effect = lambda s: (dict(status='page', page=self.page)
                                           if s['mode']=='page' else dict(status='ready'))
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)

        def js(expression, target_id=None):
            if target_id:
                return True if expression == 'check' else ['profile-doc', True]
            return [self.origin, '/report', self.page['document']]

        def invoke(source, package, version, job, context, inputs):
            if effect_kind == 'draft':
                self.assertTrue(context.js('check', target_id=inputs['profile_target']))
            return dict(status=receipt, count=1, text='private draft')

        for effect_kind, receipt in (('draft', 'prepared'), ('transfer', 'attached')):
            jobs.review(self.home, self.origin, '/report', 'app', 'report', effect_kind)
            args = dict(vars(self.intent), account='/account', object='post', event='one',
                        expect=receipt, effect=effect_kind)
            if effect_kind == 'draft':
                args.update(name='Studio', profile_target='profile')
            request = Intent.parse(args)
            with patch.object(jobs, '_worker', side_effect=lambda engine, data: job_worker.run(
                    data, {'js': js, 'cdp': Mock()})), patch.object(job_worker.jobs, '_invoke', side_effect=invoke) as step:
                result = router.run(request)
                self.assertEqual((result['status'], result['evidence'], result['count']), ('verified', receipt, 1))
                self.assertNotIn('private draft', str(result))
                self.assertEqual(router.run(request)['status'], 'verified')
                step.assert_called_once()

    def test_secondary_tab_proof_cannot_follow_a_replacement_or_be_skipped(self):
        from original_engine import job_worker, jobs

        self.install(controls={})
        jobs.review(self.home, self.origin, '/report', 'app', 'report', 'read')
        engine = Mock(target='editor')
        engine.ui.return_value = {'status': 'page', 'page': self.page}
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        intent = Intent.parse({
            **vars(self.intent), 'effect': 'read', 'expect': 'ready', 'name': 'Team',
            'profile_target': 'profile', 'account': '/account',
        })
        state = ['doc', True]
        touched = []

        def js(expression, target_id=None):
            nonlocal saw_profile
            if target_id is None:
                if saw_profile and mode == 'covered':
                    return None
                if saw_profile and mode == 'revoke':
                    jobs.review(self.home, self.origin, '/report', 'app', 'report', 'revoke')
                return [self.origin, '/report', self.page['document']]
            self.assertEqual(target_id, 'profile')
            saw_profile = True
            if expression == 'check':
                touched.append(target_id)
                return True
            return list(state)

        def invoke(source, package, version, job, context, inputs):
            self.assertEqual(inputs['name'], 'Team')
            if mode == 'unread':
                return {'status': 'ready'}
            if mode == 'malformed':
                return None
            target = 'peer' if mode == 'other' else inputs['profile_target']
            self.assertTrue(context.js('check', target_id=target))
            if mode == 'account':
                state[1] = False
            if mode == 'document':
                state[0] = 'replaced'
            return {'status': 'ready'}

        helpers = {'js': js, 'cdp': Mock()}
        with (
            patch.object(jobs, '_worker', side_effect=lambda engine, data: job_worker.run(data, helpers)),
            patch.object(job_worker.jobs, '_invoke', side_effect=invoke),
        ):
            for mode in ('unread', 'other', 'document', 'account', 'valid', 'malformed', 'covered', 'revoke'):
                saw_profile = False
                state[:] = ['doc', True]
                expected = {'valid': 'verified', 'malformed': 'unconfirmed'}.get(mode, 'inactive')
                self.assertEqual(router.run(intent)['status'], expected)
        self.assertEqual(touched, ['profile'] * 3)
        helpers['cdp'].assert_not_called()

    def test_inspection_without_review_never_presses_a_namesake_button(self):
        from original_engine.jobs import review

        self.install()
        engine = Mock(target='tab')
        engine.ui.return_value = {'status': 'page', 'page': self.page}
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        intent = Intent.parse({**vars(self.intent), 'effect': 'read', 'expect': 'ready'})
        with patch('original_engine.jobs._worker') as worker:
            for effect_scope in ('draft', 'navigate', 'submit', 'scheduled', 'revoke'):
                review(self.home, self.origin, '/report', 'app', 'report', effect_scope)
                self.assertEqual(router.run(intent)['status'], 'read_contract_required')
            worker.assert_not_called()
        self.assertTrue(all(call.args[0]['mode'] == 'page' for call in engine.ui.call_args_list))
        self.assertFalse(self.marker.exists())

    def test_editor_read_preserves_known_outcomes_without_details_or_write_authority(self):
        from original_engine import job_worker

        request = {'workspace': self.home, 'binding_home': self.home, 'mode': 'step', 'effect': 'read'}
        with patch.object(job_worker, '_execute') as run:
            for code in ('channel_mismatch', 'no_dialog', 'upload_limit', 'upload_error'):
                with self.subTest(code=code):
                    run.return_value = {'status': code, 'message': 'test-site-message'}
                    self.assertEqual(job_worker.run(request, {}), {'status': code})
                    for change in ({'effect': 'draft'}, {'effect': 'submit'}, {'mode': 'automation'}):
                        self.assertEqual(job_worker.run({**request, **change}, {}), {'status': 'unconfirmed'})
            run.return_value = {'status': 'upload_error: test-site-message'}
            self.assertEqual(job_worker.run(request, {}), {'status': 'unconfirmed'})
            run.side_effect = RuntimeError('test-site-message')
            self.assertEqual(job_worker.run(request, {}), {'status': 'unconfirmed'})

    def test_reviewed_read_can_inspect_the_active_dialog_but_not_the_page_behind_it(self):
        from original_engine.jobs import review

        self.install(controls={'picker': {'selectors': ['#choose']}})
        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        read = Intent(self.origin, 'report', 'Report', 'ready', effect='read', account='team')
        engine.ui.side_effect = lambda spec: (
            dict(status='page', page=dict(self.page, front=True)) if spec.get('front')
            else dict(status='dialog_pending'))
        with patch('original_engine.jobs._worker', return_value={'status': 'ready'}) as worker:
            self.assertEqual(router.run(read)['status'], 'dialog_pending')
            worker.assert_not_called()
            review(self.home, self.origin, '/report', 'app', 'report', 'read')
            self.assertEqual(router.run(read)['status'], 'verified')
            worker.assert_called_once()
            self.assertTrue(worker.call_args.args[1]['front'])
            engine.ui.side_effect = [dict(status='page', page=dict(self.page, front=True)),
                                     dict(status='page', page=self.page)]
            self.assertEqual(router.run(read)['status'], 'inactive')
            worker.assert_called_once()
        engine.upstream.assert_not_called()
        engine.read_page.assert_not_called()

    def test_inspection_requires_the_reviewed_receipt_not_an_ack_or_title(self):
        from original_engine.jobs import review

        self.install(controls={})
        engine = Mock(target='tab')
        engine.ui.return_value = {'status': 'page', 'page': self.page}
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        intent = Intent.parse({**vars(self.intent), 'effect': 'read', 'expect': 'ready', 'account': 'team'})
        review(self.home, self.origin, '/report', 'app', 'report', 'read')
        with patch('original_engine.jobs._worker') as worker:
            for reply in ('dispatched', 'completed', 'verified'):
                worker.return_value = {'status': reply}
                self.assertEqual(router.run(intent)['status'], 'evidence_mismatch')
            worker.return_value = {'status': 'ready', 'body': 'not-public'}
            result = router.run(intent)
            self.assertEqual(
                (result['route'], result['status'], result['evidence']), ('automation', 'verified', 'ready')
            )
            self.assertNotIn('not-public', str(result))
            self.assertEqual(worker.call_count, 4)
            self.assertEqual(worker.call_args.args[1]['inputs'], {'account': 'team', 'target': ''})
        self.assertFalse(self.catalog.list(self.origin))
        self.assertIsNone(router.outstanding)

    def test_late_read_cannot_outlive_document_target_or_review(self):
        from original_engine.jobs import review

        self.install(controls={})
        intent = Intent.parse({**vars(self.intent), 'effect': 'read', 'expect': 'ready'})
        scope_args = (self.home, self.origin, '/report', 'app', 'report')

        def verify(change):
            review(*scope_args, 'read')
            engine = Mock(target='tab')
            engine.ui.return_value = {'status': 'page', 'page': self.page}
            router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
            active = True

            def delayed(*args):
                nonlocal active
                if change == 'document':
                    engine.ui.return_value = {'status': 'page', 'page': {**self.page, 'document': 'next'}}
                elif change == 'target':
                    engine.target = 'other'
                elif change == 'revoke':
                    review(*scope_args, 'revoke')
                else:
                    active = False
                return {'status': 'ready'}

            with patch('original_engine.jobs._worker', side_effect=delayed) as worker:
                self.assertEqual(router.run(intent, active=lambda: active)['status'], 'inactive', change)
                worker.assert_called_once()

        for change in ('document', 'target', 'revoke', 'pause'):
            with self.subTest(change=change):
                verify(change)

    def test_direct_worker_requires_a_clear_unchanged_document_before_import(self):
        from original_engine import job_worker, jobs

        self.install(controls={})
        args = (self.home, self.origin, '/report', 'app', 'report')
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), Mock())
        (package,) = self.view.packages(self.origin, '/report')
        step = self.view.step(self.origin, '/report', 'app', 'report')
        helpers = {'js': Mock(), 'cdp': Mock()}
        with patch.object(jobs, '_worker', side_effect=lambda engine, data: job_worker.run(data, helpers)):
            for effect_scope in ('read', 'draft', 'submit', 'navigate'):
                jobs.review(*args, effect_scope)
                intent = Intent(self.origin, 'report', 'Report', 'ready', effect=effect_scope)
                run = jobs.workflow(router, self.page, package, intent)
                for blocked in (None, [self.origin, '/report', 'other-document']):
                    helpers['js'].return_value = blocked
                    self.assertEqual(run(*step, intent, lambda: True), 'inactive')
                    self.assertFalse(self.marker.exists())
        helpers['cdp'].assert_not_called()

    def test_direct_worker_keeps_existing_reviews_but_not_revoked_authority(self):
        from original_engine import job_worker, jobs

        self.install(controls={})
        args = (self.home, self.origin, '/report', 'app', 'report')
        jobs.review(*args, 'navigate')
        policy = jobs._contract(self.view, *args[1:])
        old = json.loads(policy.read_text())
        old.pop('grant', None)
        policy.write_text(json.dumps(old))
        engine = Mock(target='tab')
        engine.ui.return_value = {'status': 'page', 'page': self.page}
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        (package,) = self.view.packages(self.origin, '/report')
        step = self.view.step(self.origin, '/report', 'app', 'report')
        helpers = {'js': Mock(return_value=[self.origin, '/report', self.page['document']]), 'cdp': Mock()}
        checks = []

        def interrupt(source, name, version, job, context, inputs):
            checks.append(context.active())
            jobs.review(*args, 'revoke')
            checks.append(context.active())
            jobs.review(*args, 'navigate')
            checks.append(context.active())
            return {'status': 'completed'}

        def call():
            operation = jobs.workflow(router, self.page, package, self.intent)
            return operation(*step, self.intent, lambda: True)

        with (
            patch.object(jobs, '_worker', side_effect=lambda engine, data: job_worker.run(data, helpers)),
            patch.object(job_worker.jobs, '_invoke', return_value={'status': 'completed'}) as invoke,
        ):
            self.assertEqual(call(), 'dispatched')
            self.assertEqual(json.loads(policy.read_text()), old)
            invoke.side_effect = interrupt
            self.assertEqual(call(), 'inactive')
            self.assertEqual(checks, [True, False, False])
            invoke.side_effect = None
            self.assertEqual(call(), 'dispatched')
            self.assertEqual(invoke.call_count, 3)
        helpers['cdp'].assert_not_called()

    def test_invalid_intent_is_never_a_freeform_script(self):
        for invalid in (
            None,
            {},
            dict(vars(self.intent), code='print(1)'),
            dict(vars(self.intent), cli='print(1)'),
            dict(vars(self.intent), cli={'helper': '__import__'}),
            dict(vars(self.intent), effect='submit'),
        ):
            with self.assertRaises(RuntimeError):
                Intent.parse(invalid)

    def test_reconciliation_never_creates_intent_or_changes_another_event(self):
        from original_engine.effects import confirm_existing

        args = (self.home, self.origin, 'team', 'submit', 'item', 'event')
        self.assertFalse(confirm_existing(*args))
        self.assertFalse((self.home / 'automations.sqlite3').exists())
        act = Mock()

        def attempt():
            return effect(*args, active=lambda: True, inspect=lambda: 'ready', act=act)['status']

        self.assertEqual(attempt(), 'held')
        for index in (1, 2, 3, 4, 5):
            changed = list(args)
            changed[index] = 'other'
            self.assertFalse(confirm_existing(*changed))
        self.assertEqual(attempt(), 'held')
        self.assertTrue(confirm_existing(*args))
        self.assertEqual(attempt(), 'verified')
        act.assert_called_once()

    def test_reconciliation_checks_current_document_and_package_without_acting(self):
        from original_engine.effects import key

        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        intent = Intent(
            self.origin,
            'report',
            'Report',
            'Saved',
            effect='submit',
            account='team',
            object='item',
            event='one',
        )
        args = (self.home, self.origin, 'team', 'submit', 'item', 'one')
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=Mock())['status'], 'held'
        )
        router.outstanding = (key(engine.target, vars(intent)), self.page, [], {'mode': 'proof'})
        changed = False

        def inspect(spec):
            nonlocal changed
            if spec['mode'] == 'page':
                return dict(status='page', page=dict(self.page, document='other') if changed else self.page)
            self.assertEqual(spec['mode'], 'proof')
            changed = True
            return dict(status='verified')

        engine.ui.side_effect = inspect
        self.assertEqual(router.reconcile(intent, lambda: True), 'held')
        self.install()
        router._packages = Mock(return_value=[self.package])
        self.assertEqual(router.reconcile(intent, lambda: True), 'held')
        self.assertFalse(router.can_reconcile(Intent(self.origin, 'report', 'Report', 'Other')))
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=Mock())['status'], 'held'
        )
