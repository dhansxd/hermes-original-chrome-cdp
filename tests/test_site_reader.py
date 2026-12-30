import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import site_reader
from package_lifecycle import STATE_DIRECTORY
from site_packages import disable_site, install_site, remove_site
from site_reader import read_site


class SiteReaderTests(unittest.TestCase):
    origin = 'https://app.alpha.example'

    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, HERMES_HOME=home))
        self.sites = Path(home) / 'plugin-data' / STATE_DIRECTORY / 'sites'
        self.manifest = {
            'format': 1, 'id': 'demo', 'version': '1', 'origins': [self.origin],
            'catalog': {'account': {'selector': 'header', 'attribute': 'data-account'},
                        'item': {'selector': 'article', 'attribute': 'data-id'},
                        'control': 'button.reply'},
        }

    def package(self, name='demo'):
        path = self.sites / name / '1' / 'manifest.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(self.manifest, id=name)))
        return path

    def test_uses_current_profile_and_exact_origin(self):
        self.package()
        for other in ('https://app.beta.example', self.origin + ':8080',
                      'http://app.alpha.example', self.origin + '.other.example'):
            js = Mock(return_value=other)
            self.assertEqual(read_site(js, 'shop', 'two'), {'status': 'no_package'})
            js.assert_called_once_with('location.origin')
        with tempfile.TemporaryDirectory() as peer, patch.dict(os.environ, HERMES_HOME=peer):
            self.assertEqual(read_site(Mock(return_value=self.origin), 'shop', 'two'),
                             {'status': 'no_package'})
            self.assertEqual(list(Path(peer).iterdir()), [])

    def test_conflict_never_picks_first(self):
        self.package()
        self.package('other')
        js = Mock(return_value=self.origin)
        self.assertEqual(read_site(js, 'shop', 'two'), {'status': 'conflict'})
        self.assertEqual(js.call_count, 1)

    def test_no_opaque_origin_or_blank_identity(self):
        self.package()
        js = Mock(return_value='null')
        for account, target in (('', 'two'), ('shop', None), ('shop', ' ')):
            with self.assertRaises(ValueError):
                read_site(js, account, target)
        js.assert_not_called()
        self.assertEqual(read_site(js, 'shop', 'two'), {'status': 'no_package'})
        js.assert_called_once_with('location.origin')

    def test_wrong_directory_identity_and_invalid_manifest_are_skipped(self):
        self.package('bad').write_text('[]')
        self.package('other').write_text(json.dumps(self.manifest))
        self.package()
        js = Mock(side_effect=[self.origin, 'matched'])
        self.assertEqual(read_site(js, 'shop', 'two')['package'], 'demo')

    def test_ignores_broken_files_and_unsupported_formats(self):
        self.package('broken').write_text('{')
        self.manifest['format'] = 2
        self.package('future')
        self.manifest['format'] = 1
        self.manifest['origins'] = self.origin
        self.package('string')
        self.manifest['origins'] = [self.origin]
        self.manifest['catalog']['control'] = ''
        self.package('empty')
        js = Mock(return_value=self.origin)
        self.assertEqual(read_site(js, 'shop', 'two'), {'status': 'no_package'})
        self.assertEqual(js.call_count, 1)

    def test_result_requires_positive_match(self):
        self.package()
        for reason in ('origin_changed', 'account_mismatch', 'ambiguous_target', 'no_control'):
            js = Mock(side_effect=[self.origin, reason])
            self.assertEqual(read_site(js, 'shop', 'two'), {'status': reason})
        js = Mock(side_effect=[self.origin, 'matched'])
        self.assertEqual(read_site(js, 'shop', 'two'),
                         {'status': 'matched', 'package': 'demo', 'version': '1',
                          'account': 'shop', 'target': 'two'})

    def test_arguments_are_data_and_unrelated_fields_are_not_forwarded(self):
        self.manifest['notes'] = 'unused-content'
        self.package()
        js = Mock(side_effect=[self.origin, 'missing_target'])
        target = 'a"b\\c\n\u2028'
        read_site(js, 'shop', target)
        expression = js.call_args.args[0]
        self.assertIn(json.dumps(target), expression)
        self.assertNotIn('unused-content', expression)
        self.assertNotIn(target, expression)


class NamedControlsTests(unittest.TestCase):
    origin = 'https://research.example'
    page = [origin, '/results', 1234]
    latest = {'selectors': ['a.latest', '[data-view="new"]']}
    detail = {'selectors': ['button.open'],
              'target': {'selector': 'article', 'attribute': 'data-id'},
              'account': {'selector': 'header', 'attribute': 'data-account'}}

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home), BU_NAME=''))

    def install(self, name='research', **fields):
        src = self.home / name
        src.mkdir(exist_ok=True)
        package = dict(format=2, id=name, version='1', origins=[self.origin], paths=['/results'],
                       controls={'latest': self.latest})
        (src / 'manifest.json').write_text(json.dumps(dict(package, **fields)))
        check = Mock(return_value=True)
        install_site(check, src)
        return check.call_args.args[0]

    def test_catalog_lists_names_and_requirements_only_for_current_origin_and_route(self):
        self.install(controls={'latest': self.latest, 'detail': self.detail})
        self.install('elsewhere', paths=['/other'])
        self.install('another', origins=[self.origin + ':1234'])
        js = Mock(return_value=self.page)
        self.assertEqual(site_reader.list_controls(js), [
            dict(package='research', name='detail', requires=['account', 'target']),
            dict(package='research', name='latest', requires=[])])
        self.assertEqual(js.call_count, 1)
        self.assertNotIn('querySelector', js.call_args.args[0])
        for origin in ('null', self.origin + ':8000'):
            self.assertEqual(site_reader.list_controls(Mock(return_value=[origin, '/results', 1234])), [])
        self.assertEqual(site_reader.list_controls(Mock(return_value=[self.origin, '/results/', 1234])), [])
        disable_site('research')
        self.assertEqual(site_reader.list_controls(js), [])

    def test_skill_discovers_automations_even_without_controls_and_never_runs_them(self):
        source = Path(__file__).resolve().parents[1] / 'skills/chrome-profiles/SKILL.md'
        lookup = source.read_text().split('```python\n', 1)[1].split('```', 1)[0]
        plugins = self.home / 'plugins'
        plugins.mkdir()
        (plugins / 'original-chrome-default').symlink_to(source.parents[2], target_is_directory=True)
        folder = self.home / 'jobs'
        folder.mkdir()
        (folder / 'automation.py').write_text(
            'raise AssertionError("discovery must not execute code")\n'
            'def open_report(context, inputs): pass\n')
        self.install('jobs', controls={}, automations=['open_report'])
        self.install('research')

        def discover(origin, path):
            def js(expression):
                return {'[location.origin, location.pathname]': [origin, path],
                        site_reader._PAGE: [origin, path, 1234]}[expression]

            output = []
            with patch.object(sys, 'path', sys.path.copy()):
                before = sys.path.copy()
                exec(lookup, {'js': js, 'print': lambda *values: output.extend(values)})
                self.assertEqual(sys.path, before)
            return str(output)

        current = discover(self.origin, '/results')
        self.assertIn('open_report', current)
        self.assertIn('latest', current)
        self.assertNotIn('open_report', discover(self.origin, '/results/'))
        self.assertNotIn('open_report', discover(self.origin + ':8080', '/results'))
        disable_site('jobs')
        self.assertNotIn('open_report', discover(self.origin, '/results'))
        before = sys.path.copy()
        with patch.object(site_reader.__spec__, 'origin', str(folder / 'other.py')):
            with self.assertRaisesRegex(ImportError, 'Unexpected site helper location'):
                discover(self.origin, '/results')
        self.assertEqual(sys.path, before)

    def test_no_implicit_choice_between_packages_and_no_use_after_removal(self):
        self.install()
        self.install('other')
        js = Mock(return_value=self.page)
        self.assertEqual(site_reader.resolve_control(js, None, 'latest'), {'status': 'conflict'})
        self.assertEqual(site_reader.resolve_control(js, 'research', 'absent'), {'status': 'no_control'})
        remove_site('research')
        self.assertEqual(site_reader.resolve_control(js, 'research', 'latest'), {'status': 'no_package'})
        js = Mock(side_effect=[self.page, {'status': 'matched', 'point': [25, 10]}])
        hit = site_reader.resolve_control(js, 'other', 'latest')
        self.assertEqual(hit, dict(status='matched', point=[25, 10], package='other', version='1', name='latest'))

    def test_context_must_be_supplied_exactly_when_declared(self):
        self.install(controls={'latest': self.latest, 'detail': self.detail})
        for name, kwargs, reason in [('detail', {}, 'account_required'),
                                     ('detail', dict(account='shop'), 'target_required'),
                                     ('detail', dict(account='shop', target='  '), 'target_required'),
                                     ('latest', dict(target='one'), 'unexpected_target'),
                                     ('latest', dict(account='shop'), 'unexpected_account')]:
            with self.subTest(name=name, reason=reason):
                js = Mock(return_value=self.page)
                self.assertEqual(site_reader.resolve_control(js, 'research', name, **kwargs), dict(status=reason))
                self.assertEqual(js.call_count, 1)

    def test_install_checks_scope_selectors_and_attribute_structure(self):
        css = self.install(controls={'detail': self.detail})
        for selector in ('header', 'article', 'button.open'):
            self.assertIn(json.dumps(selector), css)
        for value in (None, {}, {'selector': 'article', 'attribute': ''}, {'selector': 'article'},
                      {'selector': 'article', 'attribute': 'data-id', 'id': 'A17'}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.install(version='2', controls={'detail': dict(self.detail, target=value)})

    def test_only_selected_control_is_forwarded_and_mismatch_has_no_reference(self):
        self.install(controls={'latest': self.latest, 'detail': self.detail})
        target = 'a"b\\c\n\u2028'
        js = Mock(side_effect=[self.page, {'status': 'account_mismatch'}])
        result = site_reader.resolve_control(js, 'research', 'detail', account='shop', target=target)
        self.assertEqual(result, {'status': 'account_mismatch'})
        expression = js.call_args.args[0]
        self.assertIn(json.dumps(target), expression)
        self.assertNotIn(target, expression)
        self.assertNotIn('a.latest', expression)

    def test_job_rechecks_the_original_document_after_revealing_a_link_once(self):
        self.install()
        for status in ('document_changed', 'account_mismatch', 'obscured', 'matched'):
            js = Mock(side_effect=[self.page, {'status': 'revealed'}, {'status': status}])
            result = site_reader.resolve_control(js, 'research', 'latest', after_reveal=lambda: True)
            self.assertEqual(result['status'], status)
            first, second = (json.loads(c.args[0].rsplit(')(...', 1)[1][:-1]) for c in js.call_args_list[1:])
            self.assertEqual(first, [*second, True])
            self.assertEqual(len(second), 4)
        js = Mock(side_effect=[self.page, {'status': 'revealed'}])
        result = site_reader.resolve_control(js, 'research', 'latest', after_reveal=lambda: False)
        self.assertEqual(result, {'status': 'obscured'})

    def test_disabling_during_dom_inspection_revokes_the_match(self):
        self.install()

        def js(expression):
            if 'querySelector' not in expression:
                return self.page
            disable_site('research')
            return {'status': 'matched', 'point': [25, 10], 'selector': 'a.latest'}

        self.assertEqual(site_reader.resolve_control(js, 'research', 'latest'), {'status': 'no_package'})
