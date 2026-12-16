import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import site_packages as sites
from package_lifecycle import STATE_DIRECTORY
from site_packages import disable_site, install_site, restore_site
from site_reader import read_site


class SitePackagesTests(unittest.TestCase):
    origin = 'https://app.example'
    other = 'http://other.example:8100'

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home), BU_NAME='',
                                     BH_AGENT_WORKSPACE=str(self.home)))
        self.sites = self.home / 'plugin-data' / STATE_DIRECTORY / 'sites'
        self.package = {
            'format': 1, 'id': 'mail', 'version': '1', 'origins': [self.origin],
            'catalog': {'account': {'selector': 'header', 'attribute': 'data-account'},
                        'item': {'selector': 'article', 'attribute': 'data-id'}, 'control': 'button'},
        }
        self.js = Mock(return_value=True)

    def install(self, **changes):
        source = self.home / 'source.json'
        source.write_text(json.dumps(dict(self.package, **changes)))
        return install_site(self.js, source)

    def read(self, origin=None, path='/'):
        def js(expr):
            return {'location.origin': origin or self.origin, 'location.pathname': path}.get(expr, 'matched')
        return read_site(js, 'shop', 'new')

    def task(self, number, alias=1):
        os.environ['BU_NAME'] = f'hc-{number:020x}-{alias:020x}'

    def extension(self, name='riset', version='1', **changes):
        source = self.home / name / version
        source.mkdir(parents=True, exist_ok=True)
        package = dict(format=2, id=name, version=version, origins=[self.other],
                       controls={'cari': {'selectors': ['input[type=search]']}})
        if name == 'riset':
            package['controls']['terbaru'] = {'selectors': ['[data-view=latest]', 'a.latest']}
            package['automations'] = ['hitung_baru', 'ringkas_baru']
            (source / 'automation.py').write_text(
                "raise RuntimeError('Module imported')\n"
                "def hitung_baru(): return 1\ndef ringkas_baru(): return 2\n")
        package.update(changes)
        (source / 'manifest.json').write_text(json.dumps(package))
        return source

    def test_two_extensions_and_legacy_catalog_survive_independent_changes(self):
        self.install()
        research = self.extension()
        install_site(self.js, research)
        self.assertIn('a.latest', self.js.call_args.args[0])
        forms = self.extension('formulir', origins=[self.origin], paths=['/form'])
        install_site(self.js, forms)
        self.assertEqual(self.read()['package'], 'mail')
        self.assertEqual(self.read(self.other), {'status': 'no_package'})
        self.assertFalse((self.sites / 'formulir/1/automation.py').exists())
        self.assertEqual((self.sites / 'riset/1/automation.py').read_bytes(),
                         (research / 'automation.py').read_bytes())
        self.task(1)
        self.assertEqual(next(sites.site_manifests(self.other))['version'], '1')
        install_site(self.js, self.extension(version='2'))
        self.task(1, alias=2)
        self.assertEqual(next(sites.site_manifests(self.other))['version'], '1')
        self.task(2)
        self.assertEqual(next(sites.site_manifests(self.other))['version'], '2')
        disable_site('riset')
        self.assertFalse(list(sites.site_manifests(self.other)))
        self.assertFalse(any(p['enabled'] for p in sites.list_sites() if p['package'] == 'riset'))
        restore_site(self.js, 'riset', '1')
        self.task(3)
        self.assertEqual(next(sites.site_manifests(self.other))['version'], '1')
        with tempfile.TemporaryDirectory() as other_home, patch.dict(os.environ, HERMES_HOME=other_home):
            self.assertEqual(sites.list_sites(), [])
            with self.assertRaises(ValueError):
                sites.remove_site('riset')
        sites.remove_site('riset')
        self.assertFalse((self.sites / 'riset').exists())
        self.assertEqual({p['package'] for p in sites.list_sites()}, {'formulir', 'mail'})
        self.assertEqual(self.read()['package'], 'mail')
        self.assertTrue((research / 'automation.py').exists())
        with self.assertRaises(ValueError):
            restore_site(self.js, 'riset', '2')

    def test_failed_update_keeps_old_package_and_never_runs_module(self):
        install_site(self.js, self.extension())
        for change in ({'controls': {'x': {'selectors': []}}}, {'automations': ['unknown']},
                       {'automations': ['hitung_baru', 'hitung_baru']}, {'paths': ['bad']},
                       {'format': 2.0}, {'catalog': self.package['catalog']}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                install_site(self.js, self.extension(version='2', **change))
        src = self.extension(version='2')
        module = src / 'automation.py'
        for code in ('def unfinished(', None):
            if code:
                module.write_text(code)
            else:
                module.unlink()
            with self.assertRaises(ValueError):
                install_site(self.js, src)
        module.symlink_to(self.sites / 'riset/1/automation.py')
        with self.assertRaises(ValueError):
            install_site(self.js, src)
        self.assertFalse((self.sites / 'riset/2').exists())
        self.assertEqual(next(sites.site_manifests(self.other))['version'], '1')

    def test_module_is_immutable_and_rechecked_even_after_restart(self):
        source = self.extension()
        install_site(self.js, source)
        module = source / 'automation.py'
        module.write_bytes(module.read_bytes() + b'# changed\n')
        with self.assertRaises(ValueError):
            install_site(self.js, source)
        saved = self.sites / 'riset/1/automation.py'
        saved.write_bytes(module.read_bytes())
        self.assertFalse(list(sites.site_manifests(self.other)))
        with self.assertRaises(ValueError):
            restore_site(self.js, 'riset', '1')
        saved.unlink()
        self.assertFalse(list(sites.site_manifests(self.other)))

    def test_interrupted_module_publication_can_retry(self):
        install_site(self.js, self.extension())
        update = self.extension(version='2')
        replace = os.replace

        def interrupt(source, destination):
            if Path(destination).name == 'index.json':
                raise OSError('interrupted')
            replace(source, destination)

        with patch('site_packages.os.replace', side_effect=interrupt), self.assertRaises(OSError):
            install_site(self.js, update)
        self.assertEqual(next(sites.site_manifests(self.other))['version'], '1')
        install_site(self.js, update)
        self.assertEqual(next(sites.site_manifests(self.other))['version'], '2')

    def test_removed_and_reinstalled_id_cannot_revive_old_task(self):
        self.install()
        self.task(1)
        self.assertEqual(self.read()['status'], 'matched')
        disable_site('mail')
        sites.remove_site('mail')
        self.install()
        self.task(1, alias=2)
        self.assertEqual(self.read(), {'status': 'no_package'})
        self.task(2)
        self.assertEqual(self.read()['status'], 'matched')

    def test_loose_directory_does_not_register_format_two(self):
        source = self.extension('formulir')
        self.sites.mkdir(parents=True)
        source.parent.rename(self.sites / 'formulir')
        self.assertEqual(sites.list_sites(), [])

    def test_case_alias_cannot_share_another_packages_directory(self):
        self.install()
        if (self.sites / 'MAIL').exists():
            with self.assertRaises(ValueError):
                self.install(id='MAIL', version='2', origins=[self.other])
            self.assertEqual(self.read()['status'], 'matched')
        else:
            self.install(id='MAIL', version='2', origins=[self.other])
            sites.remove_site('mail')
            self.assertEqual(self.read(self.other)['status'], 'matched')

    def test_legacy_snapshot_survives_upgrade_but_not_reinstallation(self):
        self.install()
        index_file = self.sites / 'index.json'
        index = json.loads(index_file.read_text())
        index.pop('installations', None)
        index_file.write_text(json.dumps(index))
        self.task(1)
        path = self.home / f'.site-packages-hc-{1:020x}.json'
        path.write_text(json.dumps(index['origins']))
        self.install(version='2')
        self.assertEqual(self.read()['version'], '1')
        sites.remove_site('mail')
        self.install()
        self.assertEqual(self.read(), {'status': 'no_package'})

    def test_one_install_path_for_two_sites_and_rollback(self):
        for name, origin in [('mail', self.origin), ('feed', self.other)]:
            for version in ('1', '2'):
                self.install(id=name, version=version, origins=[origin])
                self.assertEqual(self.read(origin)['version'], version)
            disable_site(name)
            self.assertEqual(self.read(origin), {'status': 'no_package'})
            restore_site(self.js, name, '1')
            self.assertEqual(self.read(origin)['version'], '1')
        self.assertEqual(self.read()['package'], 'mail')
        self.assertEqual(self.read(self.other)['package'], 'feed')
        with tempfile.TemporaryDirectory() as other_home, patch.dict(os.environ, HERMES_HOME=other_home):
            self.assertEqual(self.read(), {'status': 'no_package'})
            with self.assertRaises(ValueError):
                restore_site(self.js, 'mail', '1')

    def test_current_task_keeps_version_and_scope_until_disabled(self):
        self.install(paths=['/inbox'])
        self.task(1)
        self.assertEqual(self.read(path='/inbox')['version'], '1')
        self.install(version='2', origins=[self.other])
        self.task(1, alias=2)
        self.assertEqual(self.read(path='/inbox')['version'], '1')
        self.assertEqual(self.read(self.other), {'status': 'no_package'})
        self.task(2)
        self.assertEqual(self.read(self.other)['version'], '2')
        self.assertEqual(self.read(path='/inbox'), {'status': 'no_package'})
        disable_site('mail')
        for number in (1, 2):
            self.task(number)
            self.assertEqual(self.read(path='/inbox'), {'status': 'no_package'})
            self.assertEqual(self.read(self.other), {'status': 'no_package'})

    def test_default_ports_aliases_exact_paths_and_conflict(self):
        self.install(origins=['HTTPS://APP.EXAMPLE:443', self.other, 'http://alias.example:80'],
                     paths=['/inbox', '/new'])
        for origin in (self.origin, self.other, 'http://alias.example'):
            self.assertEqual(self.read(origin, '/new')['package'], 'mail')
        for origin in ('http://app.example', self.origin + ':8100', 'https://sub.app.example'):
            self.assertEqual(self.read(origin, '/inbox'), {'status': 'no_package'})
        self.install(id='feed', paths=['/inbox', '/other'])
        self.assertEqual(self.read(path='/other')['package'], 'feed')
        self.assertEqual(self.read(path='/inbox'), {'status': 'conflict'})
        self.assertEqual(self.read(path='/inbox/'), {'status': 'no_package'})
        self.assertEqual(self.read(path='/new')['package'], 'mail')

    def test_reject_broken_or_unsupported_updates_without_losing_active_version(self):
        self.install()
        self.install()
        catalog = self.package['catalog']
        for change in ({'id': '../escape'}, {'version': '..'}, {'version': 3}, {'format': True},
                       {'origins': []}, {'origins': ['https://*.example']},
                       {'origins': [self.origin + '/foo']}, {'origins': ['https://a@localhost']},
                       {'origins': ['http://x.example:66000']}, {'origins': ['file:///tmp/a']},
                       {'paths': ['inbox']}, {'paths': ['/inbox?secret']}, {'paths': []},
                       {'actions': {'run': 'code'}}, {'catalog': dict(catalog, control='')},
                       {'catalog': dict(catalog, account={'selector': 'header'})},
                       {'catalog': dict(catalog, script='code')}, {'origins': [self.other]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.install(**change)
        self.js.return_value = False
        with self.assertRaises(ValueError):
            self.install(version='2', catalog=dict(catalog, control='['))
        self.assertEqual(self.read()['version'], '1')
        self.assertFalse((self.sites / 'mail' / '2').exists())

    def test_bad_file_or_index_never_reactivates_another_version(self):
        self.install()
        self.install(version='2')
        version = self.sites / 'mail' / '2' / 'manifest.json'
        version.write_text(json.dumps(dict(self.package, version='2', origins=[self.other])))
        self.assertEqual(self.read(), {'status': 'no_package'})
        self.assertEqual(self.read(self.other), {'status': 'no_package'})
        with self.assertRaises(ValueError):
            restore_site(self.js, 'mail', '2')
        restore_site(self.js, 'mail', '1')
        self.assertEqual(self.read()['version'], '1')
        (self.sites / 'index.json').write_text('{')
        self.assertEqual(self.read(), {'status': 'no_package'})
        with self.assertRaises(ValueError):
            self.install(version='3')

    def test_preserve_stage_one_packages_and_resolve_version_conflict(self):
        for version in ('1', '2'):
            path = self.sites / 'mail' / version / 'manifest.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(self.package, version=version)))
        self.install(id='feed', origins=[self.other])
        self.assertEqual(self.read(), {'status': 'conflict'})
        restore_site(self.js, 'mail', '2')
        self.assertEqual(self.read()['version'], '2')

    def test_concurrent_additions_survive(self):
        def add(number):
            origin = f'https://app{number}.example'
            file = self.home / f'{number}.json'
            file.write_text(json.dumps(dict(self.package, id=f'app{number}', origins=[origin])))
            install_site(self.js, file)
            return origin

        with ThreadPoolExecutor(max_workers=4) as pool:
            origins = list(pool.map(add, range(8)))
        for number, origin in enumerate(origins):
            self.assertEqual(self.read(origin)['package'], f'app{number}')

    def test_interrupted_publication_keeps_previous_version_and_can_retry(self):
        self.install()
        replace = os.replace

        def interrupt(source, destination):
            if Path(destination).name == 'index.json':
                raise OSError('interrupted')
            replace(source, destination)

        with patch('site_packages.os.replace', side_effect=interrupt), self.assertRaises(OSError):
            self.install(version='2')
        self.assertEqual(self.read()['version'], '1')
        self.install(version='2')
        self.assertEqual(self.read()['version'], '2')

    def test_invalid_index_binding_falls_back_to_native_browsing(self):
        self.install()
        file = self.sites / 'index.json'
        index = json.loads(file.read_text())
        index['origins'][self.origin] = [['mail']]
        file.write_text(json.dumps(index))
        self.assertEqual(self.read(), {'status': 'no_package'})

    def test_recheck_route_when_a_more_specific_catalog_was_excluded(self):
        self.install()
        self.install(id='detail', paths=['/detail'])
        js = Mock(side_effect=[self.origin, '/other', 'route_changed'])
        self.assertEqual(read_site(js, 'shop', 'new'), {'status': 'route_changed'})
        self.assertIn('"/other"', js.call_args.args[0])

    def test_no_alias_from_invalid_authority(self):
        with self.assertRaises(ValueError):
            self.install(origins=['https://[::1]other.example'])

    def test_symlink_cannot_replace_an_installed_version(self):
        self.install()
        manifest = self.sites / 'mail' / '1' / 'manifest.json'
        manifest.unlink()
        manifest.symlink_to(self.home / 'source.json')
        self.assertEqual(self.read(), {'status': 'no_package'})
        with self.assertRaises(ValueError):
            restore_site(self.js, 'mail', '1')

    def test_lost_index_must_not_reenable_disabled_package(self):
        self.install()
        disable_site('mail')
        (self.sites / 'index.json').unlink()
        self.assertEqual(self.read(), {'status': 'no_package'})
        with self.assertRaises(ValueError):
            self.install(id='other')

    def test_parallel_first_lookup_does_not_overwrite_an_existing_task_choice(self):
        self.install()
        self.task(1)
        self.assertEqual(self.read()['version'], '1')
        self.install(version='2')
        exists = Path.exists

        def concurrent_creation(path):
            # The other alias published its snapshot just after the existence check.
            if path.name.startswith('.site-packages-'):
                return False
            return exists(path)

        with patch.object(Path, 'exists', concurrent_creation):
            self.assertEqual(self.read()['version'], '1')
