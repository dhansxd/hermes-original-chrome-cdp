"""Management belongs to a one-shot private surface, never a model-facing tool."""

import json
import os
import pty
import secrets
import select
import sys
import termios
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.private import Destination, Request, terminal


class Management(unittest.TestCase):
    def setUp(self):
        self.d = Destination(
            '42', 'job', 'Default', 'target', 'document', 'https://app.example', 'settings', 'api_key'
        )
        self.current = self.d
        self.now = 10.0
        self.marker = secrets.token_urlsafe(21)
        self.manage = Mock(side_effect=lambda d, op, value: 'updated' if op == 'update' else 'deleted')
        self.consume = Mock(return_value=True)
        self.request = self.new()

    def new(self, d=None):
        return Request(
            d or self.d,
            lambda: self.current,
            self.consume,
            clock=lambda: self.now,
            allow_save=True,
            manage=self.manage,
            device='workstation',
            label='Project',
        )

    def plan(self, action='delete'):
        reply = self.request.receive('42', 'prepare_' + action)
        self.assertTrue(reply.startswith('confirm:'))
        return {'confirmation': reply.partition(':')[2]}

    def test_private_form_total_size_includes_json_and_utf8(self):
        form = Mock(fields=[dict(type='text', required=True)] * 6)
        self.assertTrue(Request._valid_fields(form, ['a' * 8000] * 6))
        self.assertFalse(Request._valid_fields(form, ['a' * 8192] * 6))
        self.assertFalse(Request._valid_fields(form, ['é' * 4096] * 6))

    def test_requires_explicit_owner_and_confirmation(self):
        req = self.request
        self.assertEqual(req.receive('guest', 'prepare_delete'), 'not_authorized')
        self.assertEqual(req.receive('42', 'delete', {}), 'invalid_action')
        data = self.plan()
        for meta in (req.summary(), json.dumps(req.describe())):
            self.assertIn('workstation', meta)
            self.assertIn('Keychain Mac', meta)
            self.assertNotIn(data['confirmation'], meta)
        self.assertEqual(req.receive('guest', 'delete', data), 'not_authorized')
        self.assertEqual(req.receive('42', 'update', dict(data, replacement=self.marker)), 'invalid_action')
        self.assertEqual(req.receive('42', 'use', self.marker), 'invalid_action')
        self.assertEqual(req.receive('42', 'prepare_update'), 'invalid_action')
        self.assertEqual(req.receive('42', 'delete', dict(data, other=True)), 'invalid_action')
        self.assertEqual(req.receive('42', 'delete', dict(confirmation='bad')), 'invalid_action')
        self.manage.assert_not_called()
        self.assertEqual(req.receive('42', 'delete', data), 'deleted')
        self.assertEqual(req.receive('42', 'delete', data), 'inactive')
        self.manage.assert_called_once_with(self.d, 'delete', None)
        self.consume.assert_not_called()

    def test_back_invalidates_the_first_ticket_and_other_requests(self):
        first = self.plan()
        self.assertEqual(self.request.receive('42', 'back'), 'waiting')
        second = self.plan()
        self.assertNotEqual(first, second)
        self.assertEqual(self.request.receive('42', 'delete', first), 'invalid_action')
        self.assertEqual(self.new().receive('42', 'delete', second), 'invalid_action')
        self.assertEqual(self.request.receive('42', 'cancel'), 'cancelled')
        self.assertEqual(self.request.receive('42', 'delete', second), 'inactive')
        self.manage.assert_not_called()

    def test_change_requires_same_live_destination_and_deadline(self):
        for attr in ('profile', 'owner', 'origin', 'task', 'document', 'target', 'context'):
            self.request = self.new()
            data = self.plan('update')
            self.current = replace(self.d, **{attr: 'https://other.example' if attr == 'origin' else 'other'})
            self.assertEqual(
                self.request.receive('42', 'update', dict(data, replacement=self.marker)),
                'destination_changed',
            )
        self.current = self.d
        self.request = self.new()
        data = self.plan('update')
        self.now += 301
        self.assertEqual(self.request.receive('42', 'update', dict(data, replacement=self.marker)), 'expired')
        self.manage.assert_not_called()
        self.consume.assert_not_called()

    def test_does_not_relay_backend_output(self):
        self.manage.side_effect = None
        self.manage.return_value = self.marker
        data = self.plan('update')
        self.assertEqual(self.request.receive('42', 'update', dict(data, replacement='')), 'invalid_value')
        self.assertEqual(
            self.request.receive('42', 'update', dict(data, replacement=self.marker)), 'unconfirmed'
        )
        self.assertNotIn(self.marker, self.request.summary())
        self.assertNotIn(self.marker, str(self.request.describe()))
        self.consume.assert_not_called()

    def test_no_management_for_one_time_secrets_or_missing_scope(self):
        with self.assertRaises(ValueError):
            self.new(replace(self.d, kind='otp', purpose='verification'))
        req = Request(self.d, lambda: self.d, self.consume)
        self.assertFalse(req.describe()['manage'])
        self.assertEqual(req.receive('42', 'prepare_delete'), 'invalid_action')
        self.manage.assert_not_called()

    def test_racing_confirmations_apply_once(self):
        data = self.plan('update')
        with ThreadPoolExecutor(2) as pool:
            replies = list(
                pool.map(
                    lambda _: self.request.receive('42', 'update', dict(data, replacement=self.marker)),
                    range(2),
                )
            )
        self.assertCountEqual(replies, ['inactive', 'updated'])
        self.manage.assert_called_once_with(self.d, 'update', self.marker)
        self.consume.assert_not_called()

    def test_foreground_revokes_confirmation_but_not_the_request_or_its_deadline(self):
        req = self.request
        deadline = req.deadline
        old = self.plan()
        self.now += 10
        self.assertEqual(req.receive('guest', 'resume_input'), 'not_authorized')
        self.assertEqual(req.receive('42', 'resume_input', self.marker), 'invalid_action')
        self.assertEqual(req.receive('42', 'prepare_delete'), 'invalid_action')
        self.assertEqual(req.receive('42', 'resume_input'), 'waiting')
        self.assertEqual(req.deadline, deadline)
        self.assertEqual(req.receive('42', 'delete', old), 'invalid_action')
        fresh = self.plan()
        self.assertNotEqual(old, fresh)
        self.assertEqual(req.receive('42', 'delete', old), 'invalid_action')
        self.manage.assert_not_called()
        self.assertEqual(req.receive('42', 'delete', fresh), 'deleted')
        self.assertEqual(req.receive('42', 'resume_input'), 'inactive')
        self.manage.assert_called_once_with(self.d, 'delete', None)
        self.consume.assert_not_called()

    def test_destination_must_still_match_before_showing_an_empty_form(self):
        for current in (None, replace(self.d, document='next'), OSError(self.marker)):
            req = Request(self.d, Mock(side_effect=[current]), self.consume)
            self.assertEqual(req.receive('42', 'resume_input'), 'destination_changed')
            self.assertTrue(req.done.is_set())
            self.assertEqual(req.receive('42', 'use', self.marker), 'inactive')
        self.consume.assert_not_called()

    def test_foreground_does_not_block_cancel_or_admit_overlapping_operations(self):
        for reason in ('cancelled', 'expired', 'waiting'):
            started, release = threading.Event(), threading.Event()

            def slow_check():
                started.set()
                release.wait(3)
                return self.d

            req = Request(self.d, slow_check, self.consume, clock=lambda: self.now)
            with ThreadPoolExecutor(1) as pool:
                future = pool.submit(req.receive, '42', 'resume_input')
                try:
                    self.assertTrue(started.wait(2))
                    self.assertEqual(req.receive('42', 'status'), 'waiting')
                    for action in ('use', 'resume_input', 'prepare_update'):
                        self.assertEqual(
                            req.receive('42', action, self.marker if action == 'use' else ''),
                            'invalid_action',
                        )
                    if reason == 'cancelled':
                        self.assertEqual(req.receive('42', 'cancel'), 'cancelled')
                    if reason == 'expired':
                        self.now = req.deadline
                    self.assertFalse(future.done())
                finally:
                    release.set()
                expected = 'inactive' if reason == 'cancelled' else reason
                self.assertEqual(future.result(2), expected)
                self.assertEqual(req.status, reason)
        self.consume.assert_not_called()

    def test_terminal_two_steps_are_hidden_and_restore_flags(self):
        for choice, word, expected in (
            (5, 'UPDATE', 'updated'),
            (6, 'DELETE', 'deleted'),
            (6, 'UPDATE', 'cancelled'),
        ):
            self.manage.reset_mock()
            req = self.new()
            master, slave = pty.openpty()
            before = termios.tcgetattr(slave)

            def exchange(prompt, line):
                self.assertTrue(select.select([master], [], [], 3)[0])
                message = os.read(master, 4096)
                self.assertNotIn(self.marker.encode(), message)
                self.assertIn(prompt, message)
                self.assertFalse(termios.tcgetattr(slave)[3] & termios.ECHO)
                os.write(master, line.encode() + b'\n')

            with ThreadPoolExecutor(1) as pool:
                future = pool.submit(terminal, req, fd=slave)
                try:
                    exchange(b'Keychain Mac', str(choice))
                    exchange(b'to confirm', word)
                    if choice == 5:
                        exchange(b'new value for local update', self.marker)
                    self.assertEqual(future.result(3), expected)
                    self.assertEqual(before, termios.tcgetattr(slave))
                    self.assertFalse(select.select([master], [], [], 0.02)[0])
                    self.assertEqual(self.manage.call_count, int(expected != 'cancelled'))
                    self.consume.assert_not_called()
                finally:
                    req.receive('42', 'cancel')
                    os.close(master)
                    os.close(slave)
