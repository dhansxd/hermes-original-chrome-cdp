"""The Desktop private viewer has no OS URL handoff or persistent browser profile."""

import io
import json
import os
import secrets
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from original_engine import channels
from original_engine.private import Destination, LocalForm, Request


class Capture(io.BytesIO):
    def close(self):
        self.sent = self.getvalue()
        super().close()


class DesktopWindowTests(unittest.TestCase):
    def setUp(self):
        d = Destination(
            'owner', 'task', 'test', 'tab', 'document', 'https://app.example', 'login', 'password'
        )
        self.request = Request(d, lambda: d, lambda *_: True)
        self.child = Mock(stdin=Capture())
        self.child.poll.return_value = 1
        self.spawn = self.enterContext(patch.object(channels.subprocess, 'Popen', return_value=self.child))
        self.legacy = self.enterContext(patch.object(channels.subprocess, 'run', side_effect=AssertionError))

    def test_launch_only_over_stdin_with_separate_origin_and_ticket(self):
        with patch.dict(os.environ, {'TEST_SECRET_NOT_FOR_VIEW': 'unknown'}):
            self.assertEqual(channels.desktop(self.request), 'channel_offline')
        self.assertEqual(self.request.status, 'cancelled')
        self.legacy.assert_not_called()
        self.spawn.assert_called_once()
        args, kwargs = self.spawn.call_args
        self.assertEqual(args[0][:3], ['/usr/bin/osascript', '-l', 'JavaScript'])
        self.assertEqual(Path(args[0][3]).name, 'desktop_view.js')
        self.assertNotIn('TEST_SECRET_NOT_FOR_VIEW', kwargs['env'])
        env = kwargs['env']
        self.assertEqual(env['HOME'], env['CFFIXED_USER_HOME'])
        self.assertEqual(env['HOME'], env['TMPDIR'])
        self.assertNotEqual(env['HOME'], str(Path.home()))
        self.assertFalse(Path(env['HOME']).exists())
        payload = json.loads(self.child.stdin.sent)
        self.assertRegex(payload['origin'], r'^http://127\.0\.0\.1:\d+$')
        self.assertRegex(payload['ticket'], '^[a-zA-Z0-9_-]{43}$')
        self.assertEqual(set(payload), {'origin', 'ticket'})
        self.assertNotIn(payload['ticket'], repr(self.spawn.call_args))

    def test_open_failure_does_not_launch_a_browser(self):
        self.spawn.side_effect = OSError('no viewer')
        self.assertEqual(channels.desktop(self.request), 'channel_offline')
        self.assertEqual(self.request.status, 'cancelled')
        self.legacy.assert_not_called()

    def test_unclaimed_viewer_times_out_without_renewing_request(self):
        self.child.poll.return_value = None
        before = self.request.deadline
        with patch.object(channels, 'VIEW_START_SECONDS', 0):
            self.assertEqual(channels.desktop(self.request), 'channel_offline')
        self.assertEqual(before, self.request.deadline)
        self.assertEqual(self.request.status, 'cancelled')
        self.child.terminate.assert_called_once()

    def test_handback_race_preserves_committed_result(self):
        def finish():
            self.child.poll.side_effect = None
            self.assertEqual(self.request.receive('owner', 'use', secrets.token_urlsafe(15)), 'used')
            return 1

        self.child.poll.side_effect = finish
        self.assertEqual(channels.desktop(self.request), 'used')
        self.assertEqual(self.request.status, 'used')
        self.assertEqual(self.request.receive('owner', 'use', 'again'), 'inactive')

    def test_window_close_after_claim_cancels_once(self):
        def opened(origin, ticket):
            self.assertRegex(origin, r'^http://127\.0\.0\.1:\d+$')
            self.assertIsNotNone(form._claim(ticket.encode()))
            self.child.poll.return_value = 0
            return channels._open_window(origin, ticket)

        form = LocalForm(self.request)
        launch = form.launch
        with (
            patch.object(channels, 'LocalForm', return_value=form),
            patch.object(form, 'launch', side_effect=lambda _: launch(opened)),
        ):
            self.assertEqual(channels.desktop(self.request), 'cancelled')
            self.assertTrue(self.request.done.is_set())
            self.assertFalse(form.claimed)

    def test_window_close_during_destination_check_cancels_before_delivery(self):
        entered = Event()
        deliver = Mock(return_value=True)

        def check():
            entered.set()
            request.done.wait(2)
            return request.destination

        request = Request(self.request.destination, check, deliver)
        form = LocalForm(request)
        launch = form.launch
        self.child.poll.return_value = 0

        def opened(origin, ticket):
            self.assertIsNotNone(form._claim(ticket.encode()))
            pool.submit(request.receive, 'owner', 'use', secrets.token_urlsafe(15))
            self.assertTrue(entered.wait(1))
            return channels._open_window(origin, ticket)

        with (
            ThreadPoolExecutor(1) as pool,
            patch.object(channels, 'LocalForm', return_value=form),
            patch.object(form, 'launch', side_effect=lambda _: launch(opened)),
        ):
            self.assertEqual(channels.desktop(request), 'cancelled')
        deliver.assert_not_called()
