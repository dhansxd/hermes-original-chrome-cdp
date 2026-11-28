"""An internal package operation must reuse verified controls without a second click."""

import tempfile
import unittest
from pathlib import Path

import site_learning as learning


class PackageCatalogTests(unittest.TestCase):
    def test_internal_alias_requires_click_proof_and_stays_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = learning.ClickCatalog(Path(tmp) / 'catalog.sqlite3')
            url = ['https://example.org', '/edit']
            origin, page = learning.page_key(url)
            key = learning.package_key('fixture', ['menu', 'settings'])
            catalog.bind_package_target(origin, page, key, 'Settings')
            self.assertEqual(catalog.list(origin, page, key), [])
            self.assertEqual(catalog.labels(origin), [])
            catalog.record([(origin, page, ('Settings', 'menu', 'aria-expanded', 'true'))])
            self.assertEqual(catalog.list(origin, page, key)[0]['label'], 'Settings')
            self.assertEqual(catalog.labels(origin), ['Settings'])
            self.assertEqual(catalog.list(origin, 'other-page', key), [])
            self.assertNotEqual(key, learning.package_key('other', ['menu', 'settings']))
            catalog.set_site_state(origin, 'remove')
            self.assertEqual(catalog.list(origin, page, key), [])
