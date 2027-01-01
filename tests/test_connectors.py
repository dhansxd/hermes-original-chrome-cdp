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

    def registered(self):
        self.ctx = ctx = Mock()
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
        return provider, execute

    def test_configured_site_to_store_then_private_dm_through_tool(self):
        provider, execute = self.registered()
        item = dict(provider='selected', label='project', kind='token')
        result = dict(item, origin=ORIGIN, account='owner', project='demo', event='new', field='Key', operation='save')

        def call(**args):
            raw = execute(args, task_id='job', session_id='session')
            self.assertNotIn(self.issuer.marker, raw)
            return json.loads(raw)

        self.assertEqual(call(action='private_result', session='task', result=result)['storage'], 'verified')
        again = call(action='private_result', session='task', result=result)
        self.assertEqual((again['creation'], again['storage'], again['current_storage']),
                         ('verified', 'verified', 'not_rechecked'))
        self.assertTrue(self.relay.private_residue)
        unrelated = call(action='private_result', session='task', result=result | dict(field='Other'))
        self.assertEqual(unrelated['creation'], 'not_authorized')
        with patch.object(self.issuer, 'state', return_value='ready'):
            other = call(action='private_result', session='task', result=result | dict(event='other'))
            self.assertEqual(other['creation'], 'not_attempted')
        with (patch.object(self.store, 'configured', False, create=True),
              patch('original_engine.vault.Keychain') as keychain):
            offline = call(action='private_result', session='task', result=result)
            self.assertFalse(offline['success'])
            self.assertEqual(offline['error'], 'provider_configuration_required')
            self.assertEqual((offline['creation'], offline['storage'], offline['current_storage']),
                             ('verified', 'verified', 'unavailable'))
            for change in (dict(event='other'), dict(label='other'), dict(provider='absent')):
                missing = call(action='private_result', session='task', result=result | change)
                self.assertEqual((missing['creation'], missing['storage']), ('not_attempted', 'unavailable'))
            keychain.assert_not_called()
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

    def bridge(self):
        provider, execute = self.registered()
        self.current = self.enterContext(patch('agent.browser_registry.get_provider', return_value=provider))

        def exchange(args, **kwargs):
            params = dict(task_id='job', session_id='session', alias='host')
            result = provider.exchange_private(args, **(params | kwargs))
            self.assertNotIn(self.issuer.marker, json.dumps(result))
            self.assertNotIn('host', provider.credential_stores.backends)
            return result

        return exchange, execute

    def test_hermes_to_site_bound_to_request_only(self):
        self.stage('First')
        exchange, execute = self.bridge()
        args = dict(action='private_input', session='task', target='tab',
                    private=dict(self.saved, provider='host', origin=ORIGIN, purpose='document'))
        read = Mock(return_value=self.issuer.marker)
        for change in ({'session_id': 'other'}, {'task_id': 'other'}, {'alias': 'other'}):
            self.assertFalse(exchange(args, read=read, **change)['success'])
        self.assertFalse(exchange(dict(args, target='other'), read=read)['success'])
        read.assert_not_called()
        self.assertEqual(exchange(args, read=read)['status'], 'filled')
        self.assertTrue(self.writes == [self.issuer.marker])
        read.assert_called_once_with('note', 'item-alias')
        self.surface.present.assert_not_called()
        raw = execute(args, task_id='job', session_id='session', read=read)
        self.assertFalse(json.loads(raw)['success'])
        self.assertEqual(read.call_count, 1)

    def test_site_to_hermes_verified_once(self):
        exchange, _ = self.bridge()
        result = dict(provider='host', label='project', kind='token', origin=ORIGIN, account='owner',
                      project='demo', event='new', field='Key', operation='save')
        args = dict(action='private_result', session='task', result=result)
        received = {}

        def write(kind, label, value):
            self.assertNotIn((kind, label), received)
            received[kind, label] = value
            return True

        for expected in ('verified_at_delivery', 'not_rechecked'):
            reply = exchange(args, read=lambda k, l: received.get((k, l)), write=write)
            self.assertEqual(reply['current_storage'], expected)
            self.assertTrue(reply['success'])
        self.assertTrue(received == {('token', 'project'): self.issuer.marker})
        self.assertEqual(self.issuer.calls, 1)
        self.surface.present.assert_not_called()

    def test_hermes_round_trip_without_site_or_persistent_registration(self):
        exchange, _ = self.bridge()
        self.surface.present.side_effect = lambda req, **kw: req.receive('whatsapp:owner', 'copy')
        forward = dict(operation='copy', source_provider='host', source_label='from',
                       provider='selected', label='test', kind='custom')
        back = dict(forward, source_provider='selected', source_label='test', provider='host', label='to')
        read = Mock(return_value=self.issuer.marker)
        write = Mock(return_value=True)
        for spec, callback in ((forward, dict(read=read)), (back, dict(write=write))):
            self.assertEqual(exchange(dict(action='credential', credential=spec), **callback)['status'], 'saved')
        self.assertTrue(write.call_args.args == ('custom', 'to', self.issuer.marker))
        self.assertEqual(write.call_count, 1)
        self.relay.wire.call.assert_not_called()

    def test_hermes_closed_presenter_cannot_reuse_sink_after_write_error(self):
        exchange, _ = self.bridge()
        retained = []

        def save(req, **kw):
            retained.append(req)
            req.receive('whatsapp:owner', 'save', self.issuer.marker)

        self.surface.present.side_effect = save
        write = Mock(side_effect=RuntimeError(self.issuer.marker))
        item = dict(operation='save', provider='host', kind='note', label='demo')
        args = dict(action='credential', credential=item)
        self.assertEqual(exchange(args, write=write)['status'], 'unconfirmed')
        req, = retained
        self.assertEqual(req.store.save(req.ref, self.issuer.marker), 'provider_operation_unavailable')
        self.assertEqual(write.call_count, 1)

    def test_hermes_rejects_wrong_profile_collision_and_hides_errors(self):
        exchange, _ = self.bridge()
        read = Mock(side_effect=RuntimeError(self.issuer.marker))
        item = dict(operation='view', provider='host', kind='custom', label='demo')
        args = dict(action='credential', credential=item)
        self.assertFalse(exchange(dict(args, credential=dict(item, provider='selected')),
                                  alias='selected', read=read)['success'])
        self.assertFalse(exchange(dict(action='open', url=ORIGIN), read=read)['success'])
        self.surface.present.assert_not_called()
        self.surface.present.side_effect = lambda req, **kw: req.reveal('whatsapp:owner', self.fail)
        self.assertEqual(exchange(args, read=read)['status'], 'unconfirmed')
        self.current.return_value = None
        self.assertEqual(exchange(args, read=read)['error'], 'task_not_admitted')
        self.assertEqual(read.call_count, 1)

    def automatic(self, **bindings):
        self.config['hermes'] = bindings
        provider, execute = self.registered()
        self.enterContext(patch('agent.browser_registry.get_provider', return_value=provider))

        def call(**request):
            raw = execute(request, task_id='job', session_id='session')
            self.assertNotIn(self.issuer.marker, raw)
            self.assertNotIn(self.issuer.marker, json.dumps(request))
            self.assertFalse(set(bindings) & provider.credential_stores.backends.keys())
            return json.loads(raw)

        return call

    def test_tool_uses_selected_mcp_source_for_private_field(self):
        self.stage('First')
        call = self.automatic(work=dict(mcp='trusted', read='get_item'))
        self.ctx.call_mcp.return_value = dict(ok=True, result='ok',
                                              structuredContent=dict(secret=self.issuer.marker))
        field = dict(self.saved, provider='work')
        private = dict(origin=ORIGIN, purpose='document', fields=[field])
        args = dict(action='private_input', session='task', private=private)
        self.assertFalse(call(**args, target='other')['success'])
        self.assertFalse(call(**args, target='tab', command='anything')['success'])
        self.ctx.call_mcp.assert_not_called()
        self.assertEqual(call(**args, target='tab')['status'], 'filled')
        self.ctx.call_mcp.assert_called_once_with('trusted', 'get_item',
                                                  dict(kind='note', label='item-alias', origin=ORIGIN))
        self.assertTrue(self.writes == [[self.issuer.marker]])
        self.surface.present.assert_not_called()

    def test_tool_saves_site_result_via_mcp_no_repeat(self):
        call = self.automatic(work=dict(mcp='trusted', write='add_item', read='get_item'))
        stored = []

        def mcp(server, tool, data):
            if tool == 'add_item':
                stored.append(data['secret'])
                return dict(ok=True, result=dict(status='saved'))
            return dict(ok=True, result=json.dumps(dict(secret=stored[0])))

        self.ctx.call_mcp.side_effect = mcp
        result = dict(provider='work', label='project', kind='token', origin=ORIGIN, account='owner',
                      project='demo', event='new', field='Key', operation='save')
        for status in ('verified_at_delivery', 'not_rechecked'):
            reply = call(action='private_result', session='task', result=result)
            self.assertEqual(reply['current_storage'], status)
        self.assertTrue(stored == [self.issuer.marker])
        self.assertEqual(self.issuer.calls, 1)
        self.assertEqual(self.ctx.call_mcp.call_count, 2)

    def test_tool_transfers_between_mcp_and_cli_without_generic_tool_or_site(self):
        helper = self.root / 'private-helper'
        helper.write_text(f'''#!{sys.executable}
import json,os,sys
request=json.load(sys.stdin)
assert len(sys.argv)==2 and request["label"]=="demo"
if sys.argv[1]=="add":
    assert request["secret"] not in str(os.environ)
    print(json.dumps(dict(status="saved")))
else:
    assert sys.argv[1]=="get"
    print(json.dumps(dict(secret="example-test-value")))
''')
        helper.chmod(0o700)
        call = self.automatic(local=dict(cli=str(helper), read='get', write='add'),
                              cloud=dict(mcp='trusted', read='fetch', write='create'))
        self.surface.present.side_effect = lambda req, **kw: req.receive('whatsapp:owner', 'copy')
        self.ctx.call_mcp.side_effect = [dict(ok=True, result=dict(secret=self.issuer.marker)),
                                         dict(ok=True, result=dict(status='saved'))]
        for source, dest in [('cloud', 'local'), ('local', 'cloud')]:
            item = dict(operation='copy', kind='custom', label='demo', source_label='demo',
                        source_provider=source, provider=dest)
            self.assertEqual(call(action='credential', credential=item)['status'], 'saved')
        self.assertEqual(self.ctx.call_mcp.call_args.args[2]['secret'], 'example-test-value')
        self.ctx.call_tool.assert_not_called()
        self.ctx.dispatch_tool.assert_not_called()
        self.relay.wire.call.assert_not_called()

    def test_tool_mcp_refusal_truncation_and_invalid_response_never_fall_back(self):
        self.stage('First')
        call = self.automatic(work=dict(mcp='trusted', read='get_item'))
        self.ctx.call_mcp.side_effect = [
            PermissionError(self.issuer.marker), dict(ok=False, error=self.issuer.marker),
            dict(ok=True, truncated=True, result=dict(secret=self.issuer.marker)),
            dict(ok=True, result=self.issuer.marker),
        ]
        private = dict(self.saved, provider='work', origin=ORIGIN, purpose='document')
        for _ in range(4):
            response = call(action='private_input', session='task', target='tab', private=private)
            self.assertFalse(response['success'])
        self.assertEqual(self.ctx.call_mcp.call_count, 4)
        self.assertFalse(self.writes)
        self.surface.present.assert_not_called()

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

    def stage(self, *labels):
        """Synthetic isolated document. Capture deliveries, not general browser commands."""
        self.empty = [dict(field=name, kind='note', type='text', required=True, choices=[]) for name in labels]
        self.writes = []

        def respond(method, params, *args, **kwargs):
            if method == 'Target.attachToTarget':
                return dict(sessionId='sid')
            if method == 'Page.getFrameTree':
                return dict(frameTree=dict(frame=dict(id='tab', loaderId='doc')))
            if method == 'Page.createIsolatedWorld':
                return dict(executionContextId=1)
            if method == 'Runtime.evaluate':
                self.assertNotIn('item-alias', params['expression'])
                return dict(result=dict(objectId='field'))
            if method == 'Runtime.callFunctionOn':
                mode, *values = params['arguments']
                if values:
                    self.writes.append(json.loads(json.dumps(values[0]['value'])))
                return dict(result=dict(value=self.empty[:] if mode['value'] == 'fields' else True))
            return {}

        self.relay.wire.call.side_effect = respond
        self.saved = dict(field='First', kind='note', source='stored', label='item-alias', provider='selected')
        self.form = dict(origin=ORIGIN, purpose='document', fields=[
            dict(field='Second', kind='note'), self.saved])
        channels = self.channels()
        store, ref = channels.stores.resolve('selected', 'note', 'item-alias', operation='save')
        self.assertEqual(store.save(ref, self.issuer.marker), 'saved')
        return channels

    def test_stage_asks_only_for_missing_manual_fields_and_delivers_once_in_document_order(self):
        channels = self.stage('First', 'Second')
        shown = []

        def present(req, **context):
            shown.append(req.describe())
            req.receive(req.destination.owner, 'use', ['typed'])
            req.receive(req.destination.owner, 'use', ['late'])

        self.surface.present.side_effect = present
        result = channels.run(self.task, self.form, **DM)
        self.assertEqual([m['fields'] for m in shown], [self.empty[1:]])
        self.assertNotIn('item-alias', str(shown))
        self.assertTrue(self.writes == [[self.issuer.marker, 'typed']])
        self.assertEqual((result['status'], result['storage']), ('filled', 'used'))
        self.assertNotIn(self.issuer.marker, str(result))

    def test_prefilled_manual_field_does_not_require_a_channel(self):
        channels = self.stage('First')
        result = channels.run(self.task, self.form, platform='telegram', actor='42', chat_id='42', chat_type='dm')
        self.assertEqual(result['status'], 'filled')
        self.assertTrue(self.writes == [[self.issuer.marker]])
        self.assertIsNone(channels._app)

    def test_no_manual_channel_does_not_authorize_a_partial_delivery(self):
        channels = self.stage('First', 'Second')
        self.store.perform = Mock(side_effect=AssertionError())
        with self.assertRaisesRegex(EngineError, 'channel_offline'):
            channels.run(self.task, self.form, platform='telegram', actor='42', chat_id='42', chat_type='dm')
        self.store.perform.assert_not_called()
        self.assertFalse(self.writes)
        self.assertIsNone(channels._app)

    def test_all_fields_completed_manually_are_not_a_verified_result(self):
        channels = self.stage('First', 'Second')

        def present(req, **context):
            self.empty.clear()
            req.receive(req.destination.owner, 'use', ['late'])

        self.surface.present.side_effect = present
        result = channels.run(self.task, self.form, **DM)
        self.assertEqual((result['input_status'], result['site_result']), ('already_filled', 'not_verified'))
        self.assertEqual(self.task.phase, 'active')
        self.assertFalse(self.writes)

    def test_unavailable_selected_item_never_prompts_or_writes_a_partial_form(self):
        channels = self.stage('First', 'Second')
        self.form['fields'][0].update(source='stored', label='missing', provider='selected')
        result = channels.run(self.task, self.form, **DM)
        self.assertEqual(result['storage'], 'not_found')
        self.assertFalse(self.writes)
        self.surface.present.assert_not_called()

    def test_site_filled_one_field_during_manual_input(self):
        channels = self.stage('First', 'Second')
        self.store.perform = Mock(side_effect=AssertionError())

        def present(req, **context):
            self.empty.pop(0)
            req.receive(req.destination.owner, 'use', ['typed'])

        self.surface.present.side_effect = present
        result = channels.run(self.task, self.form, **DM)
        self.assertEqual(result['status'], 'filled')
        self.assertEqual(self.writes, [[None, 'typed']])
        self.store.perform.assert_not_called()

    def test_site_completed_during_store_lookup_is_rechecked_without_a_write(self):
        channels = self.stage('First')
        self.form.update(account='owner', purpose='login')
        ready = False
        lookup = self.store.perform

        def read(*args, **kwargs):
            nonlocal ready
            ready = True
            return lookup(*args, **kwargs)

        self.store.perform = read
        with patch('original_engine.continuity.page_status',
                   side_effect=lambda *a: ('verified' if ready else 'not_ready', ('doc',))), \
             patch('original_engine.continuity.observe_attached', return_value=dict(site_result='verified')) as observe:
            result = channels.run(self.task, self.form, proof=self.proof, **DM)
        self.assertFalse(self.writes)
        self.assertEqual((result['input_status'], result['site_result']), ('not_used', 'verified'))
        observe.assert_called_once()
        self.surface.present.assert_not_called()

    def test_malformed_source_is_not_treated_as_manual(self):
        channels = self.stage('First')
        for malformed in (dict(self.saved, source='other'), dict(self.saved, value='forbidden'),
                          dict(field='First', kind='note', source='stored')):
            with self.assertRaisesRegex(EngineError, 'invalid_private_request'):
                channels.run(self.task, dict(self.form, fields=[malformed]), **DM)
        self.surface.present.assert_not_called()
        self.relay.wire.call.assert_not_called()

    def test_signup_verified_even_when_selected_storage_fails(self):
        channels = self.stage()
        spec = dict(origin=ORIGIN, purpose='signup', kind='password', field='New', account='owner',
                    label='item', provider='selected')
        self.store.perform = Mock(return_value='provider_configuration_required')
        self.surface.present.side_effect = lambda req, **kw: req.receive(req.destination.owner, 'save', self.issuer.marker)
        with patch('original_engine.continuity.page_status', return_value=('not_ready', ('doc',))), \
             patch('original_engine.continuity.observe_attached', return_value=dict(success=True, site_result='verified')):
            result = channels.run(self.task, spec, proof=self.proof, **DM)
        self.assertEqual((result['success'], result['site_result'], result['storage']),
                         (True, 'verified', 'provider_configuration_required'))
        self.assertTrue(self.writes == [self.issuer.marker])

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
