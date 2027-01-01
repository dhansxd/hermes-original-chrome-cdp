import base64
import json
import secrets
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from contextlib import ExitStack, contextmanager
from unittest.mock import Mock, patch
from urllib.parse import urlencode

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.channels import Channels
from original_engine.harness import EngineError
from original_engine.private import Destination, Request
from original_engine.vault import Vault, Keychain
from original_engine.telegram_private import Launches, verify


class PrivateIdentity(unittest.TestCase):
    def setUp(self):
        self.workspace = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.d = Destination(
            '42', 'task', 'profile', 'target', 'doc', 'https://example.com', 'document', 'passphrase'
        )
        self.r = Request(self.d, lambda: self.d, lambda *_: True)
        self.now = 1000
        self.launches = Launches('123456', clock=lambda: self.now)
        self.start = self.launches.add(self.r)
        self.signer = Ed25519PrivateKey.generate()
        self.public = self.signer.public_key().public_bytes_raw()

    def launch(self, owner=42, *, inline=False, **extras):
        fields = {
            'user': json.dumps({'id': owner}),
            'auth_date': str(self.now),
            'start_param': self.start,
            'query_id': 'test-query',
            **extras,
        }
        if inline:
            fields.pop('start_param')
        message = '123456:WebAppData\n' + '\n'.join(f'{k}={v}' for k, v in sorted(fields.items()))
        sig = self.signer.sign(message.encode())
        return urlencode(
            dict(fields, signature=base64.urlsafe_b64encode(sig).decode().rstrip('='), hash='unused')
        )

    def test_signed_launch_binding_forwarded_link_and_replay(self):
        raw = self.launch()
        self.assertEqual(
            verify(raw, '123456', self.now, public_key=self.public), ('42', self.start, self.now)
        )
        with patch(
            'original_engine.telegram_private.verify',
            side_effect=lambda s, b, n: verify(s, b, n, public_key=self.public),
        ):
            with self.assertRaises(ValueError):
                self.launches.claim(self.launch(43))
            reply = self.launches.claim(raw)
            self.assertIs(self.launches.request(reply['access']), self.r)
            self.assertIsNone(self.launches.request(self.start))
            with self.assertRaises(ValueError):
                self.launches.claim(raw)
            self.launches.drop(self.start)
            self.assertIsNone(self.launches.request(reply['access']))
            self.assertEqual(self.r.status, 'cancelled')

    def test_inline_choice_stays_bound_to_the_original_offer(self):
        second = self.launches.add(Request(self.d, lambda: self.d, lambda *_: True))
        raw = self.launch(inline=True)
        with patch('original_engine.telegram_private.verify',
                   side_effect=lambda s, b, n, **kw: verify(s, b, n, public_key=self.public, **kw)):
            choices = self.launches.claim(raw, button='inline')['choices']
            self.assertEqual({c['id'] for c in choices}, {self.start, second})
            self.launches.drop(second)
            replacement = self.launches.add(Request(self.d, lambda: self.d, lambda *_: True))
            with self.assertRaises(ValueError):
                self.launches.claim(raw, button=replacement)
            with self.assertRaises(ValueError):
                self.launches.claim(raw, button=second)
            remaining = self.launches.claim(raw, button='inline')['choices']
            self.assertEqual([c['id'] for c in remaining], [self.start])
            first = self.launches.claim(raw, button=self.start)
            self.assertIs(self.launches.request(first['access']), self.r)
            fresh = self.launch(inline=True, query_id='new-query')
            other = self.launches.claim(fresh, button='inline')
            self.assertIs(self.launches.request(other['access']), self.launches.pending[replacement].request)

    def test_choice_deadlines_follow_both_the_request_and_the_signed_launch(self):
        self.r._clock = lambda: self.r.deadline - 2
        second = self.launches.add(Request(self.d, lambda: self.d, lambda *_: True))
        raw = self.launch(inline=True)
        self.now += 85
        with patch('original_engine.telegram_private.verify',
                   side_effect=lambda s, b, n, **kw: verify(s, b, n, public_key=self.public, **kw)):
            choices = self.launches.claim(raw, button='inline')['choices']
            self.assertEqual({c['id']: c['remaining_ms'] for c in choices}, {self.start: 2000, second: 5000})
            self.now += 6
            with self.assertRaises(ValueError):
                self.launches.claim(raw, button=second)
            self.assertEqual(self.launches.pending[second].request.status, 'waiting')

    def test_inline_two_choices_racing_grant_only_one_session(self):
        second = self.launches.add(Request(self.d, lambda: self.d, lambda *_: True))
        raw = self.launch(inline=True)
        with patch('original_engine.telegram_private.verify',
                   side_effect=lambda s, b, n, **kw: verify(s, b, n, public_key=self.public, **kw)):
            self.assertEqual(len(self.launches.claim(raw, button='inline')['choices']), 2)
            entered, release = threading.Event(), threading.Event()
            describe = self.r.describe

            def delayed():
                entered.set()
                if not release.wait(4):
                    raise TimeoutError
                return describe()

            with patch.object(self.r, 'describe', delayed), ThreadPoolExecutor(2) as pool:
                first = pool.submit(self.launches.claim, raw, button=self.start)
                try:
                    self.assertTrue(entered.wait(2))
                    winner = pool.submit(self.launches.claim, raw, button=second).result(timeout=2)
                finally:
                    release.set()
                with self.assertRaises(ValueError):
                    first.result(timeout=2)
            self.assertIs(self.launches.request(winner['access']), self.launches.pending[second].request)
            self.assertIsNone(self.launches.pending[self.start].session)

    def test_empty_inline_launch_cannot_claim_a_later_request(self):
        raw = self.launch(inline=True)
        self.launches.drop(self.start)
        with patch('original_engine.telegram_private.verify',
                   side_effect=lambda s, b, n, **kw: verify(s, b, n, public_key=self.public, **kw)):
            with self.assertRaises(ValueError):
                self.launches.claim(raw, button='inline')
            request = Request(self.d, lambda: self.d, lambda *_: True)
            self.launches.add(request)
            with self.assertRaises(ValueError):
                self.launches.claim(raw, button='inline')
            self.assertEqual(request.status, 'waiting')

    def test_pending_claim_rechecks_time_after_verification(self):
        for elapsed in (91, -6, 90, -5):
            with self.subTest(elapsed=elapsed):
                self.now = 1000
                request = Request(self.d, lambda: self.d, lambda *_: True)
                self.start = self.launches.add(request)
                raw = self.launch()

                def completed(data, bot, now):
                    identity = verify(data, bot, now, public_key=self.public)
                    self.now += elapsed
                    return identity

                with patch('original_engine.telegram_private.verify', side_effect=completed):
                    if elapsed in (90, -5):
                        reply = self.launches.claim(raw)
                        self.assertIs(self.launches.request(reply['access']), request)
                    else:
                        with self.assertRaises(ValueError):
                            self.launches.claim(raw)
                        self.assertIsNone(self.launches.pending[self.start].session)
                self.assertEqual(request.status, 'waiting')

    def test_request_retired_while_building_launch_response(self):
        for event in ('cancel', 'expire'):
            with self.subTest(event=event):
                request = Request(self.d, lambda: self.d, lambda *_: True)
                self.start = self.launches.add(request)
                describe = request.describe

                def closing():
                    details = describe()
                    if event == 'expire':
                        request._clock = lambda: request.deadline
                    else:
                        request.receive('42', 'cancel')
                    return details

                with (
                    patch('original_engine.telegram_private.verify',
                          side_effect=lambda s, b, n: verify(s, b, n, public_key=self.public)),
                    patch.object(request, 'describe', closing),
                    self.assertRaises(ValueError),
                ):
                    self.launches.claim(self.launch())
                self.assertIsNone(self.launches.pending[self.start].session)

    def test_retirement_or_competing_claim_during_description(self):
        for event in ('drop', 'other_view'):
            with self.subTest(event=event):
                request = Request(self.d, lambda: self.d, lambda *_: True)
                self.start = self.launches.add(request)
                started, release = threading.Event(), threading.Event()
                describe = request.describe

                def delayed():
                    if not started.is_set():
                        started.set()
                        if not release.wait(4):
                            raise TimeoutError
                    return describe()

                with (
                    patch('original_engine.telegram_private.verify',
                          side_effect=lambda s, b, n: verify(s, b, n, public_key=self.public)),
                    patch.object(request, 'describe', delayed),
                    ThreadPoolExecutor(2) as pool,
                ):
                    first = pool.submit(self.launches.claim, self.launch())
                    try:
                        self.assertTrue(started.wait(2))
                        if event == 'drop':
                            pool.submit(self.launches.drop, self.start).result(timeout=2)
                            self.assertEqual(request.status, 'cancelled')
                        else:
                            second = pool.submit(self.launches.claim, self.launch()).result(timeout=2)
                    finally:
                        release.set()
                    with self.assertRaises(ValueError):
                        first.result(timeout=2)
                    if event == 'other_view':
                        self.assertIs(self.launches.request(second['access']), request)

    def test_signature_checks_fail_closed(self):
        raw = self.launch()
        for value, bot, now in [
            (raw, '654321', self.now),
            (raw, '123456', self.now + 91),
            (raw.replace('test-query', 'different'), '123456', self.now),
            (raw + '&auth_date=1', '123456', self.now),
            (raw, '123456', self.now - 10),
        ]:
            with self.assertRaises(ValueError):
                verify(value, bot, now, public_key=self.public)
        # Synthetic test inputs cannot be used against the production key.
        with self.assertRaises(ValueError):
            verify(raw, '123456', self.now)

    def test_channel_close_is_final_before_cancellation_callbacks(self):
        # Simulate an already-admitted host call getting to registration during teardown.
        replay = Mock()

        def racing(*_):
            with self.assertRaisesRegex(EngineError, 'channel_offline'):
                self.launches.add(replay)

        self.r.receive = Mock(side_effect=racing)
        self.launches.close()
        self.launches.close()
        self.r.receive.assert_called_once_with(self.d.owner, 'cancel')
        self.assertFalse(self.launches.pending)

    def test_admitted_request_cannot_post_to_a_retired_surface(self):
        from original_engine.telegram_private import MiniApp

        surface = object.__new__(MiniApp)
        surface.bot = 'test_bot'
        surface.launches = self.launches
        self.launches.close()
        post = Mock(return_value=Mock(ok=False))
        request = Request(self.d, lambda: self.d, lambda *_: True)
        self.assertEqual(surface.present(request, post), 'channel_offline')
        post.assert_not_called()
        self.assertTrue(request.done.is_set())
        self.assertFalse(self.launches.pending)

    def test_unconfigured_or_not_owner_never_posts(self):
        send = Mock()
        args = dict(platform='telegram', actor='42', chat_id='42', chat_type='dm')
        with self.assertRaisesRegex(EngineError, 'channel_offline'):
            Channels(lambda: {}, send).run(None, {}, **args)
        with self.assertRaisesRegex(EngineError, 'owner_dm_required'):
            Channels(lambda: {'owner_id': '99'}, send).run(None, {}, **args)
        with self.assertRaisesRegex(EngineError, 'owner_dm_required'):
            Channels(lambda: {'owner_id': '42'}, send).run(None, {}, **dict(args, chat_type='group'))
        with self.assertRaisesRegex(EngineError, 'owner_dm_required'):
            Channels(lambda: {'bot_id': '1'}, send).principal(**dict(args, actor='None', chat_id='None'))
        send.assert_not_called()

    def test_workspace_origin_account_profile_and_device_bound_reference(self):
        backend = Mock()
        vault = Vault(self.workspace, backend)
        first = vault.reference(self.d, 'local', 'document')
        for d in [
            replace(self.d, origin='https://other.example'),
            replace(self.d, profile='other'),
            replace(self.d, context='other-account'),
            replace(self.d, owner='other'),
        ]:
            self.assertNotEqual(first, vault.reference(d, 'local', 'document'))
        self.assertNotEqual(first, vault.reference(self.d, 'remote', 'document'))
        self.assertNotEqual(
            first, Vault(self.workspace / 'other', backend).reference(self.d, 'local', 'document')
        )
        self.assertEqual(first, vault.reference(replace(self.d, task='new-task'), 'local', 'document'))
        with self.assertRaises(ValueError):
            vault.reference(replace(self.d, kind='otp'), 'local', 'otp')
        marker = secrets.token_urlsafe(18)
        backend.perform.side_effect = ['saved', 'label_exists', 'locked', 'updated', 'deleted']
        self.assertEqual(vault.save(first, marker), 'saved')
        self.assertEqual(vault.save(first, marker), 'label_exists')
        self.assertEqual(vault.apply(first, Mock()), 'locked')
        self.assertEqual(vault.save(first, marker, replace=True), 'updated')
        self.assertEqual(vault.remove(first), 'deleted')
        self.assertNotIn(marker, repr(first))
        self.assertEqual(
            [x.args[0] for x in backend.perform.call_args_list], ['add', 'add', 'apply', 'update', 'delete']
        )

    def test_foreign_or_malformed_reference_never_reaches_backend(self):
        backend = Mock()
        vault = Vault(self.workspace, backend)
        first = vault.reference(self.d, 'local', 'label')
        foreign = Vault(self.workspace / 'elsewhere', backend).reference(self.d, 'local', 'label')
        for ref in (
            foreign,
            replace(first, item='0' * 64),
            replace(first, service=first.service + '\0suffix'),
            replace(first, item='*'),
            replace(first, scope=''),
            replace(first, item=1234),
            None,
        ):
            self.assertEqual(vault.apply(ref, Mock()), 'invalid_reference')
            self.assertEqual(vault.save(ref, 'test'), 'invalid_reference')
            self.assertEqual(vault.save(ref, 'test', replace=True), 'invalid_reference')
            self.assertEqual(vault.remove(ref), 'invalid_reference')
        self.assertEqual(vault.save(first, 'test', replace='false'), 'invalid_action')
        backend.perform.assert_not_called()

    def test_backend_diagnostics_or_late_callbacks_never_delivered(self):
        marker = secrets.token_urlsafe(18)
        backend = Mock()
        vault = Vault(self.workspace, backend)
        ref = vault.reference(self.d, 'local', 'label')
        sink = Mock(return_value=True)
        backend.perform.side_effect = [marker, RuntimeError(marker), {'message': marker}, 'used']
        self.assertEqual(vault.save(ref, marker), 'unconfirmed')
        self.assertEqual(vault.apply(ref, sink), 'unconfirmed')
        self.assertEqual(vault.remove(ref), 'unconfirmed')
        self.assertEqual(vault.apply(ref, sink), 'unconfirmed')
        self.assertFalse(backend.perform.call_args.kwargs['consume'](marker))
        sink.assert_not_called()

        def deliver(*args, consume):
            self.assertTrue(consume(marker))
            self.assertFalse(consume(marker))
            return 'used'

        backend.perform.side_effect = deliver
        self.assertEqual(vault.apply(ref, sink), 'used')
        sink.assert_called_once_with(marker)

    def test_unavailable_backend_does_not_disable_use_once(self):
        with patch('original_engine.vault.Keychain', side_effect=OSError('unavailable')):
            vault = Vault(self.workspace)
        ref = vault.reference(self.d, 'local', 'label')
        self.assertEqual(vault.save(ref, 'test'), 'keychain_unavailable')
        self.assertEqual(vault.apply(ref, Mock()), 'keychain_unavailable')
        self.assertEqual(vault.remove(ref), 'keychain_unavailable')

    def test_missing_or_locked_keychain_never_falls_back_to_a_search(self):
        backend = object.__new__(Keychain)
        backend.sec, backend.cf = Mock(), Mock()
        vault = Vault(self.workspace, backend)
        ref = vault.reference(self.d, 'local', 'test')
        with patch.object(backend, '_query', side_effect=AssertionError('unexpected query')) as query:
            backend.sec.SecKeychainCopyDefault.return_value = 0  # missing handle
            self.assertEqual(vault.apply(ref, Mock()), 'keychain_unavailable')
            backend.sec.SecKeychainGetStatus.assert_not_called()
            with patch.object(backend, '_destination', return_value=1):
                backend.sec.SecKeychainGetStatus.return_value = -50
                self.assertEqual(vault.save(ref, 'marker'), 'keychain_unavailable')
                backend.sec.SecKeychainGetStatus.return_value = 0  # zero status = locked
                for op in ('apply', 'add', 'update', 'delete'):
                    self.assertEqual(backend.perform(op, ref), 'locked')
            query.assert_not_called()

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS only')
    def test_security_framework_query_construction_without_calling_users_store(self):
        import ctypes as c

        backend = Keychain()
        ref = Vault(self.workspace, backend).reference(self.d, 'local', 'test')
        get = backend.cf.CFDictionaryGetValue
        get.argtypes = [c.c_void_p, c.c_void_p]
        get.restype = c.c_void_p
        equal = backend.cf.CFEqual
        equal.argtypes = [c.c_void_p, c.c_void_p]
        equal.restype = c.c_ubyte
        symbol = backend._symbol
        count = backend.cf.CFArrayGetCount
        count.argtypes = [c.c_void_p]
        count.restype = c.c_long
        at = backend.cf.CFArrayGetValueAtIndex
        at.argtypes = [c.c_void_p, c.c_long]
        at.restype = c.c_void_p
        marker = symbol('kCFBooleanTrue')  # opaque CF marker; never dispatched to Security
        for op in ('add', 'apply', 'update', 'delete'):
            with ExitStack() as stack:
                with self.assertRaises(RuntimeError):
                    backend._query(stack, ref, op, 'test', destination=None)
                query, attrs = backend._query(stack, ref, op, 'test', destination=marker)
                self.assertTrue(query)
                target = get(query, symbol('kSecUseKeychain'))
                scope = get(query, symbol('kSecMatchSearchList'))
                if op == 'add':
                    self.assertEqual(target, marker)
                    self.assertIsNone(scope)
                else:
                    self.assertIsNone(target)
                    self.assertTrue(scope)
                    self.assertEqual(count(scope), 1)
                    self.assertEqual(at(scope, 0), marker)
                self.assertEqual(bool(attrs), op == 'update')
                self.assertEqual(get(query, symbol('kSecClass')), symbol('kSecClassGenericPassword'))
                self.assertEqual(get(query, symbol('kSecAttrSynchronizable')), symbol('kCFBooleanFalse'))
                for name, value in [('kSecAttrAccount', ref.item), ('kSecAttrService', ref.service)]:
                    expected = backend.cf.CFStringCreateWithCString(None, value.encode(), 0x08000100)
                    self.assertTrue(expected)
                    stack.callback(backend.cf.CFRelease, expected)
                    actual = get(query, symbol(name))
                    self.assertTrue(actual)
                    self.assertTrue(equal(actual, expected))
                if op != 'add':
                    self.assertEqual(
                        get(query, symbol('kSecUseAuthenticationUI')), symbol('kSecUseAuthenticationUIFail')
                    )
                if op == 'update':
                    self.assertTrue(get(attrs, symbol('kSecValueData')))
                    self.assertFalse(get(attrs, symbol('kSecAttrService')))
                    self.assertFalse(get(attrs, symbol('kSecAttrAccount')))
                self.assertEqual(bool(get(query, symbol('kSecValueData'))), op == 'add')
                self.assertEqual(bool(get(query, symbol('kSecReturnData'))), op == 'apply')

    def test_https_provider_can_forward_to_its_own_loopback_port_only(self):
        import http.client
        import socket
        from original_engine.telegram_private import MiniApp

        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        config = dict(bot_id='123456', bot_username='test_bot', origin='https://example.org',
                      listen='127.0.0.1', listen_port=port, tls_termination='proxy')
        for invalid in [dict(listen='192.168.1.2'), dict(origin='http://example.org'), dict(tls_termination='')]:
            with self.assertRaisesRegex(ValueError, 'invalid_private_endpoint'):
                MiniApp({**config, **invalid})
        app = MiniApp(config)
        self.addCleanup(app.close)
        for host, status in [('example.org', 200), ('127.0.0.1', 404)]:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
            try:
                conn.request('GET', '/private', headers={'Host': host})
                reply = conn.getresponse()
                self.assertEqual(reply.status, status)
                self.assertEqual(reply.getheader('Cache-Control'), 'no-store')
                reply.read()
            finally:
                conn.close()

    @contextmanager
    def _https_transport(self):
        import http.client
        import socket
        import ssl
        from private_chrome import local_tls
        from original_engine.telegram_private import MiniApp

        pem = self.workspace / 'tls.pem'
        with local_tls(export=pem), socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        origin = f'https://127.0.0.1:{port}'
        app = MiniApp(
            dict(
                bot_id='123456',
                bot_username='test_bot',
                origin=origin,
                listen='127.0.0.1',
                certificate=str(pem),
                private_key=str(pem),
            )
        )
        self.addCleanup(app.close)
        app.launches = self.launches
        tls = ssl.create_default_context(cafile=str(pem))

        def call(token, action, site=origin, value=None, *, access=None):
            conn = http.client.HTTPSConnection('127.0.0.1', port, context=tls, timeout=3)
            try:
                body = dict(action=action)
                if value:
                    body.update(value=value)
                if access is not None:
                    body['access'] = access
                conn.request(
                    'POST',
                    '/input',
                    json.dumps(body),
                    {'X-Private-Request': token, 'Content-Type': 'application/json', 'Origin': site},
                )
                response = conn.getresponse()
                self.assertIn('no-store', response.getheader('Cache-Control'))
                return response.status, response.read().decode()
            finally:
                conn.close()

        with patch(
            'original_engine.telegram_private.verify',
            side_effect=lambda s, b, n, **kw: verify(s, b, n, public_key=self.public, **kw),
        ):
            yield app, call

    def test_private_body_launch_and_session(self):
        with self._https_transport() as (app, call):
            raw = self.launch(inline=True, query_id='private-body')
            self.assertEqual(call('body', 'describe', value=app.inline, access=raw + '&bad=1'), (403, ''))
            self.assertEqual(call(raw, 'describe', value=app.inline, access=raw), (403, ''))
            self.assertEqual(call('body', 'describe', value=app.inline), (403, ''))
            code, reply = call('body', 'describe', value=app.inline, access=raw)
            self.assertEqual(code, 200)
            grant = json.loads(reply)['access']
            self.assertEqual(call('body', 'describe', value=app.inline, access=raw), (403, ''))
            self.assertEqual(call('body', 'status', access=grant), (200, 'waiting'))
            self.assertEqual(call('body', 'cancel', access=grant), (200, 'cancelled'))
            self.launches.drop(self.start)
            self.assertEqual(call('body', 'status', access=grant), (403, ''))

    def _app_endpoints(self):
        from http.client import HTTPSConnection
        import socket
        import ssl
        from private_chrome import local_tls

        pem = self.workspace / 'apps.pem'
        with local_tls(export=pem):
            tls = ssl.create_default_context(cafile=str(pem))

        def settings():
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            return dict(bot_id='123456', bot_username='test_bot', listen='127.0.0.1',
                        origin=f'https://127.0.0.1:{port}', certificate=str(pem), private_key=str(pem))

        def http(app, path, body=None):
            conn = HTTPSConnection(app.host, context=tls, timeout=3)
            try:
                if body is None:
                    conn.request('GET', path)
                else:
                    conn.request('POST', path, json.dumps(body), {
                        'Content-Type': 'application/json', 'Origin': app.origin,
                        'X-Private-Request': 'body'})
                response = conn.getresponse()
                self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                return response.status, response.read().decode()
            finally:
                conn.close()

        return settings, http

    def test_signed_start_binds_app_and_request_before_first_claim(self):
        import asyncio
        import time
        from unittest.mock import AsyncMock
        from urllib.parse import parse_qs, urlsplit
        from original_engine.telegram_private import TelegramButtons

        settings, http = self._app_endpoints()

        def exercise(loop):
            ctx, application = Mock(), Mock()
            ctx.post_message.return_value = Mock(ok=True, message_id=77)
            bot = application.bot
            bot.id, bot.username = 123456, 'test_bot'
            bot.edit_message_reply_markup = AsyncMock(return_value=True)
            buttons = TelegramButtons(ctx)
            buttons.binding = application, loop
            channels = Channels(lambda: None, buttons, workspace=self.workspace)
            self.addCleanup(channels.close)
            app = channels._telegram(dict(settings(), signed_start=True))

            def last_button():
                return bot.edit_message_reply_markup.call_args.kwargs['reply_markup'].inline_keyboard[0][0]

            def announce(request):
                start, _ = app.announce(request, buttons)
                button = last_button()
                self.assertIsNone(button.web_app)
                self.assertTrue(button.url.startswith('https://t.me/test_bot?startapp='))
                self.assertNotIn(start, button.url)
                ref, = parse_qs(urlsplit(button.url).query)['startapp']
                status, html = http(app, '/private?tgWebAppStartParam=' + ref)
                self.assertEqual(status, 200)
                self.assertIn(app.inline + '/' + ref, html)
                return ref

            first = announce(self.r)
            second = announce(Request(self.d, lambda: self.d, lambda *_: True))
            channels.live(None, settings(), platform='telegram', actor='42', chat_id='42', chat_type='dm')
            live = channels._live
            live_id = urlsplit(last_button().web_app.url).path.split('/')[-1]

            def private_open(raw, ref=first):
                return http(app, '/input', dict(action='describe', access=raw, value=app.inline+'/'+ref))

            def live_open(raw):
                return http(live, '/live/signal', dict(action='open', value=dict(data=raw, button=live_id)))

            def validate(raw, bot, now, **kw):
                return verify(raw, bot, now, public_key=self.public, **kw)

            self.now = int(time.time())
            signed = self.launch(start_param=first)
            inline = self.launch(inline=True)
            denied = (403, '')
            with (patch('original_engine.telegram_private.verify', side_effect=validate),
                  patch('original_engine.live_telegram.verify', side_effect=validate),
                  patch.object(live, 'offer', return_value={}) as offer):
                # Both destinations and both DM selectors are known before any claim.
                self.assertEqual(live_open(signed), denied)
                self.assertEqual(private_open(inline), denied)
                self.assertEqual(private_open(first), denied)
                self.assertEqual(private_open(signed, second), denied)
                self.assertEqual(private_open(self.launch(43, start_param=first)), denied)
                self.assertEqual(private_open(self.launch(start_param=first, auth_date=str(self.now-91))), denied)
                self.assertEqual(private_open(signed.replace(first, second), second), denied)
                status, body = private_open(signed)
                self.assertEqual(status, 200)
                grant = json.loads(body)['access']
                self.assertNotIn(first, grant)
                self.assertIs(app.launches.request(grant), self.r)
                self.assertEqual(private_open(signed), denied)
                self.assertEqual(live_open(signed), denied)
                self.assertEqual(live_open(inline)[0], 200)
                self.assertEqual(live_open(inline), denied)
                offer.assert_awaited_once()
                self.assertEqual(http(app, '/input', dict(action='cancel', access=grant)), (200, 'cancelled'))
                self.assertEqual(private_open(signed), denied)
                self.assertEqual(private_open(self.launch(start_param=second), second)[0], 200)

        async def run():
            await asyncio.to_thread(exercise, asyncio.get_running_loop())

        asyncio.run(run())

    def test_same_bot_different_apps_and_private_error(self):
        """Two HTTPS listeners with a synthetic Telegram issuer, delivery, site and offer."""
        import asyncio
        import time
        from urllib.parse import urlsplit
        from original_engine.telegram_private import TelegramButtons

        settings, http = self._app_endpoints()

        def exercise(loop):
            buttons = TelegramButtons(Mock())
            buttons.binding = Mock(), loop
            buttons.web_app = Mock(return_value=True)
            channels = Channels(lambda: None, buttons, workspace=self.workspace)
            self.addCleanup(channels.close)
            app = channels._telegram(settings())
            marker = secrets.token_urlsafe(25)
            request = Request(self.d, lambda: self.d, Mock(side_effect=RuntimeError(marker)))
            start, _ = app.announce(request, buttons)
            path = urlsplit(buttons.web_app.call_args.args[-1]).path
            self.assertNotIn(start, path)
            private_id = path.split('/')[-1]
            self.assertTrue(app.inline + '/' + private_id in http(app, path)[1])
            channels.live(None, settings(), platform='telegram', actor='42', chat_id='42', chat_type='dm')
            live = channels._live
            path = urlsplit(buttons.web_app.call_args.args[-1]).path
            live_id = path.split('/')[-1]
            self.assertTrue(live_id in http(live, path)[1])
            self.assertNotEqual(private_id, live_id)

            def private_open(raw, button=private_id):
                return http(app, '/input', dict(action='describe', access=raw, value=app.inline+'/'+button))

            def live_open(raw, button=live_id):
                return http(live, '/live/signal', dict(action='open', value=dict(data=raw, button=button)))

            def validate(raw, bot, now, **kw):
                return verify(raw, bot, now, public_key=self.public, **kw)

            self.now = int(time.time())
            first = self.launch(inline=True, query_id='private')
            second = self.launch(inline=True, query_id='live')
            denied = (403, '')
            with (patch('original_engine.telegram_private.verify', side_effect=validate),
                  patch('original_engine.live_telegram.verify', side_effect=validate),
                  patch.object(live, 'offer', return_value={}) as offer):
                # Wrong or missing DM selector before either side claims a session.
                self.assertEqual(private_open(second, live_id), denied)
                self.assertEqual(live_open(first, private_id), denied)
                self.assertEqual(private_open(second, ''), denied)
                self.assertEqual(live_open(first, ''), denied)
                self.assertEqual(private_open(self.launch(43, inline=True)), denied)
                self.assertEqual(live_open(self.launch(43, inline=True)), denied)
                expired = self.launch(inline=True, auth_date=str(self.now-91))
                self.assertEqual(private_open(expired), denied)
                self.assertEqual(live_open(expired), denied)
                self.assertEqual(live_open(second)[0], 200)
                self.assertEqual(private_open(second), denied)
                status, reply = private_open(first)
                self.assertEqual(status, 200)
                self.assertEqual(live_open(first), denied)
                self.assertEqual(live_open(second), denied)
                grant = json.loads(reply)['access']
                self.assertEqual(live_open(grant), denied)
                offer.assert_awaited_once()
                status, result = http(app, '/input', dict(action='use', value=marker, access=grant))
                self.assertEqual((status, result), (200, 'unconfirmed'))
                self.assertNotIn(marker, repr(request))
                app.launches.drop(start)
                app.announce(self.r, buttons)
                self.assertEqual(private_open(first), denied)
                self.assertEqual(http(app, '/input', dict(action='status', access=grant)), denied)
                self.assertEqual(private_open(self.launch(inline=True, query_id='later')), denied)

        async def run():
            await asyncio.to_thread(exercise, asyncio.get_running_loop())

        asyncio.run(run())

    def test_private_https_transport_cancel_replay_and_forwarding(self):
        with self._https_transport() as (app, call):
            for action in ('cancel', 'use'):
                self.r = Request(self.d, lambda: self.d, lambda *_: True)
                self.start = self.launches.add(self.r)
                raw = self.launch(inline=True, query_id=action)
                self.assertEqual(call(raw, 'describe', 'https://other.example', app.inline)[0], 403)
                self.assertEqual(call(self.launch(43, inline=True), 'describe', value=app.inline)[0], 403)
                self.assertEqual(call(self.launch(), 'describe', value=app.inline)[0], 403)
                self.assertEqual(call(raw, 'describe')[0], 403)
                self.assertEqual(call(raw, 'describe', value='inline')[0], 403)
                code, reply = call(raw, 'describe', value=app.inline)
                self.assertEqual(code, 200)
                selected = json.loads(reply)
                if 'choices' in selected:
                    self.assertIn(self.start, {i['id'] for i in selected['choices']})
                    selected = json.loads(call(raw, 'describe', value=self.start)[1])
                access = selected['access']
                self.assertEqual(call(raw, 'describe', value=app.inline)[0], 403)
                marker = secrets.token_urlsafe(23)
                self.assertEqual(
                    call(access, action, value=marker), (200, 'cancelled' if action == 'cancel' else 'used')
                )
                self.assertEqual(call(access, 'use', value=marker), (200, 'inactive'))
                self.launches.drop(self.start)
                self.assertEqual(call(access, 'use', value=marker)[0], 403)
        self.assertEqual(
            app.present(Request(self.d, lambda: self.d, lambda *_: True), lambda _: Mock(ok=False)),
            'channel_offline',
        )
