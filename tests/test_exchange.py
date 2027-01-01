"""Component checks of the credential boundary, not evidence of a live channel."""

import http.client
import json
import os
import pty
import secrets
import select
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from independent_tool import TOOL, register_independent, action_error
from plugin import ChromeProvider, NAME
from original_engine.channels import Channels
from original_engine.exchange import ItemRequest, Stores
from original_engine.harness import EngineError
from original_engine.private import Destination, LocalForm, Request, terminal
from original_engine.private_ui import MINI_PAGE
from original_engine.telegram_private import Launches, MiniApp, TelegramButtons


class Backend:
    def __init__(self):
        self.values = {}

    def perform(self, action, ref, *, value=None, consume=None):
        if action == 'add' and ref in self.values:
            return 'label_exists'
        if action != 'add' and ref not in self.values:
            return 'not_found'
        if action == 'apply':
            return 'used' if consume(self.values[ref]) else 'unconfirmed'
        if action == 'delete':
            del self.values[ref]
            return 'deleted'
        self.values[ref] = value
        return 'updated' if action == 'update' else 'saved'


class Exchange(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stores = Stores(self.root)
        self.source = Backend()
        self.stores.register('source', self.source)
        self.other = Backend()
        self.stores.register('other', self.other)
        self.marker = secrets.token_urlsafe(28)
        self.now = 2
        self.spec = dict(provider='source', kind='arsip tertentu', label='catatan')

    def request(self, op, owner='42', **kwargs):
        return ItemRequest(self.stores, owner, 'task', dict(self.spec, operation=op, **kwargs),
                           clock=lambda: self.now)

    def test_explicit_stored_item_goes_to_the_bound_field_once_without_a_ui(self):
        from contextlib import nullcontext
        from threading import RLock
        from original_engine.task import Identity, Task

        self.assertEqual(self.request('save').receive('42', 'save', self.marker), 'saved')
        channels = Channels(lambda: None, Mock(), workspace=self.root)
        channels.stores = self.stores
        spec = dict(self.spec, source='stored', origin='https://example.org', field='Value', purpose='document')
        relay = Mock(lock=RLock(), private_observer='sid', private_phase=True, clients=set(),
                     closed=False, disconnected=False, owned_pages={'tab'}, dialog_sessions=set())
        task = Task(Identity(self.root, 'chat', 'job', 'local', 'Default'), sys.executable, relay)
        task.engine.target = 'tab'
        task.guard = Mock()
        relay.wire.call.side_effect = [
            dict(frameTree=dict(frame=dict(id='tab', loaderId='doc'))),
            dict(executionContextId=1), dict(result=dict(objectId='field')),
            *[dict(result=dict(value=True))] * 3,
        ]
        with patch('original_engine.private_session.private_page', return_value=nullcontext((relay, 'sid', 'tab'))):
            result = channels.run(task, spec, platform='telegram', actor='42', chat_id='42', chat_type='dm')
        self.assertEqual((result['status'], result['storage']), ('filled', 'used'))
        self.assertNotIn(self.marker, json.dumps(result))
        self.assertTrue(relay.private_residue)
        self.assertEqual(sum(self.marker in str(call) for call in relay.wire.call.call_args_list), 1)
        self.assertIsNone(channels._app)
        channels.post.assert_not_called()

    def test_direct_storage_needs_host_identity_not_a_form_endpoint(self):
        channels = Channels(lambda: {}, Mock(), workspace=self.root)
        for channel in ('telegram', 'whatsapp'):
            ctx = dict(platform=channel, actor='42', chat_id='42', chat_type='dm')
            self.assertTrue(channels.principal(**ctx, direct=True)[0])
            with self.assertRaises(EngineError):
                channels.principal(**ctx)
            with self.assertRaises(EngineError):
                channels.principal(**dict(ctx, actor=''), direct=True)
        self.assertIsNone(channels._app)

    def test_save_checks_provider_before_asking_for_a_private_label(self):
        channels = Channels(lambda: None, Mock(), workspace=self.root)
        channels.stores = self.stores
        spec = dict(provider='source', kind=self.spec['kind'], operation='save')
        self.source.capabilities = {'use'}
        self.source.for_item = Mock(return_value=self.other)
        context = dict(platform='desktop', actor='', chat_id='', chat_type='')
        with patch('original_engine.channels.desktop', return_value='cancelled') as present:
            with self.assertRaisesRegex(EngineError, 'provider_operation_unavailable'):
                channels.exchange(spec, 'task', 'route', **context)
            present.assert_not_called()
            self.source.for_item.assert_not_called()

            self.source.capabilities = {'save'}
            self.other.capabilities = {'use'}
            present.side_effect = lambda r: r.receive(r.destination.owner, 'save',
                                                      dict(label='catatan', value=self.marker))
            result = channels.exchange(spec, 'task', 'route', **context)
            self.assertEqual(result['status'], 'provider_operation_unavailable')
            self.assertFalse(self.other.values)
            self.other.capabilities = {'save'}
            result = channels.exchange(spec, 'task', 'route', **context)
            self.assertEqual(result['status'], 'saved')
            self.assertTrue(list(self.other.values.values()) == [self.marker])

    def test_new_label_can_be_chosen_in_private_without_a_browser(self):
        spec = dict(provider='source', kind=self.spec['kind'], operation='save')
        for expected in ['saved', 'label_exists']:
            req = ItemRequest(self.stores, '42', 'task', spec)
            self.assertFalse(req.describe()['label'])
            self.assertEqual(req.receive('42', 'save', dict(label='catatan', value=self.marker)), expected)
            self.assertNotIn(self.marker, req.summary())
        self.assertEqual(self.request('view').reveal('42', lambda v: v == self.marker), 'showing')
        with self.assertRaisesRegex(EngineError,'invalid_credential_request'):
            ItemRequest(self.stores,'42','task',dict(spec,operation='view'))

    def test_one_item_cross_channel_fresh_owner_no_site(self):
        a = self.request('save')
        self.assertNotIn('origin', a.describe())
        self.assertNotIn('profile', a.describe())
        self.assertEqual(a.receive('42', 'save', self.marker), 'saved')
        self.assertEqual(a.receive('42', 'save', 'again'), 'inactive')
        b = self.request('view', 'local:1')
        self.assertEqual(a.ref, b.ref)
        self.assertEqual(b.receive('local:1', 'view'), 'inactive')
        self.assertEqual(b.reveal('42', self.fail), 'inactive')
        self.assertEqual(b.reveal('local:1', lambda x: x == self.marker), 'showing')
        self.assertFalse(b.done.is_set())
        self.assertNotIn(self.marker, json.dumps(b.describe()) + b.summary() + repr(b))
        self.assertEqual(b.reveal('local:1', self.fail), 'inactive')
        self.assertEqual(b.receive('local:1', 'done'), 'viewed')
        self.assertTrue(b.done.is_set())
        d = Destination('42','task','profile','tab','doc','https://example.org','login',a.destination.kind)
        self.assertNotEqual(a.ref, a.store.reference(d, 'local', 'catatan'))
        self.assertNotEqual(a.ref, self.request('view', kind='different').ref)
        self.assertNotEqual(a.ref, self.request('view', provider='other').ref)

    def test_multiline_item_keeps_blank_lines_and_trailing_newline_across_channels(self):
        kind = 'kode pemulihan'
        value = self.marker + '\r\n\r\n  ' + self.marker + '\n'
        save = self.request('save', kind=kind)
        self.assertEqual(save.receive('42', 'save', value), 'saved')
        copy = self.request('copy', 'local:1', kind=kind, provider='other',
                            source_provider='source', source_label='catatan')
        self.assertEqual(copy.receive('local:1', 'copy'), 'saved')
        view = self.request('view', kind=kind, provider='other')
        self.assertEqual(view.reveal('42', lambda shown: shown == value), 'showing')
        self.assertEqual(view.receive('42', 'done'), 'viewed')
        for request in (save, copy, view):
            self.assertNotIn(self.marker, json.dumps(request.describe()) + request.summary())

    def test_copy_never_deletes_or_replaces_and_no_other_store(self):
        self.request('save').receive('42', 'save', self.marker)
        args = dict(provider='other', source_provider='source', source_label='catatan')
        self.assertEqual(self.request('copy', **args).receive('42', 'copy'), 'saved')
        self.assertEqual(self.request('copy', **args).receive('42', 'copy'), 'label_exists')
        self.assertEqual(self.request('update').receive('42', 'update', 'different'), 'updated')
        self.assertEqual(self.request('delete').receive('42', 'delete'), 'deleted')
        self.assertFalse(self.source.values)
        self.assertTrue(list(self.other.values.values()) == [self.marker])
        with self.assertRaisesRegex(EngineError, 'provider_unavailable'):
            self.request('save', provider='absent')
        self.other.capabilities = {'use'}
        with self.assertRaisesRegex(EngineError, 'provider_operation_unavailable'):
            self.request('view', provider='other')
        with self.assertRaisesRegex(EngineError, 'invalid_credential_request'):
            self.request('save', value=self.marker)

    def test_unknown_capabilities_preserve_the_other_side_and_the_real_result(self):
        self.source.for_item = Mock(return_value=self.other)
        for provider, item in [(None, {'save'}), ({'save'}, None)]:
            self.source.capabilities, self.other.capabilities = provider, item
            store, _, use, save = self.stores.for_site('source', 'kind', 'label')
            self.assertEqual((use, save, store.can_read_back), (False, True, False))
            with self.assertRaisesRegex(EngineError, 'provider_operation_unavailable'):
                self.request('view')
        self.source.capabilities = self.other.capabilities = None
        self.assertEqual(self.request('save').receive('42', 'save', self.marker), 'saved')
        self.assertEqual(self.request('view').reveal('42', lambda v: v == self.marker), 'showing')
        self.assertFalse(self.source.values)

    def test_configuration_and_missing_item_are_not_unsupported_operations(self):
        self.source.configured = False
        with self.assertRaisesRegex(EngineError, '^provider_configuration_required$'):
            self.request('view')
        self.source.configured = True
        self.source.for_item = Mock(return_value=None)
        self.source.capabilities = {'save'}
        with self.assertRaisesRegex(EngineError, '^provider_operation_unavailable$'):
            self.request('view')
        self.source.for_item.assert_not_called()
        self.source.capabilities = None
        with self.assertRaisesRegex(EngineError, '^not_found$'):
            self.request('view')
        self.source.for_item.return_value = self.other
        self.other.configured = False
        request = ItemRequest(self.stores, '42', 'task', dict(operation='save', provider='source', kind='kind'))
        self.assertEqual(request.receive('42', 'save', dict(label='label', value=self.marker)),
                         'provider_configuration_required')
        self.assertFalse(self.other.values)

    def test_legacy_backend_reports_only_recognized_failures(self):
        self.source.capabilities = None
        for result in ('provider_configuration_required', 'provider_operation_unavailable', 'not_found', self.marker):
            self.source.perform = Mock(return_value=result)
            self.assertEqual(self.request('view').reveal('42', self.fail),
                             'unconfirmed' if result == self.marker else result)

    def test_site_options_follow_provider_and_selected_item(self):
        d = Destination('42', 'task', 'profile', 'tab', 'doc', 'https://example.org', 'signup', 'password')
        self.source.capabilities = {'use', 'save'}
        self.source.for_item = Mock(return_value=self.other)
        for operation, refused in [('use', 'generate'), ('save', 'stored')]:
            self.other.capabilities = {operation, 'view'}
            _, ref, use, save = self.stores.for_site('source', d.kind, 'catatan')
            self.assertEqual((use, save), (operation == 'use', operation == 'save'))
            self.assertEqual(ref, self.stores.resolve('source', d.kind, 'catatan', operation=operation)[1])
            with self.assertRaisesRegex(EngineError, 'provider_operation_unavailable'):
                self.request('view', kind=d.kind)
            choose = Mock(return_value=True)
            request = Request(d, lambda: d, self.fail, allow_save=save, allow_stored=use,
                              label='catatan', provider='source', choose=choose)
            meta = request.describe()
            self.assertEqual((meta['stored'], meta['save'], meta['generate']), (use, save, save))
            self.assertEqual(request.receive('42', refused), 'invalid_action')
            if not save:
                self.assertEqual(request.receive('42', 'save', self.marker), 'invalid_action')
            accepted = 'stored' if use else 'generate'
            self.assertEqual(request.receive('42', accepted), 'used')
            choose.assert_called_once_with(d, accepted)
        self.other.capabilities = {'view'}
        with self.assertRaisesRegex(EngineError, 'provider_operation_unavailable'):
            self.stores.for_site('source', d.kind, 'catatan')

    def test_form_deadline_is_not_a_user_cancel(self):
        # The form deducts the round trip when calculating its remaining
        # time. Its timeout can reach the server before the next clock tick.
        req = self.request('save', kind='otp')
        self.now += 89.9
        self.assertEqual(req.receive('another', 'expire'), 'inactive')
        self.assertEqual(req.status, 'waiting')
        self.assertEqual(req.receive('42', 'expire'), 'expired')
        self.assertTrue(req.done.is_set())
        self.assertEqual(req.receive('42', 'save', self.marker), 'inactive')
        self.assertEqual(req.receive('42', 'cancel'), 'expired')
        self.assertFalse(self.source.values)

        stopped = self.request('view')
        self.assertEqual(stopped.receive('42', 'cancel'), 'cancelled')
        self.assertEqual(stopped.receive('42', 'expire'), 'cancelled')
        saved = self.request('save')
        self.assertEqual(saved.receive('42', 'save', self.marker), 'saved')
        self.assertEqual(saved.receive('42', 'expire'), 'saved')
        display = self.request('view')
        self.assertEqual(display.reveal('42', lambda value: value == self.marker), 'showing')
        self.assertEqual(display.receive('42', 'expire'), 'expired')
        self.assertEqual(display.receive('42', 'done'), 'inactive')

    def test_cancel_or_expiry_ends_a_pending_read_before_the_provider_replies(self):
        self.assertEqual(self.request('save').receive('42', 'save', self.marker), 'saved')
        read = self.source.perform
        for event, reason in (('cancel', 'cancelled'), ('expire', 'expired'), ('timeout', 'expired')):
            for op in ('view', 'copy'):
                with self.subTest(event=event, op=op):
                    req = (self.request('view') if op == 'view' else
                           self.request('copy', provider='other', source_provider='source', source_label='catatan'))
                    observed = []

                    def delayed(*args, **kwargs):
                        if event == 'timeout':
                            self.now = req.deadline
                        else:
                            req.receive('42', event)
                        observed.append((req.status, req.done.is_set()))
                        return read(*args, **kwargs)

                    display = Mock(return_value=True)
                    with patch.object(self.source, 'perform', delayed):
                        result = req.reveal('42', display) if op == 'view' else req.receive('42', 'copy')
                    self.assertEqual(observed, [(reason, True)])
                    self.assertEqual((result, req.status), (reason, reason))
                    display.assert_not_called()
                    self.assertFalse(self.other.values)

    def test_stop_does_not_hide_a_write_already_sent_to_the_provider(self):
        req = self.request('save')
        save = self.source.perform

        def writing(*args, **kwargs):
            req.receive('42', 'cancel')
            self.now = req.deadline
            return save(*args, **kwargs)

        with patch.object(self.source, 'perform', writing):
            self.assertEqual(req.receive('42', 'save', self.marker), 'saved')
        self.assertEqual((req.status, len(self.source.values)), ('saved', 1))

    def test_timeout_stop_and_failure_return_only_status(self):
        a = self.request('save')
        self.now += 301
        self.assertEqual(a.receive('42','save',self.marker),'inactive')
        self.assertEqual(a.status,'expired')
        self.assertFalse(self.source.values)
        channels = Channels(lambda: {}, None, workspace=self.root)
        channels.stores = self.stores
        def stop(request):
            channels.cancel('other')
            self.assertEqual(request.status, 'waiting')
            channels.cancel('route')
            self.assertEqual(request.receive(request.destination.owner, 'save', self.marker), 'inactive')
            return request.status
        with patch('original_engine.channels.desktop', side_effect=stop):
            result = channels.exchange(dict(self.spec, operation='save'), 'task','route', platform='desktop',
                                       actor='', chat_id='', chat_type='')
        self.assertEqual(result, dict(success=False, operation='save', status='cancelled'))
        self.assertFalse(channels.pending)
        self.source.perform = Mock(side_effect=RuntimeError(self.marker))
        self.assertEqual(self.request('view').reveal('42',self.fail), 'unconfirmed')

    def test_route_has_no_window_no_chrome_no_raw_argument(self):
        ctx = Mock()
        ctx.get_config.return_value = 'independent'
        ctx.state.data_dir = self.root
        ctx.session_surface.return_value = 'desktop'
        provider = ChromeProvider(lambda k:'independent' if k=='execution_mode' else None)
        self.addCleanup(provider.unload)
        register_independent(ctx, provider)
        provider.credential_stores.register('source', self.source)
        execute = ctx.register_tool.call_args.kwargs['handler']
        provider.allocate_independent = Mock(side_effect=AssertionError)
        spec = dict(self.spec, operation='save')
        args = dict(action='credential', credential=spec)
        config = {'browser':{'cloud_provider': NAME}}
        self.assertIsNone(provider.prepare_call(TOOL,args,'t','s',config=config))
        self.assertIsNone(provider.prepare_call(TOOL,dict(action='live_browser'),'t','s',config=config))
        self.assertIsNotNone(action_error(dict(action='live_browser',target='manual')))
        self.assertIsNotNone(action_error(dict(action='monitor')))
        self.assertIsNotNone(action_error(dict(args, value=self.marker)))
        def present(request):
            return request.receive(request.destination.owner, 'save', self.marker)
        env = {'HERMES_SESSION_ID':'s','HERMES_SESSION_PLATFORM':'desktop'}
        with patch('gateway.session_context.get_session_env', side_effect=env.get), \
             patch('original_engine.channels.desktop', side_effect=present):
            result = json.loads(execute(args, task_id='t', session_id='s'))
            self.assertEqual(result, dict(success=True, operation='save', status='saved'))
            self.assertFalse(json.loads(execute(args,task_id='t',session_id='else'))['success'])
        self.assertFalse(provider.owners or provider.sessions or provider.profile_choices)
        provider.allocate_independent.assert_not_called()

    def test_view_only_after_claim_no_cache_and_only_once(self):
        self.request('save').receive('42', 'save', self.marker)
        req = self.request('view')
        with LocalForm(req) as form:
            def post(ticket, action):
                c = http.client.HTTPConnection(form.host, timeout=2)
                try:
                    c.request('POST','/input',json.dumps(dict(action=action)),
                              {'Content-Type':'application/json','Origin':form.origin,'X-Private-Request':ticket})
                    r=c.getresponse()
                    self.assertEqual(r.getheader('Cache-Control'),'no-store')
                    return r.status, r.read().decode()
                finally:
                    c.close()
            ticket = form.launch(lambda origin, code: code)
            self.assertEqual(post(ticket,'view')[0],403)
            _, raw = post(ticket,'describe')
            self.assertNotIn(self.marker, raw)
            access = json.loads(raw)['access']
            self.assertEqual(post(ticket,'view')[0],403)
            self.assertTrue(json.loads(post(access,'view')[1])['display'] == self.marker)
            self.assertNotIn(self.marker, post(access,'view')[1])
            self.assertEqual(post(access,'done'),(200,'viewed'))
            self.assertEqual(req.status,'viewed')

    def test_private_wording_uses_the_operation_and_type_not_an_item_or_account(self):
        for op, kind, title in [('save','api_key','Simpan API key'), ('view','password','Lihat sandi'),
                                ('save','totp_secret','Simpan secret 2FA'), ('save','otp','Simpan kode sekali pakai'),
                                ('update','kunci arsip','Perbarui kunci arsip')]:
            self.assertEqual(self.request(op, kind=kind, label=self.marker).describe()['title'],title)
        dest = Destination('42','task','profile','tab','doc','https://example.org','login','password')
        request = Request(dest,lambda:dest,lambda *_: False,account=self.marker)
        self.assertEqual(request.describe()['title'],'Masuk')

    def test_telegram_inline_has_no_monitor_and_cannot_reuse_query(self):
        tickets = Launches('123456', clock=lambda:self.now)
        owner = self.request('save')
        tickets.add(self.request('view','other'))
        a = tickets.add(owner)
        tickets.add(self.request('view'))
        with patch('original_engine.telegram_private.verify',return_value=('42','query',self.now)):
            choices = tickets.claim('signed',button='inline')
            self.assertEqual(len(choices['choices']),2)
            token = tickets.claim('signed',button=a)['access']
            self.assertIs(tickets.request(token),owner)
            with self.assertRaises(ValueError):
                tickets.claim('signed',button='inline')
        self.assertEqual(owner.receive('42','stop'),'inactive')
        self.assertNotIn('Pantau tab',MINI_PAGE)
        tickets.drop(a)
        self.assertIsNone(tickets.request(token))

    def test_dm_button_retires_only_its_message_after_session_revocation(self):
        app = object.__new__(MiniApp)
        app.launches = Launches('123456', clock=lambda:self.now)
        app.bot, app.origin = 'test_bot', 'https://example.org'
        ctx, application, loop = Mock(), Mock(), Mock()
        ctx.post_message.return_value = Mock(ok=True, message_id=77)
        bot = application.bot
        bot.id, bot.username = 123456, app.bot
        buttons = TelegramButtons(ctx)
        buttons.binding = application, loop
        other = app.launches.add(self.request('view'))
        owner = self.request('save')
        observed = []

        def edit(**kw):
            observed.append((kw, set(app.launches.pending)))
            if kw['reply_markup'] is not None:
                owner.receive('42','cancel')
            else:
                raise ConnectionError('offline')

        bot.edit_message_reply_markup.side_effect = edit
        with patch('original_engine.telegram_private.asyncio.run_coroutine_threadsafe'):
            self.assertEqual(app.present(owner, buttons), 'cancelled')
        self.assertEqual(len(observed), 2)
        self.assertEqual(len(observed[0][1]), 2)
        self.assertEqual(observed[0][0]['reply_markup'].inline_keyboard[0][0].text, 'Simpan arsip tertentu')
        self.assertNotIn(self.spec['label'], ctx.post_message.call_args.args[0])
        self.assertEqual(observed[0][0]['reply_markup'].inline_keyboard[0][0].web_app.url, app.origin + '/private')
        self.assertEqual(observed[1], (dict(chat_id=42, message_id=77, reply_markup=None), {other}))
        ctx.post_message.assert_called_once()

    def test_hidden_terminal_only_exposes_view_on_the_tty(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        self.request('save').receive('42', 'save', self.marker)
        with ThreadPoolExecutor(1) as pool:
            req = self.request('view')
            try:
                future = pool.submit(terminal, req, fd=slave)
                self.assertTrue(select.select([master],[],[],2)[0])
                self.assertIn(b'VIEW', os.read(master,2048))
                os.write(master,b'VIEW\n')
                seen = b''
                while b'Enter: close' not in seen and select.select([master],[],[],2)[0]:
                    seen += os.read(master,2048)
                self.assertTrue(self.marker.encode() in seen)
                os.write(master,b'\n')
                self.assertTrue(select.select([master],[],[],2)[0])
                self.assertIn(b'\x1b[?1049l',os.read(master,2048))
                self.assertEqual(future.result(2),'viewed')
            finally:
                req.receive('42','cancel')
                if select.select([master],[],[],0.1)[0]:
                    os.read(master,2048)
