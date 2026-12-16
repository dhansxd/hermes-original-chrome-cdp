"""Ledger and draft boundary tests with synthetic DOM snapshots."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package_lifecycle import STATE_DIRECTORY
from social_fixture import act_site, prepare_social
from site_model import complete_ticket
from site_observer import observe_site, record_run
from site_packages import disable_site, install_site, remove_site


class ActionTests(unittest.TestCase):
    origin = 'http://127.0.0.1:8190'
    thread = 'thread'
    body = 'private-test-inbound'
    reply = 'private-test-outbound'

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home), BU_NAME='test'))
        self.data = self.home / 'plugin-data' / STATE_DIRECTORY
        install_site(lambda expr: True, prepare_social(self.home, self.origin))
        self.run_info = SimpleNamespace(job_id='one', execution_id='run', profile='here', scheduled_instant=None)
        record_run(self.data, self.run_info, 'test', 'local', 'profile')
        self.ctx = SimpleNamespace(state=SimpleNamespace(data_dir=self.data),
                                   current_cron_execution=lambda: self.run_info, llm=Mock())
        self.ctx.llm.complete.return_value.text = json.dumps({'text': self.reply})
        self.rows = []
        self.sent = 0
        self.mode = ''
        self.package = {
            'format': 1, 'id': 'sample', 'version': '1', 'origins': [self.origin], 'paths': ['/dm'],
            'catalog': {'account': {'selector': 'header', 'attribute': 'data-id'},
                        'item': {'selector': 'article', 'attribute': 'data-id'}, 'control': 'button'},
            'observation': {'kind': 'dm', 'parent': 'data-parent', 'author': 'data-author',
                            'next': 'a.next', 'end': 'footer'},
            'simulation': {'conversation': 'section', 'editor': 'textarea', 'body': 'span'},
        }
        self.install()
        self.observe(start=True)
        self.rows = [['first', 'customer', self.body], ['second', 'customer', self.body]]
        self.observe()

    def install(self):
        source = self.home / 'source.json'
        source.write_text(json.dumps(self.package))
        install_site(lambda expr: True, source)

    def js(self, expr):
        if expr == 'location.origin':
            return self.origin
        if expr == 'location.pathname':
            return '/dm'
        if 'SITE_EFFECT' not in expr:
            return {'rows': [[self.thread, mid, who] for mid, who, _ in reversed(self.rows)], 'next': None}
        if 'applyEffect' in expr and expr.endswith('true)'):
            if self.mode == 'before':
                raise ConnectionError('lost before click')
            if self.mode == 'draft':
                return {'reason': 'manual_draft'}
            self.sent += 1
            if self.mode != 'missing':
                self.rows.append(['out', 'shop', self.reply])
            if self.mode == 'after':
                raise ConnectionError('lost after click')
            return {'clicked': True}
        return {'rows': [list(row) for row in self.rows]}

    def observe(self, start=False):
        return observe_site(self.js, None, 'sample', 'shop', start=start)

    def act(self, **kwargs):
        return act_site(self.js, 'sample', 'shop', self.thread, action='reply', **kwargs)

    def test_disabling_code_stops_pending_model_and_effect_with_catalog_still_active(self):
        ticket = self.act()['ticket']
        disable_site('sosial')
        self.assertEqual(complete_ticket(self.ctx, ticket)['status'], 'inactive')
        self.ctx.llm.complete.assert_not_called()
        self.assertEqual(self.act(text=self.reply)['status'], 'inactive')
        self.assertEqual(self.observe()['status'], 'ok')
        self.assertEqual(self.sent, 0)

    def test_removing_code_while_reading_prevents_click(self):
        def page(expr):
            result = self.js(expr)
            if 'SITE_EFFECT' in expr and expr.endswith('false)'):
                remove_site('sosial')
            return result

        result = act_site(page, 'sample', 'shop', self.thread, action='reply', text=self.reply)
        self.assertEqual(result['status'], 'inactive')
        self.assertEqual(self.sent, 0)

    def test_navigation_between_step_selection_and_catalog_lookup_stops_dispatch(self):
        paths = iter(['/requests', '/dm', '/dm'])

        def page(expr):
            if expr == 'location.pathname':
                return next(paths)
            return self.js(expr)

        result = act_site(page, 'sample', 'shop', self.thread, action='reply', text=self.reply)
        self.assertEqual((result['status'], self.sent), ('site_changed', 0))

    def test_removal_during_final_catalog_check_stops_dispatch(self):
        seen = False

        def page(expr):
            nonlocal seen
            if 'SITE_EFFECT' in expr:
                seen = True
            if seen and expr == 'location.pathname':
                remove_site('sosial')
            return self.js(expr)

        result = act_site(page, 'sample', 'shop', self.thread, action='reply', text=self.reply)
        self.assertEqual(result['status'], 'inactive')
        self.assertEqual(self.sent, 0)

    def test_removal_during_completion_discards_output(self):
        def remove(**kwargs):
            remove_site('sosial')
            return SimpleNamespace(text=json.dumps({'text': self.reply}))

        self.ctx.llm.complete.side_effect = remove
        result = complete_ticket(self.ctx, self.act()['ticket'])
        self.assertEqual(result, {'status': 'inactive'})
        self.assertFalse(list(self.data.rglob('*.draft')))

    def test_reinstall_does_not_revive_model_tickets(self):
        prepared = complete_ticket(self.ctx, self.act()['ticket'])['ticket']
        pending = self.act()['ticket']
        remove_site('sosial')
        install_site(lambda expr: True, self.home / 'sosial')
        self.assertEqual(complete_ticket(self.ctx, pending)['status'], 'inactive')
        self.assertEqual(self.act(draft=prepared)['status'], 'stale_draft')
        self.assertEqual(self.sent, 0)

    def test_only_observed_messages_and_verified_outgoing_may_finish(self):
        self.assertEqual(self.act(text=self.reply)['status'], 'verified')
        self.assertEqual(self.sent, 1)
        self.act(text=self.reply)
        self.assertEqual(self.sent, 1)
        path = self.data / 'observations.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE state='verified'").fetchone()[0], 2)
        for private in (self.body, self.reply):
            self.assertNotIn(private.encode(), path.read_bytes())

    def test_interruption_before_click_requires_reconciliation_not_retry(self):
        self.mode = 'before'
        self.assertEqual(self.act(text=self.reply)['status'], 'uncertain')
        self.mode = ''
        self.assertEqual(self.act(text=self.reply)['status'], 'uncertain')
        self.assertEqual(self.sent, 0)

    def test_copied_inbox_cannot_reply_to_part_of_an_already_handled_group(self):
        self.assertEqual(self.act(text=self.reply)['covered'], 2)
        first = self.rows[0]
        disable_site('sample')
        self.package['id'] = 'another'
        self.install()
        self.rows = []
        observe_site(self.js, None, 'another', 'shop', start=True)
        self.rows = [first]
        self.assertEqual(observe_site(self.js, None, 'another', 'shop')['new'], 1)
        result = act_site(self.js, 'another', 'shop', self.thread, action='reply', text=self.reply)
        self.assertEqual(result['status'], 'already_handled')
        self.assertEqual(self.sent, 1)

    def test_interruption_after_click_reconciles_across_new_run(self):
        self.mode = 'after'
        self.assertEqual(self.act(text=self.reply)['status'], 'uncertain')
        self.run_info.execution_id = 'next'
        record_run(self.data, self.run_info, 'next', 'local', 'profile')
        with patch.dict(os.environ, BU_NAME='next'):
            self.assertEqual(self.act(text=self.reply)['status'], 'verified')
        self.assertEqual(self.sent, 1)

    def test_absent_or_wrong_proof_blocks_a_second_send_even_with_new_input(self):
        self.mode = 'missing'
        self.assertEqual(self.act(text=self.reply)['status'], 'uncertain')
        self.rows.extend([['wrong', 'shop', 'other'], ['later', 'customer', self.body]])
        self.observe()
        self.assertEqual(self.act(text=self.reply)['status'], 'uncertain')
        self.assertEqual(self.sent, 1)

    def test_manual_change_before_click_is_not_a_send(self):
        self.mode = 'draft'
        self.assertEqual(self.act(text=self.reply)['status'], 'manual_draft')
        self.mode = ''
        self.assertEqual(self.act(text=self.reply)['status'], 'verified')
        self.assertEqual(self.sent, 1)

    def test_unknown_and_own_messages_are_never_replied_to(self):
        self.rows.append(['not-observed', 'customer', self.body])
        self.assertEqual(self.act(text=self.reply)['status'], 'unobserved')
        self.rows.append(['human', 'shop', 'already answered'])
        self.assertEqual(self.act(text=self.reply)['status'], 'already_replied')
        self.assertEqual(self.sent, 0)

    def test_ticket_scoped_to_run_one_use_and_no_untrusted_control(self):
        request = self.act()
        self.assertNotIn(self.body, json.dumps(request))
        self.assertEqual(request['status'], 'needs_draft')
        self.run_info.execution_id = 'other'
        self.assertEqual(complete_ticket(self.ctx, request['ticket'])['status'], 'invalid_ticket')
        self.ctx.llm.complete.assert_not_called()
        self.run_info.execution_id = 'run'
        result = complete_ticket(self.ctx, request['ticket'])
        self.assertNotIn(self.reply, json.dumps(result))
        self.assertEqual(complete_ticket(self.ctx, request['ticket'])['status'], 'invalid_ticket')
        self.assertEqual(self.act(draft=result['ticket'])['status'], 'verified')
        self.assertEqual(self.sent, 1)
        self.assertFalse(list(self.data.rglob('*.draft')))

    def test_changed_context_discards_draft(self):
        ticket = complete_ticket(self.ctx, self.act()['ticket'])['ticket']
        self.rows.append(['newer', 'customer', 'more'])
        self.observe()
        self.assertEqual(self.act(draft=ticket)['status'], 'stale_draft')
        self.assertEqual(self.sent, 0)
        self.assertFalse(list(self.data.rglob('*.draft')))

    def test_unexpected_model_instructions_never_run(self):
        for output in ({'text': 'a', 'recipient': 'different'}, {'tool': 'send'}, {}, {'skip': True}):
            self.ctx.llm.complete.return_value.text = json.dumps(output)
            result = complete_ticket(self.ctx, self.act()['ticket'])
            self.assertNotIn('ticket', result)
        self.assertEqual(self.sent, 0)

    def test_disabled_and_non_loopback_cannot_act(self):
        disable_site('sample')
        self.assertEqual(self.act(text=self.reply)['status'], 'no_package')
        self.package.update(version='2', origins=['https://app.example'])
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(self.sent, 0)

    def test_invalidated_draft_is_consumed_even_when_human_replied(self):
        draft_id = complete_ticket(self.ctx, self.act()['ticket'])['ticket']
        self.rows.append(['manual', 'shop', 'typed by user'])
        self.assertEqual(self.act(draft=draft_id)['status'], 'already_replied')
        self.rows.pop()
        self.assertEqual(self.act(draft=draft_id)['status'], 'stale_draft')
        self.assertEqual(self.sent, 0)

    def test_duplicate_message_identity_cannot_be_proof(self):
        self.mode = 'missing'
        self.assertEqual(self.act(text=self.reply)['status'], 'uncertain')
        self.rows.extend([['out', 'shop', self.reply], ['out', 'shop', self.reply]])
        self.assertEqual(self.act(text=self.reply)['status'], 'uncertain')
        self.assertEqual(self.sent, 1)

    def test_incoming_message_changes_and_refreshes_context(self):
        draft_id = complete_ticket(self.ctx, self.act()['ticket'])['ticket']
        self.rows.append(['latest', 'customer', 'last'])
        self.assertEqual(self.act(draft=draft_id)['status'], 'unobserved')
        self.observe()
        fresh = complete_ticket(self.ctx, self.act()['ticket'])
        prompt = self.ctx.llm.complete.call_args.kwargs['messages']
        self.assertEqual(json.loads(prompt[1]['content']), [self.body, self.body, 'last'])
        self.assertEqual(self.act(draft=fresh['ticket']), {'status': 'verified', 'covered': 3})
        self.assertFalse(list(self.data.rglob('*.draft')))

    def test_host_rejects_forged_ticket_without_state(self):
        (self.data / 'observations.sqlite3').unlink()
        self.assertEqual(complete_ticket(self.ctx, 'a' * 96)['status'], 'invalid_ticket')
        self.ctx.llm.complete.assert_not_called()

    def test_expired_ticket_never_reaches_model(self):
        ticket = self.act()['ticket']
        with patch('time.time', return_value=99999999999):
            self.assertEqual(complete_ticket(self.ctx, ticket)['status'], 'invalid_ticket')
        self.ctx.llm.complete.assert_not_called()
        self.assertFalse(list(self.data.rglob('*.draft')))

    def test_terminal_status_does_not_depend_on_request_to_draft(self):
        self.rows.append(['own', 'shop', 'done'])
        self.assertEqual(self.act()['status'], 'already_replied')
        self.assertEqual(self.sent, 0)

    def test_interruption_while_model_is_running_cannot_recreate_draft(self):
        request = self.act()['ticket']

        def interrupt(**kwargs):
            (self.data / 'site-drafts' / request[:64]).rmdir()
            return SimpleNamespace(text=json.dumps({'text': self.reply}))

        self.ctx.llm.complete.side_effect = interrupt
        self.assertNotIn('ticket', complete_ticket(self.ctx, request))
        self.assertFalse(list(self.data.rglob('*.draft')))

    def test_unclaimed_expired_ticket_removed_on_next_request(self):
        self.act()
        old = next(self.data.rglob('*.draft'))
        os.utime(old, (1, 1))
        self.act()
        self.assertFalse(old.exists())
        self.assertEqual(len(list(self.data.rglob('*.draft'))), 1)

    def test_new_request_after_verified_acceptance_keeps_older_boundary(self):
        self.package.update(id='requests', paths=['/requests'],
                            simulation={'conversation': 'section', 'request': 'data-request'})
        self.package['observation']['kind'] = 'request'
        self.install()
        self.rows = [['old', 'a', 'request']]
        active = False

        def js(expr):
            nonlocal active
            if expr == 'location.pathname':
                return '/requests'
            if 'SITE_EFFECT' not in expr:
                return self.js(expr)
            if expr.endswith(',true)'):
                self.rows.pop()
                active = True
                return {'clicked': True}
            return {'active': 'chat'} if active else {'author': 'b'}

        observe_site(js, None, 'requests', 'shop', start=True)
        self.rows.append(['accepted', 'b', 'request'])
        self.assertEqual(observe_site(js, None, 'requests', 'shop')['new'], 1)
        result = act_site(js, 'requests', 'shop', 'accepted', action='accept')
        self.assertEqual(result['status'], 'verified')
        self.rows.append(['next', 'c', 'request'])
        result = observe_site(js, None, 'requests', 'shop')
        self.assertEqual((result['status'], result['new']), ('ok', 1), result)
        self.rows.pop()  # Unexplained loss of an unaccepted request must still stop the scan.
        self.assertIn('missing_boundary', observe_site(js, None, 'requests', 'shop')['reasons'])
