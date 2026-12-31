"""Private integrations with synthetic values. No live accounts or browser."""

import json
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from threading import RLock
from unittest.mock import Mock, patch

from independent_tool import TOOL, register_independent
from original_engine.channels import Channels
from original_engine.harness import EngineError
from original_engine.task import Identity, Task
from test_exchange import Backend
from test_receipt import Issuer

ORIGIN = 'https://example.org'
DM = dict(platform='whatsapp', actor='owner', chat_id='dm-id', chat_type='dm')


class Connectors(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = Backend()
        self.issuer = Issuer()
        self.verifier = Mock()
        self.verifier.authorized.return_value = True
        self.surface = Mock()
        self.adapters = dict(stores=self.store, sites=self.issuer, verification=self.verifier,
                             channels=self.surface)
        self.config = {'stores': {'selected': 'vault'}, 'sites': {ORIGIN: 'issuer'},
                       'verification': {'chosen': 'inbox'}, 'channels': {'whatsapp': 'private-view'}}
        self.lookup = self.enterContext(patch('original_engine.connectors.entry_points', side_effect=self.entries))
        self.relay = Mock(lock=RLock(), private_phase=False, live_casts={}, private_residue=False, clients=set(),
                          closed=False, disconnected=False, owned_pages={'tab'}, dialog_sessions=set())
        self.relay._inventory.return_value = [dict(targetId='tab', type='page')]
        self.relay.wire.call.return_value = dict(sessionId='sid')
        self.task = Task(Identity(self.root, 'whatsapp:owner', 'job', 'local', 'Default'), sys.executable, self.relay)
        self.task.engine.target = 'tab'
        self.task.guard = Mock()
        self.spec = dict(origin=ORIGIN, purpose='verification', kind='otp', field='Code',
                         source='totp', provider='chosen', account='owner', event='event')
        self.proof = dict(origin=ORIGIN, account='owner', expect='Completed')

    def entries(self, group, name):
        role = group.removeprefix('original_chrome.')
        self.assertIn(name, self.config[role].values())
        return [Mock(load=Mock(return_value=lambda home: self.adapters[role]))]

    def channels(self):
        channels = Channels(lambda: None, None, workspace=self.root, connectors=self.config)
        self.addCleanup(channels.close)
        return channels

    def test_configured_site_to_store_then_private_dm_through_tool(self):
        ctx = Mock()
        ctx.state.data_dir = self.root
        ctx.get_config.side_effect = {'private_connectors': self.config, 'execution_mode': 'independent'}.get
        ctx.session_surface.return_value = 'whatsapp'
        owner = ('job', 'session')
        choice = Mock(finished=False, switching=False, parked=False, writer=TOOL, browser_name='task',
                      owner=owner, device='local')
        provider = Mock(lock=RLock(), profile_choices={'route': choice}, profile_routes={'task': 'route'},
                        unloading=False, finishing=set(), owners={'task': owner}, waiting={}, windows=None,
                        independent={'task': self.task})
        register_independent(ctx, provider, mode='independent')
        execute = ctx.register_tool.call_args.kwargs['handler']
        env = dict(HERMES_SESSION_PLATFORM='whatsapp', HERMES_SESSION_ID='session',
                   HERMES_SESSION_ACTOR_ID='owner', HERMES_SESSION_CHAT_ID='dm-id', HERMES_SESSION_CHAT_TYPE='dm')
        self.enterContext(patch('gateway.session_context.get_session_env', side_effect=env.get))
        self.enterContext(patch('original_engine.continuity.page_status', return_value=('verified', ('doc',))))
        item = dict(provider='selected', label='project', kind='token')
        result = dict(item, origin=ORIGIN, account='owner', project='demo', event='new', field='Key', operation='save')

        def call(**args):
            raw = execute(args, task_id='job', session_id='session')
            self.assertNotIn(self.issuer.marker, raw)
            return json.loads(raw)

        self.assertEqual(call(action='private_result', session='task', result=result)['storage'], 'verified')
        call(action='private_result', session='task', result=result)
        self.assertEqual(self.issuer.calls, 1)
        self.surface.present.assert_not_called()
        shown = []

        def reveal(request, **context):
            shown.append(context)
            request.reveal('whatsapp:owner', lambda value: value == self.issuer.marker)
            request.receive('whatsapp:owner', 'done')
            return self.issuer.marker

        self.surface.present.side_effect = reveal
        self.assertEqual(call(action='credential', credential=dict(item, operation='view'))['status'], 'viewed')
        self.assertEqual(shown, [dict(actor='owner', chat_id='dm-id')])
        self.assertEqual(call(action='private_result', session='task', result=dict(
            result, origin='https://other.example'))['error'], 'site_connector_unavailable')

    def test_private_channel_save_cancel_group_and_no_diagnostics(self):
        channels = self.channels()
        spec = dict(operation='save', provider='selected', label='saved', kind='note')
        marker = self.issuer.marker
        self.surface.present.side_effect = lambda r, **kw: r.receive('whatsapp:owner', 'save', marker)
        self.assertEqual(channels.exchange(spec, 'task', 'route', **DM)['status'], 'saved')
        self.surface.present.side_effect = lambda r, **kw: r.receive('whatsapp:owner', 'cancel')
        self.assertEqual(channels.exchange(spec, 'task', 'route', **DM)['status'], 'cancelled')
        self.surface.present.side_effect = EngineError(marker)
        self.assertEqual(channels.exchange(spec, 'task', 'route', **DM)['status'], 'channel_offline')
        with self.assertRaisesRegex(EngineError, 'unsupported_channel'):
            channels.exchange(spec, 'task', 'route', **dict(DM, chat_type='group'))
        self.assertEqual(self.surface.present.call_count, 3)
        self.assertEqual(len(self.store.values), 1)

    def test_missing_or_duplicate_entry_does_not_choose_a_provider(self):
        self.lookup.side_effect = lambda **kw: [Mock(), Mock()]
        channels = self.channels()
        self.assertFalse(channels.presenters or channels.sites or channels.verification)
        with self.assertRaisesRegex(EngineError, 'provider_unavailable'):
            channels.stores.resolve('selected', 'token', 'label')

    def test_bound_code_is_used_once_and_resumes_on_same_attachment(self):
        channels = self.channels()
        self.verifier.resolve.side_effect = lambda c: dict(challenge=c, expires_at=time.time()+15,
                                                           code=self.issuer.marker)
        self.relay.wire.call.side_effect = [
            dict(sessionId='sid'), {},
            dict(frameTree=dict(frame=dict(id='tab', loaderId='doc'))), dict(executionContextId=1),
            dict(result=dict(objectId='field')), *[dict(result=dict(value=True))] * 4, {},
        ]
        with patch('original_engine.continuity.page_status', return_value=('verification_pending', ('doc',))), \
             patch('original_engine.continuity.observe_attached', return_value=dict(status='verified')) as observe:
            result = channels.run(self.task, self.spec, proof=self.proof, **DM)
        self.assertEqual(result['input_status'], 'filled')
        self.assertEqual(observe.call_args.args, (self.task, self.relay, 'sid', self.proof))
        self.assertNotIn(self.issuer.marker, str(result))
        self.assertEqual(sum(self.issuer.marker in str(c) for c in self.relay.wire.call.call_args_list), 1)
        self.surface.present.assert_not_called()

    def test_mail_confirmation_does_not_repeat_and_checks_original_site(self):
        channels = self.channels()
        spec = dict(self.spec, source='magic_link', kind='magic_link', field='Check inbox')
        confirm = Mock(side_effect=RuntimeError(self.issuer.marker))
        self.verifier.resolve.side_effect = lambda c: dict(challenge=c, expires_at=time.time()+15, confirm=confirm)
        with patch('original_engine.connectors.page_status',
                   side_effect=lambda *a: ('verified' if a[-1]['expect'] == spec['field'] else 'not_ready', ('doc',))), \
             patch('original_engine.connectors.observe_attached', return_value=dict(status='verified')) as observe:
            self.assertEqual(channels.run(self.task, spec, proof=self.proof, **DM)['status'], 'verified')
            with self.assertRaisesRegex(EngineError, 'verification_unconfirmed'):
                channels.run(self.task, spec, proof=self.proof, **DM)
        observe.assert_called_once_with(self.task, self.relay, 'sid', self.proof)
        confirm.assert_called_once()
        self.verifier.resolve.assert_called_once()

    def test_manual_completion_or_replaced_document_skips_mail_confirmation(self):
        spec = dict(self.spec, source='magic_link', kind='magic_link', field='Check inbox')
        confirm = Mock()
        self.verifier.resolve.side_effect = lambda c: dict(challenge=c, expires_at=time.time()+15, confirm=confirm)
        waiting = ('not_ready', ('doc',))
        ready = ('verified', ('doc',))
        channels = self.channels()
        with patch('original_engine.connectors.page_status',
                   side_effect=[waiting, ready, ready, waiting, ready, waiting, ('verified', ('other',))]), \
             patch('original_engine.connectors.observe_attached', return_value=dict(status='verified')):
            self.assertEqual(channels.run(self.task, spec, proof=self.proof, **DM)['status'], 'verified')
            with self.assertRaisesRegex(EngineError, 'private_destination_changed'):
                channels.run(self.task, dict(spec, event='second'), proof=self.proof, **DM)
        confirm.assert_not_called()

    def test_cancel_during_mailbox_lookup_never_sends_the_code(self):
        def cancel(challenge):
            self.task.pending.receive(challenge.owner, 'cancel')
            return dict(challenge=challenge, expires_at=time.time()+15, code=self.issuer.marker)

        self.verifier.resolve.side_effect = cancel
        self.relay.wire.call.side_effect = [
            dict(sessionId='sid'), {},
            dict(frameTree=dict(frame=dict(id='tab', loaderId='doc'))), dict(executionContextId=1),
            dict(result=dict(objectId='field')), dict(result=dict(value=True)), {},
        ]
        with patch('original_engine.continuity.page_status', return_value=('verification_pending', ('doc',))):
            result = self.channels().run(self.task, dict(self.spec, source='email'), proof=self.proof, **DM)
        self.assertEqual(result['status'], 'cancelled')
        self.assertNotIn(self.issuer.marker, str(self.relay.wire.call.call_args_list))
        self.assertIsNone(self.task.pending)

    def test_email_mismatch_expiry_and_changed_task_do_not_deliver(self):
        channels = self.channels()
        spec = dict(self.spec, source='email')
        with self.assertRaisesRegex(EngineError, 'private_proof_mismatch'):
            channels.run(self.task, spec, proof=dict(self.proof, account='other'), **DM)
        self.verifier.authorized.assert_not_called()
        from original_engine.connectors import Challenge, _resolve
        c = Challenge('owner', 'job', 'tab', ORIGIN, 'owner', 'event', 'email')
        for wrong in (dict(account='other'), dict(event='old'), dict(task='other'), dict(target='other'), {}):
            self.verifier.resolve.return_value = dict(challenge=replace(c, **wrong), code=self.issuer.marker,
                                                      expires_at=time.time() + (15 if wrong else -1))
            with self.assertRaisesRegex(EngineError, '^verification_unavailable$'):
                _resolve(self.verifier, c, self.task.identity)
        self.verifier.resolve.side_effect = EngineError(self.issuer.marker)
        with self.assertRaisesRegex(EngineError, '^verification_unavailable$'):
            _resolve(self.verifier, c, self.task.identity)
        self.relay.wire.call.assert_not_called()
