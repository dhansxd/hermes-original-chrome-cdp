"""Stage 5 checks against the real package index, host binding and effect ledger."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package_lifecycle import STATE_DIRECTORY
from social_fixture import act_site, prepare_social
from site_model import complete_ticket
from site_observer import _key, observe_site, record_run
from site_packages import disable_site, install_site, restore_site


class PublishingTests(unittest.TestCase):
    origin = 'http://127.0.0.1:8181'
    instant = '2026-12-16T06:00:00+07:00'
    content = 'same local text'

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home), BU_NAME='session'))
        self.data = self.home / 'plugin-data' / STATE_DIRECTORY
        install_site(lambda expr: True, prepare_social(self.home, self.origin, 'http://127.0.0.1:8282'))
        self.run_info = SimpleNamespace(job_id='one', execution_id='run', profile='home',
                                        scheduled_instant=self.instant)
        self.ctx = SimpleNamespace(state=SimpleNamespace(data_dir=self.data),
                                   current_cron_execution=lambda: self.run_info, llm=Mock())
        self.ctx.llm.complete.return_value.text = json.dumps({'text': self.content})
        self.clock = self.enterContext(patch('time.time'))
        self.bind(self.instant)
        self.rows = []
        self.clicks = 0
        self.fault = None
        self.install('post')
        self.install('comment')

    def bind(self, when, offset=3):
        self.run_info.scheduled_instant = when
        record_run(self.data, self.run_info, 'session', 'local', 'profile')
        if when:
            self.clock.return_value = datetime.fromisoformat(when).timestamp() + offset

    def install(self, kind, version='1'):
        source = self.home / 'source.json'
        sim = {'body': 'span', 'editor': 'textarea'}
        if kind == 'post':
            sim.update(composer='form')
        else:
            sim.update(children='.child', reply_to='data-reply-to')
        source.write_text(json.dumps({
            'format': 1, 'id': kind, 'version': version, 'origins': [self.origin], 'paths': ['/' + kind],
            'catalog': {'account': {'selector': 'header', 'attribute': 'data-id'},
                        'item': {'selector': 'article', 'attribute': 'data-id'}, 'control': 'button'},
            'observation': {'kind': kind, 'parent': 'data-post', 'author': 'data-author',
                            'next': 'a.next', 'end': 'footer'}, 'simulation': sim}))
        install_site(lambda expr: True, source)
        self.route = kind
        if version == '1':
            self.assertEqual(observe_site(self.js, None, kind, 'shop', start=True)['status'], 'baseline')

    def js(self, expr):
        if expr == 'location.origin':
            return self.origin
        if expr == 'location.pathname':
            return '/' + self.route
        if 'SITE_EFFECT' not in expr:
            return {'rows': self.rows, 'next': None}
        if expr.endswith(',true)'):
            if self.fault == 'before':
                raise ConnectionError()
            if self.fault == 'deleted':
                return {'reason': 'missing_comment'}
            self.clicks += 1
            if self.fault != 'missing':
                self.rows.append(['out' + str(self.clicks), 'shop', self.content])
            if self.fault == 'after':
                raise ConnectionError()
            return {'clicked': True}
        return {'rows': list(self.rows)}

    def publish(self, plan='daily', text=content):
        self.route = 'post'
        return act_site(self.js, 'post', 'shop', plan, action='publish', text=text)['status']

    def parent(self):
        self.route = 'comment'
        self.rows = [['one', 'c', 'other'], ['two', 'c', 'other']]
        self.assertEqual(observe_site(self.js, None, 'comment', 'shop')['new'], 2)
        self.rows = [['c', 'other', 'synthetic comment']]

    def comment(self, post='one', **params):
        self.route = 'comment'
        return act_site(self.js, 'comment', 'shop', 'c', post_id=post, action='comment', **params)

    def test_post_and_comment_pair_is_the_identity(self):
        self.parent()
        self.assertEqual(self.comment('wrong', text=self.content)['status'], 'unobserved')
        self.assertEqual(self.comment(text=self.content)['status'], 'verified')
        self.rows.pop()
        self.assertEqual(self.comment(text=self.content)['status'], 'already_handled')
        self.assertEqual(self.comment('two', text=self.content)['status'], 'verified')
        self.assertEqual(self.clicks, 2)

    def test_comment_draft_cannot_move_to_the_same_id_on_another_post(self):
        self.parent()
        prepared = complete_ticket(self.ctx, self.comment()['ticket'])
        self.assertEqual(self.comment('two', draft=prepared['ticket'])['status'], 'stale_draft')
        self.assertEqual(self.clicks, 0)

    def test_deleted_parent_and_existing_reply(self):
        self.parent()
        self.fault = 'deleted'
        self.assertEqual(self.comment(text=self.content)['status'], 'missing_comment')
        self.rows.extend([['mine', 'shop', 'human'], ['another', 'peer', 'newer']])
        self.assertEqual(self.comment(text=self.content)['status'], 'already_replied')
        self.assertEqual(self.clicks, 0)

    def test_same_utc_slot_different_offset_new_execution_and_version(self):
        self.assertEqual(self.publish(), 'verified')
        self.run_info.execution_id = 'other'
        self.install('post', '2')
        self.bind('2026-12-15T23:00:00Z')
        self.assertEqual(self.publish(text='changed'), 'already_handled')
        self.assertEqual(self.clicks, 1)

    def test_new_origin_does_not_inherit_comment(self):
        self.parent()
        self.origin = 'http://127.0.0.1:8282'
        self.install('comment', '2')
        self.assertEqual(self.comment(text=self.content)['status'], 'unbound')
        self.rows = [['one', 'c', 'other']]
        self.assertEqual(observe_site(self.js, None, 'comment', 'shop', start=True)['status'], 'binding_changed')
        self.assertEqual(self.clicks, 0)

    def test_moved_publication_needs_its_own_observation(self):
        self.assertEqual(self.publish(), 'verified')
        self.origin = 'http://127.0.0.1:8282'
        self.install('post', '2')
        self.rows = []
        self.assertEqual(self.publish(), 'unbound')
        self.run_info.job_id = 'two'
        self.bind(self.instant)
        self.assertEqual(self.publish(), 'unbound')
        self.assertEqual(observe_site(self.js, None, 'post', 'shop', start=True)['status'], 'baseline')
        self.assertEqual(self.publish(), 'verified')
        self.assertEqual(self.publish(), 'already_handled')
        self.assertEqual(self.clicks, 2)

    def copy_package(self, kind, route):
        self.install(kind, '2')
        disable_site(kind)
        path = self.home / 'source.json'
        package = json.loads(path.read_text())
        package.update(id='copy', paths=['/' + route])
        path.write_text(json.dumps(package))
        install_site(lambda expr: True, path)
        self.route = route
        self.rows = []
        self.assertEqual(observe_site(self.js, None, 'copy', 'shop', start=True)['status'], 'baseline')

    def test_copy_keeps_publication_history(self):
        self.assertEqual(self.publish(), 'verified')
        self.copy_package('post', 'post')
        result = act_site(self.js, 'copy', 'shop', 'daily', action='publish', text=self.content)
        self.assertEqual(result['status'], 'already_handled')
        self.assertEqual(self.clicks, 1)

    def test_two_jobs_racing_via_different_catalogs_share_one_slot(self):
        self.run_info.job_id = 'two'
        record_run(self.data, self.run_info, 'peer', 'local', 'other-profile')
        with patch.dict(os.environ, BU_NAME='peer'):
            self.copy_package('post', 'other')
        restore_site(lambda expr: True, 'post', '1')
        ready = threading.Barrier(2, timeout=5)
        sessions = threading.local()

        def run(package, route, session):
            sessions.environ = dict(os.environ, BU_NAME=session)

            def page(expr):
                if expr == 'location.pathname':
                    return route
                result = self.js(expr)
                if 'SITE_EFFECT' in expr and result.get('rows') == []:
                    ready.wait()
                return result

            return act_site(page, package, 'shop', 'daily', action='publish', text=self.content)['status']

        with patch('site_runner.os', sessions), ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(run, 'post', '/post', 'session')
            second = pool.submit(run, 'copy', '/other', 'peer')
            self.assertCountEqual([first.result(), second.result()], ['verified', 'held'])
        self.assertEqual(self.clicks, 1)

    def test_other_list_cannot_repeat_a_comment(self):
        self.parent()
        self.assertEqual(self.comment(text=self.content)['status'], 'verified')
        self.copy_package('comment', 'other')
        self.rows = [['one', 'c', 'other']]
        self.assertEqual(observe_site(self.js, None, 'copy', 'shop')['new'], 1)
        self.rows = [['c', 'other', 'synthetic comment']]
        result = act_site(self.js, 'copy', 'shop', 'c', post_id='one', action='comment', text=self.content)
        self.assertEqual(result['status'], 'already_handled')
        self.assertEqual(self.clicks, 1)

    def test_copy_reconciles_an_interrupted_publication(self):
        self.fault = 'after'
        self.assertEqual(self.publish(), 'uncertain')
        evidence = self.rows
        self.copy_package('post', 'other')
        self.rows = evidence
        self.fault = None
        result = act_site(self.js, 'copy', 'shop', 'daily', action='publish', text=self.content)
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(self.clicks, 1)

    def test_ambiguous_legacy_effects_hold_only_matching_work(self):
        self.assertEqual(self.publish('done'), 'verified')
        self.fault = 'after'
        self.assertEqual(self.publish('pending'), 'uncertain')
        self.fault = None
        old = _key('post', 'shop', 'post')
        with closing(sqlite3.connect(self.data / 'observations.sqlite3')) as db, db:
            scope, = db.execute("SELECT stream FROM bindings WHERE package='post'").fetchone()
            for table in ('bindings', 'checkpoints', 'events'):
                db.execute(f'UPDATE {table} SET stream=? WHERE stream=?', (old, scope))
            db.execute('UPDATE effects SET stream=?', (old,))
        self.origin = 'http://127.0.0.1:8282'
        self.copy_package('post', 'post')

        def attempt(plan):
            return act_site(self.js, 'copy', 'shop', plan, action='publish', text=self.content)['status']
        self.assertEqual(attempt('done'), 'held')
        self.assertEqual(attempt('pending'), 'held')
        self.assertEqual(attempt('other'), 'verified')
        self.bind('2026-12-17T06:00:00+07:00')
        self.assertEqual(attempt('done'), 'verified')
        self.assertEqual(attempt('pending'), 'held')
        self.assertEqual(self.clicks, 4)

    def test_same_text_distinct_plans_and_repeated_hour(self):
        self.bind('2026-11-01T01:30:00-04:00')
        self.assertEqual(self.publish(), 'verified')
        self.assertEqual(self.publish('other'), 'verified')
        self.bind('2026-11-01T01:30:00-05:00')
        self.assertEqual(self.publish(), 'verified')
        self.assertEqual(self.clicks, 3)

    def test_no_manual_or_naive_occurrence(self):
        for instant in (None, '2026-12-16T06:00:00'):
            self.bind(instant)
            self.assertEqual(self.publish(), 'no_schedule')
        self.assertEqual(self.clicks, 0)

    def test_future_and_missed_slots_are_not_caught_up(self):
        self.bind(self.instant, -10)
        self.assertEqual(self.publish(), 'not_due')
        self.bind(self.instant, 60)
        self.assertEqual(self.publish(), 'missed')
        self.assertEqual(self.clicks, 0)
        with closing(sqlite3.connect(self.data / 'observations.sqlite3')) as db:
            self.assertIn('missed', db.execute('SELECT summary FROM reports ORDER BY rowid DESC').fetchone()[0])
        self.bind('2026-12-17T06:00:00+07:00')
        self.assertEqual(self.publish(), 'verified')

    def test_disconnect_after_click_reconciles_after_deadline(self):
        self.fault = 'after'
        self.assertEqual(self.publish(), 'uncertain')
        self.bind(self.instant, 300)
        self.assertEqual(self.publish(), 'verified')
        self.assertEqual(self.clicks, 1)

    def test_uncertain_slot_is_never_proof_for_the_next_slot(self):
        self.fault = 'missing'
        self.assertEqual(self.publish(), 'uncertain')
        self.bind('2026-12-17T06:00:00+07:00')
        self.assertEqual(self.publish(), 'held')
        self.assertEqual(self.clicks, 1)

    def test_existing_post_with_matching_content_not_accepted_as_new(self):
        self.rows = [['old', 'shop', self.content]]
        self.fault = 'missing'
        self.assertEqual(self.publish(), 'uncertain')
        self.rows.append(['other', 'different-owner', self.content])
        self.assertEqual(self.publish(), 'uncertain')
        self.assertEqual(self.clicks, 1)

    def test_disabling_each_action_preserves_the_other(self):
        self.parent()
        disable_site('post')
        self.assertEqual(self.publish(), 'no_package')
        self.assertEqual(self.comment(text=self.content)['status'], 'verified')
        disable_site('comment')
        restore_site(lambda expr: True, 'post', '1')
        self.assertEqual(self.comment(text=self.content)['status'], 'no_package')
        self.assertEqual(self.publish(), 'verified')

    def test_one_visible_post_cannot_verify_two_plans(self):
        self.fault = 'missing'
        self.assertEqual(self.publish('a'), 'uncertain')
        self.fault = None
        self.assertEqual(self.publish('b'), 'verified')
        self.assertEqual(self.publish('a'), 'uncertain')
        self.assertEqual(self.clicks, 2)
