"""Closing a newly created relay must not raise outside the test thread."""

import errno
from pathlib import Path
import selectors
import socket
import sys
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import relay


class EndpointCloseTests(unittest.TestCase):
    def test_listener_errors_other_than_closed_socket_during_shutdown_propagate(self):
        for closed, fd, code in (
            (False, -1, errno.EBADF),
            (True, 3, errno.EBADF),
            (True, -1, errno.EIO),
        ):
            with self.subTest(closed=closed, fd=fd, code=code):
                session = Mock(closed=closed)
                session.server.socket.fileno.return_value = fd
                failure = OSError(code, 'listener failed')
                session.server.serve_forever.side_effect = failure
                with self.assertRaises(OSError) as raised:
                    relay.ChromeSession._serve_endpoint(session)
                self.assertIs(raised.exception, failure)

    @unittest.skipUnless(
        selectors.DefaultSelector is getattr(selectors, 'KqueueSelector', None), 'macOS kqueue race'
    )
    def test_shutdown_during_listener_registration(self):
        entering, resume = threading.Event(), threading.Event()
        observed, failures = [], []
        previous_hook = threading.excepthook

        def capture(error):
            if error.thread.name == 'chrome-session-endpoint':
                failures.append(error.exc_value)
            else:
                previous_hook(error)

        class DuringRegister(selectors.DefaultSelector):
            def register(self, fileobj, events, data=None):
                if threading.current_thread().name != 'chrome-session-endpoint' or not isinstance(
                    fileobj, socket.socket
                ):
                    return super().register(fileobj, events, data)
                # Hold the fd between fileno() and the real kqueue registration.
                fd = fileobj.fileno()
                entering.set()
                if not resume.wait(3):
                    raise AssertionError('listener shutdown never ran')
                try:
                    return super().register(fd, events, data)
                except OSError as exc:
                    observed.append(exc.errno)
                    raise

        with (
            patch.object(selectors, 'DefaultSelector', DuringRegister),
            patch.object(threading, 'excepthook', capture),
        ):
            session = relay.ChromeSession(Path('/fixture'), 'Default')
            shutdown = session.server.shutdown

            def stop():
                try:
                    shutdown()
                finally:
                    resume.set()

            try:
                self.assertTrue(entering.wait(3))
                with patch.object(session.server, 'shutdown', stop):
                    self.assertTrue(session.close())
                self.assertFalse(session.thread.is_alive())
                self.assertEqual(session.wakeup_pipe, {})
                self.assertEqual(observed, [errno.EBADF])
                self.assertEqual(failures, [])
            finally:
                resume.set()
                session.close()
