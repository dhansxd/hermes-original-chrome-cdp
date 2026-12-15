import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package_lifecycle import STATE_DIRECTORY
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
