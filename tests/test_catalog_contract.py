import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from browser_apps import AppHost, site_request
from site_learning import ClickCatalog


class CatalogContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.catalog = ClickCatalog(Path(temp.name) / 'buttons.sqlite3')
        self.origin = 'https://www.iana.org'
        self.catalog.record([(self.origin, 'page-a', ('Domains', 'old', 'aria-expanded', 'true'))])
        self.host = AppHost(Mock(learning_catalog=lambda: self.catalog, unloading=False),
                            lambda code: code, lambda: Path(temp.name))

    def test_entire_directory_is_origins_and_button_data(self):
        listing = json.loads(self.host.handle({'action': 'list'}))
        self.assertTrue(listing['success'], listing)
        for entry in listing['apps']:
            self.assertEqual(entry['id'], entry['origin'])
            self.assertNotIn('operations', entry)
        described = json.loads(self.host.handle({'action': 'describe', 'app': self.origin}))
        self.assertIn('Domains', described['app']['named_clicks'])
        self.assertNotIn('operations', described['app'])

    def test_tool_cannot_select_a_site_executable(self):
        with self.assertRaises(ValueError):
            site_request({'site_control': {'app': 'flow', 'operation': 'create_character'}})

    def test_upgrade_keeps_disabled_site_that_was_never_visited(self):
        origin = 'https://www.example.org'
        with self.catalog.open() as db:
            db.execute('INSERT INTO site_preferences VALUES (?, ?)', (origin, 'disabled'))
        self.assertEqual(self.catalog.sites().get(origin), 'disabled')

    def test_missing_distributed_file_allows_the_normal_dom_lookup(self):
        self.host.catalog_file = Path(self.catalog.path).with_name('missing.json')
        self.assertEqual(self.host.bundled_button_hints(self.origin, 'Domains'), [])

    def test_full_backup_includes_supplied_and_learned_sites_and_keeps_local_mapping(self):
        from catalog_transfer import export_catalog
        new_site = 'https://www.w3.org'
        supplied = {'version': 1, 'sites': {
            self.origin: [{'target': 'Domains', 'label': 'Earlier name'}],
            new_site: [{'target': 'Resources', 'label': 'Resources'}]}}
        sites = export_catalog(self.catalog, (), supplied)['sites']
        self.assertEqual(sites[self.origin], [{'target': 'Domains', 'label': 'Domains'}])
        self.assertEqual(sites[new_site], supplied['sites'][new_site])
        self.catalog.set_site_state(new_site, 'remove')
        self.assertNotIn(new_site, export_catalog(self.catalog, (), supplied)['sites'])
        self.assertEqual(list(export_catalog(self.catalog, (self.origin,), supplied)['sites']), [self.origin])
