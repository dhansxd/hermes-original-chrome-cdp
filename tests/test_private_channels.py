"""Opaque markers only. No user profiles, terminals, network listeners outside loopback or vaults."""

import http.client
from contextlib import closing
import json
import os
import pty
import secrets
import select
import sys
import termios
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.private import Destination, Request, LocalForm, terminal
from original_engine.harness import EngineError
from original_engine.private_session import BoundField


class PrivateDispatch(unittest.TestCase):
    def setUp(self):
        self.relay = Mock(
            lock=Lock(), private_phase=True, private_observer='sid', clients=set(),
            closed=False, disconnected=False, owned_pages={'tab'}, dialog_sessions=set(),
        )
        self.admit = Mock(return_value=True)
        self.send = self.relay.wire.call
        self.send.side_effect = [
            dict(frameTree=dict(frame=dict(id='tab', loaderId='doc'))),
            dict(executionContextId=1),
            dict(result=dict(objectId='field')),
        ]
        self.field = BoundField(self.relay, 'sid', 'tab', {}, admit_value=self.admit)
        self.send.reset_mock(side_effect=True)

    def test_filled_is_not_authorization_to_overwrite(self):
        self.send.return_value = dict(result=dict(value='already_filled'))
        self.assertEqual(self.field.initial_status(), 'already_filled')
        self.assertFalse(self.field.check())
        self.admit.assert_not_called()
        for call in self.send.call_args_list:
            self.assertEqual(call.args[1]['arguments'], [dict(value='apply')])

    def test_only_exact_statuses_reach_initial_prompt_check(self):
        self.send.return_value = dict(result=dict(value=True))
        self.assertEqual(self.field.initial_status(), 'empty')
        for other in (False, 1, 'true', 'unknown', None):
            self.send.return_value = dict(result=dict(value=other))
            with self.assertRaisesRegex(EngineError, '^private_field_unavailable$'):
                self.field.initial_status()
        self.admit.assert_not_called()

    def test_replaced_observer_or_client_during_device_check(self):
        for prop, wrong in (('private_observer', 'other'), ('clients', {'other'})):
            with self.subTest(prop=prop):
                original = getattr(self.relay, prop)
                self.relay.check_device.side_effect = lambda: setattr(self.relay, prop, wrong)
                with self.assertRaisesRegex(EngineError, 'private_target_lost'):
                    self.field.check(secrets.token_hex(15))
                setattr(self.relay, prop, original)
        self.admit.assert_not_called()
        self.send.assert_not_called()

    def test_admit_after_device_check_before_sending_value(self):
        self.relay.check_device.side_effect = lambda: setattr(self.admit, 'return_value', False)
        for mode in ('apply', 'validate'):
            self.admit.reset_mock()
            self.admit.return_value = True
            with self.assertRaisesRegex(EngineError, 'task_cancelled'):
                self.field._invoke(mode, secrets.token_hex(15))
            self.admit.assert_called_once_with(mode)
        self.send.assert_not_called()


class PrivateChannels(unittest.TestCase):
    def setUp(self):
        self.d = Destination(
            'owner', 'task', 'profile', 'target', 'doc', 'https://app.example', 'test', 'pin'
        )
        self.now = 10
        self.marker = secrets.token_hex(15)
        self.count = 0
        self.current = self.d

        def consume(context, value, save):
            self.count += 1
            return context == self.d and value == self.marker and not save

        self.r = Request(self.d, lambda: self.current, consume, clock=lambda: self.now)

    def test_cli_no_echo_or_descriptor_leak(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        previous = termios.tcgetattr(slave)
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(terminal, self.r, fd=slave)
            try:
                self.assertTrue(select.select([master], [], [], 2)[0])
                prompt = os.read(master, 2048)
                self.assertIn(self.d.origin.encode(), prompt)
                self.assertFalse(termios.tcgetattr(slave)[3] & termios.ECHO)
                os.write(master, self.marker.encode() + b'\n')
                self.assertEqual(future.result(2), 'used')
                self.assertFalse(select.select([master], [], [], 0.03)[0])
                self.assertEqual(termios.tcgetattr(slave), previous)
            finally:
                self.r.receive('owner', 'cancel')

    def test_non_terminal_no_plaintext(self):
        read, write = os.pipe()
        try:
            os.write(write, self.marker.encode())
            self.assertEqual(terminal(self.r, fd=read), 'interactive_terminal_required')
            self.assertEqual(os.read(read, 256), self.marker.encode())
        finally:
            os.close(read)
            os.close(write)

    def test_wrong_owner_expiry_and_save(self):
        self.assertEqual(self.r.receive('other', 'use', self.marker), 'not_authorized')
        self.assertEqual(self.r.receive('owner', 'save', self.marker), 'invalid_action')
        self.now += 301
        self.assertEqual(self.r.receive('owner', 'use', self.marker), 'expired')
        self.assertEqual(self.count, 0)

    def test_description_preserves_fractional_form_time_without_renewal(self):
        deadline = self.r.deadline
        for delta, seconds, ms in ((2.75, 2, 2750), (0.25, 0, 250), (0, 0, 0), (-1, 0, 0)):
            self.now = deadline - delta
            result = self.r.describe()
            self.assertEqual((result['seconds'], result['remaining_ms']), (seconds, ms))
            self.assertEqual(self.r.deadline, deadline)

    def test_cancel_and_simultaneous_calls(self):
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.r.receive('owner', 'use', self.marker), range(16)))
        self.assertEqual(results.count('used'), 1)
        self.assertEqual(results.count('inactive'), 15)
        self.assertEqual(self.count, 1)
        self.assertEqual(self.r.receive('owner', 'cancel'), 'inactive')

    def test_changed_destination_or_error_never_echo(self):
        self.current = None
        self.assertEqual(self.r.receive('owner', 'use', self.marker), 'destination_changed')
        self.assertEqual(self.count, 0)
        r = Request(self.d, lambda: self.d, Mock(side_effect=RuntimeError(self.marker)))
        self.assertEqual(r.receive('owner', 'use', self.marker), 'unconfirmed')
        self.assertNotIn(self.marker, repr(r))

    def test_site_probe_is_internal_rate_limited_and_never_confirms_success(self):
        probe = Mock(side_effect=[RuntimeError(self.marker), 'verified', True])
        consume = Mock()
        r = Request(self.d, lambda: None, consume, clock=lambda: self.now, settled=probe)
        self.assertEqual(r.receive('owner', 'site_changed'), 'invalid_action')
        self.assertEqual(r.receive('owner', 'poll_site'), 'invalid_action')
        self.assertEqual(r.receive('owner', 'status'), 'waiting')
        probe.assert_not_called()
        for count in range(1, 4):
            r.poll_site()
            r.poll_site()
            self.assertEqual(probe.call_count, count)
            self.assertEqual(r.done.is_set(), count == 3)
            self.now += 1
        self.assertEqual(r.status, 'site_changed')
        self.assertEqual(r.receive('owner', 'use', self.marker), 'inactive')
        consume.assert_not_called()

    def test_expiry_or_cancellation_beats_delayed_site_probe(self):
        def race(expected):
            def probe():
                if expected == 'expired':
                    self.now += 301
                else:
                    self.assertEqual(r.receive('owner', 'cancel'), 'cancelled')
                return True

            r = Request(self.d, lambda: None, Mock(), clock=lambda: self.now, settled=probe)
            r.poll_site()
            self.assertEqual(r.status, expected)
            self.assertTrue(r.done.is_set())

        race('expired')
        race('cancelled')

    def test_owner_can_cancel_delivery_during_the_last_destination_check(self):
        started, release = Event(), Event()
        consume = Mock(return_value=True)

        def current():
            started.set()
            release.wait(3)
            return self.d

        r = Request(self.d, current, consume)
        with ThreadPoolExecutor(1) as pool:
            delivery = pool.submit(r.receive, 'owner', 'use', self.marker)
            try:
                self.assertTrue(started.wait(1))
                self.assertEqual(r.receive('other', 'cancel'), 'not_authorized')
                self.assertEqual(r.receive('owner', 'cancel'), 'cancelled')
            finally:
                release.set()
            self.assertEqual(delivery.result(2), 'inactive')
        self.assertEqual(r.status, 'cancelled')
        consume.assert_not_called()

    def test_expiry_during_the_last_destination_check_releases_wait(self):
        observed = []
        consume = Mock(return_value=True)

        def current():
            self.now = request.deadline
            observed.append((request.status, request.done.is_set()))
            return self.d

        request = Request(self.d, current, consume, clock=lambda: self.now)
        late = request.receive('owner', 'use', self.marker)
        self.assertEqual(observed, [('expired', True)])
        self.assertEqual((late, request.status), ('inactive', 'expired'))
        consume.assert_not_called()

    def test_cancellation_does_not_hide_an_already_dispatched_action(self):
        def consume(*args):
            self.assertEqual(r.receive('owner', 'cancel'), 'inactive')
            self.now = r.deadline
            self.assertEqual(r.status, 'processing')
            return True

        r = Request(self.d, lambda: self.d, consume, clock=lambda: self.now)
        self.assertEqual(r.receive('owner', 'use', self.marker), 'used')

    def test_late_probe_cannot_overwrite_a_delivery(self):
        start, release = Event(), Event()

        def probe():
            start.set()
            return release.wait(3)

        consume = Mock(return_value=True)
        r = Request(self.d, lambda: self.d, consume, settled=probe)
        with ThreadPoolExecutor(2) as pool:
            pending = pool.submit(r.poll_site)
            self.assertTrue(start.wait(1))
            delivery = pool.submit(r.receive, 'owner', 'use', self.marker)
            try:
                for _ in range(200):
                    if r.status == 'processing':
                        break
                    release.wait(0.005)
                self.assertEqual(r.status, 'processing')
                consume.assert_not_called()
            finally:
                release.set()
            pending.result(2)
            self.assertEqual(delivery.result(2), 'used')
        self.assertEqual(r.status, 'used')
        consume.assert_called_once()

    def test_site_probe_never_overrides_management_or_failed_delivery(self):
        probe = Mock(return_value=True)
        manage = Mock()
        r = Request(self.d, lambda: None, Mock(), allow_save=True, label='item', manage=manage, settled=probe)
        token = r.receive('owner', 'prepare_delete').partition(':')[2]
        r.poll_site()
        self.assertEqual(r.receive('owner', 'delete', {'confirmation': token}), 'destination_changed')
        manage.assert_not_called()
        r = Request(self.d, lambda: self.d, Mock(return_value=False), settled=probe)
        self.assertEqual(r.receive('owner', 'use', self.marker), 'unconfirmed')
        r.poll_site()
        probe.assert_not_called()

    def test_site_probe_failure_is_not_a_credential_result(self):
        for action, expected in [('resume_input', 'destination_changed'), ('use', 'unconfirmed')]:
            error = RuntimeError(self.marker)
            consume = Mock()
            r = Request(self.d, Mock(side_effect=error), consume, settled=Mock(side_effect=error))
            self.assertEqual(r.receive('owner', action, '' if action == 'resume_input' else self.marker), expected)
            consume.assert_not_called()

    def test_local_window_closed(self):
        with LocalForm(self.r):
            self.assertEqual(self.r.status, 'waiting')
        self.assertEqual(self.r.status, 'cancelled')
        self.assertEqual(self.r.receive('owner', 'use', self.marker), 'inactive')

    def post(self, form, key, data, origin=None):
        with closing(http.client.HTTPConnection(form.host, timeout=3)) as c:
            c.request(
                'POST',
                '/input',
                json.dumps(data),
                {
                    'Origin': origin or form.origin,
                    'Content-Type': 'application/json',
                    'X-Private-Request': key,
                },
            )
            res = c.getresponse()
            body = res.read().decode()
            self.assertNotIn(self.marker, body)
            self.assertEqual(res.headers['Cache-Control'], 'no-store')
            return res.status, body

    def launch(self, form):
        urls = []
        form.open_private(urls.append)
        return urls[0].split('#')[1]

    def test_one_stage_keeps_field_order_and_consumes_only_one_complete_answer(self):
        fields = [dict(field='Email or phone',kind='identity',type='text',required=True,choices=[]),
                  dict(field='Region',kind='region',type='select-one',required=False,choices=['A', 'B']),
                  dict(field='Code',kind='otp',type='text',required=True,choices=[])]
        values = [self.marker, '2', secrets.token_hex(9)]
        sent = []
        req = Request(self.d, lambda: self.current, lambda _, v, save: sent.append(v) is None and not save,
                      fields=fields)
        with LocalForm(req) as form:
            _, body = self.post(form, self.launch(form), dict(action='describe'))
            meta = json.loads(body)
            self.assertEqual(meta['fields'], fields)
            for wrong in [values[0], values[:2], ['', '1', values[2]], [values[0], '3', values[2]]]:
                self.assertEqual(self.post(form, meta['access'], dict(action='use', value=wrong)), (200, 'invalid_value'))
            self.assertFalse(sent)
            for outcome in ['used', 'inactive']:
                self.assertEqual(self.post(form, meta['access'], dict(action='use', value=values)), (200, outcome))
            self.assertTrue(sent == [values])

    def test_local_form_no_secret_in_response_or_cache(self):
        with LocalForm(self.r) as form:
            key = self.launch(form)
            data = dict(action='use', value=self.marker)
            self.assertEqual(self.post(form, 'wrong', data)[0], 403)
            self.assertEqual(self.post(form, key, {'action': 'describe'}, 'https://other.example')[0], 403)
            self.assertEqual(self.post(form, key, data), (403, ''))
            status, reply = self.post(form, key, dict(action='describe'))
            self.assertEqual(status, 200)
            access = json.loads(reply)['access']
            self.assertNotEqual(access, key)
            self.assertEqual(self.post(form, access, data, 'https://other.example')[0], 403)
            self.assertEqual(self.post(form, key, data), (403, ''))
            self.assertEqual(self.count, 0)
            self.assertEqual(self.post(form, access, data), (200, 'used'))
            self.assertEqual(self.post(form, access, data), (200, 'inactive'))
            self.assertEqual(self.count, 1)

    def test_launch_race_grants_one_session_and_never_reissues_it(self):
        with LocalForm(self.r) as form, ThreadPoolExecutor(5) as pool:
            ticket = self.launch(form)
            describe = dict(action='describe')
            self.assertEqual(self.post(form, ticket, dict(describe, value=self.marker)), (403, ''))
            replies = list(pool.map(lambda _: self.post(form, ticket, describe), range(5)))
            self.assertEqual(replies.count((403, '')), 4)
            (access,) = [json.loads(body)['access'] for code, body in replies if code == 200]
            with self.assertRaisesRegex(RuntimeError, 'local_form_unavailable'):
                form.open_private(self.fail)
            self.assertEqual(self.post(form, access, describe), (403, ''))
            for action in ('status', 'cancel', 'resume_input', 'describe', 'stored', 'generate'):
                self.assertEqual(self.post(form, ticket, dict(action=action)), (403, ''))
            self.assertEqual(self.post(form, access, dict(action='status')), (200, 'waiting'))
            self.assertEqual(self.post(form, access, dict(action='cancel')), (200, 'cancelled'))
            self.assertEqual(self.count, 0)
        self.assertFalse(form._matches(access, allow_launch=True))

    def test_access_cannot_claim_a_second_form_or_survive_request_expiry(self):
        other = Request(self.d, lambda: self.d, self.fail, clock=lambda: self.now)
        with LocalForm(self.r) as first, LocalForm(other) as second:
            left, right = self.launch(first), self.launch(second)
            describe = dict(action='describe')
            access = json.loads(self.post(first, left, describe)[1])['access']
            for key in (left, access):
                self.assertEqual(self.post(second, key, describe), (403, ''))
                self.assertEqual(self.post(second, key, dict(action='cancel')), (403, ''))
            self.assertEqual(other.status, 'waiting')
            self.now += 301
            self.assertEqual(self.post(second, right, describe), (403, ''))
            self.assertEqual(
                self.post(first, access, dict(action='use', value=self.marker)), (200, 'expired')
            )
            self.assertEqual(self.count, 0)

    def test_private_error_body_does_not_reflect_request(self):
        with LocalForm(self.r) as form:
            with closing(http.client.HTTPConnection(form.host, timeout=2)) as conn:
                conn.request('BAD' + self.marker, '/')
                reply = conn.getresponse()
                self.assertTrue(reply.status >= 400)
                self.assertFalse(self.marker in reply.read().decode())
                self.assertEqual(reply.headers['Cache-Control'], 'no-store')
            self.assertEqual(self.r.status, 'waiting')

    def test_duplicate_fields_and_ambiguous_envelope_never_consume(self):
        with LocalForm(self.r) as form:
            launch = self.launch(form)
            access = json.loads(self.post(form, launch, dict(action='describe'))[1])['access']
            body = json.dumps(dict(action='use', value=self.marker))
            for duplicate in [
                'Origin',
                'Host',
                'X-Private-Request',
                'Content-Length',
                'Content-Type',
                'body',
                'extra',
            ]:
                data = body
                if duplicate == 'body':
                    data = '{"action":"cancel",' + data[1:]
                if duplicate == 'extra':
                    data = '{"task":"other",' + data[1:]
                with closing(http.client.HTTPConnection(form.host, timeout=2)) as conn:
                    conn.putrequest('POST', '/input', skip_host=True)
                    for name, value in [
                        ('Host', form.host),
                        ('Origin', form.origin),
                        ('X-Private-Request', access),
                        ('Content-Length', str(len(data))),
                        ('Content-Type', 'application/json'),
                    ]:
                        conn.putheader(name, value)
                        if duplicate == name:
                            conn.putheader(name, value)
                    conn.endheaders(data.encode())
                    reply = conn.getresponse()
                    self.assertIn(reply.status, (400, 403))
                    self.assertFalse(self.marker.encode() in reply.read())
                self.assertEqual(self.r.status, 'waiting')
            self.assertEqual(self.count, 0)

    def test_tty_choice_parity_and_second_request_exclusion(self):
        from dataclasses import replace

        destination = replace(self.d, purpose='signup', kind='password')
        for reply, choice in [
            ('0', 'cancel'),
            ('1', 'use'),
            ('2', 'save'),
            ('3', 'stored'),
            ('4', 'generate'),
        ]:
            with self.subTest(choice=choice), ThreadPoolExecutor(1) as pool:
                master, slave = pty.openpty()
                self.addCleanup(os.close, master)
                self.addCleanup(os.close, slave)
                original = termios.tcgetattr(slave)
                consume = Mock(return_value=True)
                choose = Mock(return_value=True)
                request = Request(
                    destination, lambda: destination, consume, allow_save=True, choose=choose, label='local'
                )
                job = pool.submit(terminal, request, fd=slave)
                try:
                    self.assertTrue(select.select([master], [], [], 2)[0])
                    self.assertIn(b'generate', os.read(master, 2048))
                    self.assertEqual(terminal(self.r, fd=slave), 'terminal_busy')
                    os.write(master, (reply + '\n').encode())
                    if choice in ('use', 'save'):
                        self.assertTrue(select.select([master], [], [], 2)[0])
                        self.assertIn(b'empty cancels', os.read(master, 2048))
                        self.assertFalse(termios.tcgetattr(slave)[3] & termios.ECHO)
                        os.write(master, self.marker.encode() + b'\n')
                    self.assertEqual(job.result(3), 'cancelled' if choice == 'cancel' else 'used')
                    self.assertEqual(termios.tcgetattr(slave), original)
                    self.assertFalse(select.select([master], [], [], 0.02)[0])
                    if choice in ('use', 'save'):
                        consume.assert_called_once_with(destination, self.marker, choice == 'save')
                    elif choice != 'cancel':
                        choose.assert_called_once_with(destination, choice)
                    else:
                        consume.assert_not_called()
                        choose.assert_not_called()
                finally:
                    request.receive(destination.owner, 'cancel')

    def test_tty_choice_requires_a_complete_line_before_use_or_generation(self):
        from dataclasses import replace

        dest = replace(self.d, purpose='signup', kind='password')
        for reply in (b'3\x04', b'4\x04', b'3' + b' ' * 15 + b'no\n', b'4' + b' ' * 15 + b'no\n'):
            with self.subTest(reply=reply), ThreadPoolExecutor(1) as pool:
                master, slave = pty.openpty()
                original = termios.tcgetattr(slave)
                consume = Mock(return_value=True)
                choose = Mock(return_value=True)
                request = Request(dest, lambda: dest, consume, allow_save=True, choose=choose, label='local')
                try:
                    job = pool.submit(terminal, request, fd=slave)
                    self.assertTrue(select.select([master], [], [], 2)[0])
                    self.assertIn(b'generate', os.read(master, 2048))
                    os.write(master, reply)
                    self.assertEqual(job.result(3), 'cancelled')
                    choose.assert_not_called()
                    consume.assert_not_called()
                    self.assertEqual(termios.tcgetattr(slave), original)
                    self.assertFalse(select.select([slave], [], [], 0.02)[0])
                finally:
                    request.receive(dest.owner, 'cancel')
                    os.close(master)
                    os.close(slave)

    def test_tui_hidden_input_on_raw_pty_collects_a_line_and_restores_mode(self):
        import tty
        import time

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        tty.setraw(slave)
        before = termios.tcgetattr(slave)
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(terminal, self.r, fd=slave)
            try:
                self.assertTrue(select.select([master], [], [], 2)[0])
                line = os.read(master, 2048)
                for public in (b'profile', b'test', b'pin', b'300s'):
                    self.assertIn(public, line)
                os.write(master, self.marker[:4].encode())
                time.sleep(0.12)
                self.assertFalse(result.done())
                self.assertFalse(select.select([master], [], [], 0.02)[0])
                os.write(master, self.marker[4:].encode() + b'\r')
                self.assertEqual(result.result(2), 'used')
                self.assertEqual(termios.tcgetattr(slave), before)
                self.assertFalse(select.select([master], [], [], 0.03)[0])
            finally:
                self.r.receive('owner', 'cancel')

    def test_private_metadata_and_liveness_do_not_consume_the_request(self):
        account = 'sample@example.invalid'
        req = Request(
            self.d,
            lambda: self.d,
            lambda *_: True,
            field='Access code',
            account=account,
            project='Site settings',
            clock=lambda: self.now,
        )
        self.assertEqual(req.receive('other', 'status'), 'not_authorized')
        self.assertEqual(req.receive('owner', 'status'), 'waiting')
        self.assertNotIn(account, json.dumps(req.describe()))
        self.assertNotIn(account, req.summary())
        self.assertIn('s•••e', req.summary())
        self.assertEqual(req.describe()['field'], 'Access code')
        self.assertEqual(req.describe()['project'], 'Site settings')
        self.assertEqual(req.receive('owner', 'use', self.marker), 'used')
        self.assertEqual(req.receive('owner', 'status'), 'inactive')
        with self.assertRaises(ValueError):
            Request(self.d, lambda: self.d, lambda *_: True, field='Access\ncode')
