import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.release_inventory import inventory, STATE_DIRECTORY


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.state = self.home / 'plugin-data' / STATE_DIRECTORY

    def test_missing_install_creates_nothing(self):
        self.assertEqual(inventory(self.home)['effects']['status'], 'absent')
        self.assertEqual(list(self.home.iterdir()), [])
        with self.assertRaises(FileNotFoundError):
            inventory(self.home / 'not-found')

    def test_links_refused(self):
        (self.home / 'cron').symlink_to(self.home)
        with self.assertRaises(ValueError):
            inventory(self.home)

    def test_counts_only_no_writes(self):
        marker = 'private-marker'
        sites = self.state / 'sites'
        sites.mkdir(parents=True)
        (sites / 'index.json').write_text(json.dumps({
            'versions': {marker: {'1': marker}}, 'origins': {marker: [[marker, '1']]},
            'jobs': {marker: {marker: {'paused': True}}}}))
        (self.home / 'cron').mkdir()
        (self.home / 'cron/jobs.json').write_text(json.dumps({
            'jobs': [{'script': 'site-automation-' + 'a'*32 + '.py'}, {'script': marker}]}))
        path = self.state / 'automations.sqlite3'
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE effects(verified INTEGER)')
            db.executemany('INSERT INTO effects VALUES (?)', [(0,), (1,)])
        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.home.rglob('*') if p.is_file()}
        before = snapshot()
        report = inventory(self.home)
        self.assertEqual(before, snapshot())
        self.assertNotIn(marker, json.dumps(report))
        self.assertEqual(report['active_versions'], 1)
        self.assertEqual(report['paused_bindings'], 1)
        self.assertEqual(report['missing_launchers'], 1)
        self.assertEqual(report['effects'], dict(total=2, held=1, status='observed'))
        Path(str(path) + '-wal').touch()
        self.assertEqual(inventory(self.home)['effects'], {'status': 'busy'})
