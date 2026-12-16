import json
import os
import sqlite3
import sys
import tempfile
import subprocess
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package_lifecycle import STATE_DIRECTORY
from site_packages import disable_site, install_site
from site_observer import _key, observe_site, record_run


class ObservationTests(unittest.TestCase):
    origin = 'https://inbox.example'
    account = 'private-shop-id'
    old = ['private-thread', 'private-old', 'other']
    new = ['private-thread', 'private-new', 'other']

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'plugin-data' / STATE_DIRECTORY
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home), BU_NAME='session'))
        self.source = self.home / 'package.json'
        self.package = {
            'format': 1, 'id': 'example', 'version': '1', 'origins': [self.origin], 'paths': ['/list'],
            'catalog': {'account': {'selector': 'header', 'attribute': 'data-id'},
                        'item': {'selector': 'article', 'attribute': 'data-id'}, 'control': 'button'},
            'observation': {'kind': 'dm', 'parent': 'data-thread', 'author': 'data-author',
                            'next': 'a.next', 'end': 'footer'},
        }
        self.install()
        self.bind()

    def install(self):
        self.source.write_text(json.dumps(self.package))
        install_site(lambda expression: True, self.source)

    def bind(self, job='one', profile='default', session='session'):
        execution = SimpleNamespace(job_id=job, execution_id=session, profile='test',
                                    scheduled_instant='2026-12-16T00:00:00Z')
        record_run(self.data, execution, session, 'local', profile)

    def scan(self, *pages, start=False, account=None, visit=None):
        position = 0

        def js(expr):
            if expr == 'location.origin':
                return self.origin
            if expr == 'location.pathname':
                return '/list'
            page = pages[position]
            if isinstance(page, dict):
                return page
            more = position + 1 < len(pages)
            return {'rows': page, 'next': self.origin + '/list?p=' + str(position + 2) if more else None}

        def advance(url):
            nonlocal position
            if visit:
                visit(url)
            position += 1

        return observe_site(js, advance, 'example', account or self.account, start=start)

    def test_baseline_deduplicates_across_pages_and_ignores_own_messages(self):
        self.assertEqual(self.scan([self.old], start=True)['status'], 'baseline')
        own = ['thread', 'own', self.account]
        result = self.scan([own, self.new], [self.new, self.old])
        self.assertEqual((result['new'], result['own'], result['duplicates'], result['pages']), (1, 1, 1, 2))
        self.assertEqual(self.scan([own, self.new, self.old])['new'], 0)
        self.assertEqual(self.scan([['other-thread', 'private-new', 'other'], own, self.new, self.old])['new'], 1)
        for private in ('private-shop-id', 'private-new', 'private-thread'):
            self.assertNotIn(private, json.dumps(result))
            self.assertNotIn(private.encode(), (self.data / 'observations.sqlite3').read_bytes())

    def test_concurrent_jobs_count_the_same_item_once(self):
        self.scan([self.old], start=True)
        self.bind('two', 'other-profile', 'peer')
        with patch.dict(os.environ, BU_NAME='peer'):
            self.scan([self.old], start=True)
        # Independent browser interpreters share only the profile and the SQLite ledger.
        script = """
import os, time, json
from contextlib import closing
from pathlib import Path
from site_observer import observe_site
home = Path(os.environ['HERMES_HOME'])
def js(expr):
    if expr == 'location.origin':
        return 'https://inbox.example'
    if expr == 'location.pathname':
        return '/list'
    (home / (os.environ['BU_NAME'] + '.ready')).touch()
    for _ in range(200):
        if len(list(home.glob('*.ready'))) == 2:
            break
        time.sleep(.02)
    else:
        raise AssertionError('Other observer did not start')
    return {'rows': [['private-thread', 'private-new', 'other'],
                     ['private-thread', 'private-old', 'other']], 'next': None}
print(json.dumps(observe_site(js, None, 'example', 'private-shop-id')))
"""
        processes = [self.enterContext(subprocess.Popen(
            [sys.executable, '-c', script], cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, BU_NAME=name), stdout=subprocess.PIPE, text=True))
            for name in ('session', 'peer')]
        results = [json.loads(process.communicate(timeout=10)[0]) for process in processes]
        self.assertEqual([r['status'] for r in results], ['ok', 'ok'])
        self.assertEqual(sorted(r['new'] for r in results), [0, 1])

    def test_interrupt_and_partial_pages_do_not_advance_history(self):
        self.scan([self.old], start=True)
        def stop(url):
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.scan([self.new], [self.old], visit=stop)
        for reason in ('account_mismatch', 'ambiguous_page', 'incomplete_page', 'route_changed'):
            result = self.scan([self.new], {'reason': reason})
            self.assertEqual((result['status'], result['new']), ('partial', 0))
            self.assertIn(reason, result['reasons'])
        self.assertEqual(self.scan([self.new], [self.old])['new'], 1)

    def test_ambiguous_identifiers_and_directions_are_reported(self):
        self.scan([self.old], start=True)
        for bad, reason in [
            ([['t', '', 'who']], 'missing_id'), ([['', 'id', 'who']], 'missing_id'),
            ([['t', 'id', '']], 'missing_author'),
            ([self.new, self.new[:2] + [self.account]], 'conflicting_author')]:
            result = self.scan(bad + [self.old])
            self.assertIn(reason, result['reasons'])
            self.assertEqual(result['new'], 0)
        self.assertEqual(self.scan([self.new, self.old])['new'], 1)

    def test_missing_boundary_reordered_history_and_account_change(self):
        self.scan([self.new, self.old], start=True)
        for rows, reason in [([self.old], 'missing_boundary'), ([self.old, self.new], 'reordered')]:
            result = self.scan(rows)
            self.assertIn(reason, result['reasons'])
            self.assertEqual(result['status'], 'partial')
        self.assertEqual(self.scan([self.new], account='peer')['status'], 'binding_changed')
        self.bind(profile='other-profile')
        self.assertEqual(self.scan([self.new])['status'], 'binding_changed')

    def test_restart_upgrade_missing_history_and_unbound_call(self):
        self.scan([self.old], start=True)
        self.package['version'] = '2'
        self.install()
        self.bind(session='next')
        with patch.dict(os.environ, BU_NAME='next'):
            self.assertEqual(self.scan([self.new, self.old])['new'], 1)
        with patch.dict(os.environ, BU_NAME='unbound'):
            self.assertEqual(self.scan([self.new])['status'], 'no_run')
        (self.data / 'observations.sqlite3').unlink()
        self.bind()
        self.assertEqual(self.scan([self.new, self.old])['status'], 'missing_state')
        self.assertEqual(self.scan([self.new, self.old], start=True)['new'], 0)

    def legacy_history(self):
        self.scan([self.old], start=True)
        db = self.enterContext(closing(sqlite3.connect(self.data / 'observations.sqlite3')))
        old = _key('example', self.account, 'dm')
        with db:
            for table in ('bindings', 'events', 'checkpoints'):
                db.execute(f'UPDATE {table} SET stream=?', (old,))
            db.execute("""CREATE TABLE effects (stream TEXT, destination TEXT, head TEXT,
                intent TEXT, proof TEXT, PRIMARY KEY(stream,destination,head))""")
            for name, proof in [('first', _key('reply')), ('second', None)]:
                head = _key(name, 'm')
                intent = dict(request=False, owner=_key(self.account), head=head, covered=[head])
                db.execute('INSERT INTO effects VALUES (?,?,?,?,?)',
                           (old, _key(name), head, json.dumps(intent), proof))
        return db, old

    def test_upgrade_keeps_boundary_and_both_kinds_of_evidence(self):
        db, old = self.legacy_history()
        self.package['version'] = '2'
        self.install()
        result = self.scan([self.new, self.old])
        self.assertEqual((result['status'], result['new']), ('ok', 1))
        scope, = db.execute('SELECT stream FROM bindings').fetchone()
        self.assertNotEqual(scope, old)
        self.assertEqual(db.execute('SELECT DISTINCT stream FROM checkpoints').fetchall(), [(scope,)])
        self.assertEqual(db.execute('SELECT DISTINCT stream FROM events').fetchall(), [(scope,)])
        effects = db.execute('SELECT stream, proof FROM effects ORDER BY proof').fetchall()
        self.assertEqual([row[1] for row in effects], [None, _key('reply')])
        self.assertEqual(effects[0][0], effects[1][0])
        self.assertNotIn(effects[0][0], (old, scope))
        self.assertEqual(self.scan([self.new, self.old])['new'], 0)

    def test_upgrade_cannot_guess_from_current_version(self):
        db, old = self.legacy_history()
        self.origin = 'https://another.example'
        self.package.update(version='2', origins=[self.origin])
        self.install()
        self.assertEqual(self.scan([self.new, self.old], start=True)['status'], 'binding_changed')
        self.bind(job='two')
        result = self.scan([self.new, self.old], start=True)
        self.assertEqual((result['status'], result['new']), ('baseline', 0))
        for table, count in [('bindings', 1), ('events', 1), ('checkpoints', 1), ('effects', 2)]:
            self.assertEqual(db.execute(f'SELECT count(*) FROM {table} WHERE stream=?', (old,)).fetchone()[0], count)

    def test_missing_legacy_report_does_not_authorize_migration(self):
        db, old = self.legacy_history()
        with db:
            db.execute('DELETE FROM reports')
        self.bind(job='two', session='other')
        with patch.dict(os.environ, BU_NAME='other'):
            self.assertEqual(self.scan([self.old], start=True, account='other')['status'], 'baseline')
        self.assertEqual(self.scan([self.old])['status'], 'binding_changed')
        self.assertEqual(db.execute('SELECT stream FROM bindings WHERE job=?', (_key('one'),)).fetchone(), (old,))

    def test_conflicting_proof_rolls_back_the_whole_upgrade(self):
        db, old = self.legacy_history()
        with db:
            db.execute("""CREATE TRIGGER collision BEFORE UPDATE ON effects
                BEGIN SELECT RAISE(ABORT, 'duplicate proof'); END""")
        self.assertEqual(self.scan([self.new, self.old])['status'], 'binding_changed')
        for table in ('bindings', 'checkpoints', 'events', 'effects'):
            self.assertEqual(db.execute(f'SELECT DISTINCT stream FROM {table}').fetchall(), [(old,)])

    def test_path_change_cannot_reuse_list_history(self):
        self.scan([self.old], start=True)
        self.package.update(version='2', paths=['/other'])
        self.install()
        def page(expr):
            return {'location.origin': self.origin, 'location.pathname': '/other'}.get(
                expr, {'rows': [self.new], 'next': None})
        self.assertEqual(observe_site(page, None, 'example', self.account)['status'], 'binding_changed')
        self.bind(job='two')
        result = observe_site(page, None, 'example', self.account, start=True)
        self.assertEqual((result['status'], result['new']), ('baseline', 0))

    def test_untrusted_pagination_and_mid_run_disable(self):
        self.scan([], start=True)
        for url in ['https://other.example/list', self.origin + '/unknown', 'javascript:void(0)']:
            result = self.scan({'rows': [self.new], 'next': url}, visit=lambda url: self.fail('navigated'))
            self.assertIn('invalid_next', result['reasons'])
        self.assertIn('page_loop', self.scan([self.new], {'rows': [], 'next': self.origin + '/list?p=2'})['reasons'])
        result = self.scan([self.new], [self.old], visit=lambda url: disable_site('example'))
        self.assertIn('no_package', result['reasons'])
        self.assertEqual(result['new'], 0)

    def test_unsupported_observation_data_is_not_executable(self):
        self.package['observation']['script'] = 'ignored'
        with self.assertRaises(ValueError):
            self.install()

    def test_late_history_behind_the_boundary_is_not_new(self):
        self.scan([self.old], start=True)
        late = ['private-thread', 'older-than-baseline', 'other']
        result = self.scan([self.old, late])
        self.assertEqual((result['status'], result['new']), ('partial', 0))
        self.assertIn('reordered', result['reasons'])
        self.assertEqual(self.scan([self.new, self.old])['new'], 1)

    def test_valid_events_beside_ambiguous_items_are_counted_once(self):
        self.scan([self.old], start=True)
        result = self.scan([self.new, ['private-thread', '', 'other'], self.old])
        self.assertEqual((result['status'], result['new']), ('partial', 1))
        self.assertIn('missing_id', result['reasons'])
        self.assertEqual(self.scan([self.new, self.old])['new'], 0)
        other = ['private-thread', 'next', 'other']
        self.assertEqual(self.scan([other, self.new, self.old])['new'], 1)

    def test_package_defines_its_own_kind_and_can_use_standalone_ids(self):
        self.package['version'] = '2'
        self.package['observation'].update(kind='research_result', standalone=True)
        self.install()
        self.scan([], start=True)
        result = self.scan([self.new, ['different-container', 'private-new', 'other']])
        self.assertEqual((result['new'], result['duplicates']), (1, 1))

    def test_request_uses_request_id_even_if_container_changes(self):
        self.package['version'] = '2'
        self.package['observation']['kind'] = 'request'
        self.install()
        from site_packages import packages
        self.assertEqual(next(packages(self.origin))[-1]['parent'], 'data-thread')
        self.scan([], start=True)
        result = self.scan([self.new, ['different-container', 'private-new', 'other']])
        self.assertEqual((result['new'], result['duplicates']), (1, 1))

    def test_incomplete_render_cannot_establish_baseline(self):
        result = self.scan({'reason': 'incomplete_page'}, start=True)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(self.scan([self.old])['status'], 'missing_state')
        self.assertEqual(self.scan([self.new, self.old], start=True)['new'], 0)

    def test_lost_event_records_do_not_reclassify_history(self):
        self.scan([self.old], start=True)
        with closing(sqlite3.connect(self.data / 'observations.sqlite3')) as db, db:
            db.execute('DELETE FROM events')
        result = self.scan([self.new, self.old])
        self.assertEqual((result['status'], result['new']), ('missing_state', 0))

    def test_stale_package_during_last_page_does_not_commit(self):
        self.scan([self.old], start=True)

        def js(expr):
            if expr == 'location.origin':
                return self.origin
            if expr == 'location.pathname':
                return '/list'
            disable_site('example')
            return {'rows': [self.new, self.old], 'next': None}

        result = observe_site(js, None, 'example', self.account)
        self.assertEqual((result['status'], result['new']), ('partial', 0))
        self.assertIn('no_package', result['reasons'])
