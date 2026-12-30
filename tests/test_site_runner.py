"""No-agent monitoring has a persistent cursor but no host cron or action authority."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import site_packages
from site_packages import _sites, disable_site, install_site, restore_site
from site_runner import _monitor_window, bind_monitor, scan_monitor


class MonitorTests(unittest.TestCase):
    origin = 'http://127.0.0.1:8123'
    account = 'private-shop'
    old = ['t', 'old', 'peer']
    new = ['t', 'new', 'peer']

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home)))
        self.package = dict(format=1, id='sample', version='1', origins=[self.origin], paths=['/list'],
                            catalog={'account': {'selector': 'header', 'attribute': 'data-id'},
                                     'item': {'selector': 'article', 'attribute': 'data-id'}, 'control': 'button'},
                            observation=dict(kind='dm', parent='data-parent', author='data-author',
                                             next='a.next', end='footer'))
        self.install()
        self.monitor_id = self.bind('count')
        self.db = _sites().parent / 'monitors.sqlite3'

    def install(self):
        path = self.home / 'source.json'
        path.write_text(json.dumps(self.package))
        install_site(lambda expr: True, path)

    def bind(self, name):
        script = bind_monitor('sample', name, url=self.origin + '/list', account=self.account,
                              device='local', profile='Default')
        launcher = self.home / 'scripts' / script
        self.assertNotIn(self.account, launcher.read_text())
        return launcher.stem.split('-')[-1]

    def scan(self, rows, monitor_id=None, origin=None, visit=None):
        def js(expr):
            if expr == 'location.origin':
                return origin or self.origin
            if expr == 'location.pathname':
                return '/list'
            return rows if isinstance(rows, dict) else {'rows': rows, 'next': None}
        return scan_monitor(js, visit or (lambda url: None), 'sample', monitor_id or self.monitor_id, os.urandom(16).hex())

    def test_independent_monitor_uses_current_device_and_profile(self):
        from original_engine.router import Router
        from original_engine.task import Identity
        page = dict(origin=self.origin, path='/list', frame='main')
        engine = SimpleNamespace(ui=lambda _: dict(status='page', page=page))
        owner = Identity(_sites().parent, 'chat', 'monitor', 'local', 'Profile 2')
        result = Router(owner, engine).manage('bind_monitor', self.origin, package='sample',
                                             job='count', account=self.account)
        launcher = self.home / 'scripts' / result['script']
        self.assertTrue(launcher.is_file())
        key = launcher.stem.split('-')[-1]
        saved = json.loads((_sites() / 'sample' / 'monitors' / (key + '.json')).read_text())
        self.assertEqual((saved['device'], saved['profile'], saved['url']),
                         ('local', 'Profile 2', self.origin + '/list'))

    def test_scope_and_no_action_authority(self):
        peer = self.bind('another')
        for monitor_id in (self.monitor_id, peer):
            self.assertEqual(self.scan([self.old], monitor_id)['status'], 'baseline')
        for monitor_id in (self.monitor_id, peer):
            self.assertEqual(self.scan([self.new, self.old], monitor_id)['new'], 1)
            self.assertEqual(self.scan([self.new, self.old], monitor_id)['new'], 0)
        self.assertFalse((_sites().parent / 'observations.sqlite3').exists())
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT count(DISTINCT attempt) FROM scans').fetchone()[0], 6)
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertFalse(tables & {'runs', 'effects', 'bindings'})
        self.assertNotIn(self.account.encode(), self.db.read_bytes())

    def test_loss_of_context_cannot_move_cursor(self):
        self.scan([self.old])
        self.assertEqual(self.scan([self.new], origin='http://127.0.0.1:8124')['status'], 'binding_changed')
        self.assertEqual(self.scan({'reason': 'account_mismatch'})['status'], 'partial')
        def interrupt(url):
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.scan([self.new], visit=interrupt)
        self.assertEqual(self.scan([self.new, self.old])['new'], 1)

    def test_profile_copy_and_disabling_during_navigation(self):
        copy = self.home / 'other'
        shutil.copytree(self.home / 'plugin-data', copy / 'plugin-data')
        with patch.dict(os.environ, HERMES_HOME=str(copy)):
            self.assertEqual(self.scan([], visit=lambda url: self.fail('opened'))['status'], 'inactive')
        self.scan([self.old])
        self.scan([self.new, self.old], visit=lambda url: disable_site('sample'))
        restore_site(lambda expr: True, 'sample', '1')
        self.assertEqual(self.scan([self.new, self.old])['new'], 1)

    def test_other_monitor_and_manual_tab_are_never_reclaimed(self):
        pages = [dict(targetId=key, browserContextId='context', type='page')
                 for key in ('monitor1', 'monitor2', 'manual')]

        def call(method, *args):
            self.assertEqual(method, 'Target.getTargets')
            return {'targetInfos': pages}

        def session(page):
            return SimpleNamespace(profile='Default', context='context', ready=True, identity={'pid': 1},
                                   _inventory=lambda: [page], owned={page['targetId']},
                                   wire=SimpleNamespace(call=call), cleanup_complete=True)

        with _monitor_window(session(pages[0])), _monitor_window(session(pages[1])):
            self.assertEqual(len(list(self.home.glob('plugin-data/*/monitor-windows/*/*'))), 2)
        self.assertFalse(list(self.home.glob('plugin-data/*/monitor-windows/*/*')))

    def test_disabled_restored_and_replaced_catalog(self):
        self.scan([self.old])
        disable_site('sample')
        self.assertEqual(self.scan([], visit=lambda url: self.fail('opened'))['status'], 'inactive')
        restore_site(lambda expr: True, 'sample', '1')
        self.assertEqual(self.scan([self.new, self.old])['new'], 1)
        self.package.update(version='2', origins=['http://127.0.0.1:8124'])
        self.install()
        self.assertEqual(self.scan([], visit=lambda url: self.fail('opened'))['status'], 'inactive')

    def test_cannot_bind_another_origin(self):
        with self.assertRaises(ValueError):
            bind_monitor('sample', 'count', url='http://127.0.0.1:8124/list', account=self.account,
                         device='local', profile='Default')

    def test_interrupted_removal_revokes_monitor_before_deleting_files(self):
        self.scan([self.old])
        history = self.db.read_bytes()
        with patch('shutil.rmtree', side_effect=OSError('interrupted')), self.assertRaises(OSError):
            site_packages.remove_site('sample')
        self.assertEqual(self.scan([], visit=lambda _: self.fail('opened'))['status'], 'inactive')
        self.install()
        self.assertEqual(self.scan([], visit=lambda _: self.fail('reopened'))['status'], 'inactive')
        self.assertEqual(self.db.read_bytes(), history)
        self.assertEqual(self.scan([self.old], self.bind('fresh'))['status'], 'baseline')
