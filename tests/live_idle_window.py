"""Verify the task window through the native Hermes idle eviction on real Chrome."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from hermes_cli.plugins import invoke_hook
from tools import browser_session
from native_host import ORIGIN, Task, test_host
from native_windows import verify_cleanup, window_keys


class LiveIdleWindow(unittest.TestCase):
    def test_same_document_after_idle_eviction(self):
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        before = window_keys()
        document = 'print(js("JSON.stringify([location.href,performance.timeOrigin])"))'
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / 'home'
            with test_host(home, source) as provider:
                task, peer = Task(home), Task(home)
                try:
                    task.call('browser_exec', code=f'goto_url({ORIGIN + "/about"!r})')
                    task.call('browser_exec', code=f'new_tab({ORIGIN + "/domains"!r})')
                    original = task.call('browser_exec', code=document)['output'].strip()
                    self.assertEqual(json.loads(original)[0], ORIGIN + '/domains')
                    identifier, = provider.sessions
                    key = provider.sessions[identifier].cache_key
                    native = window_keys() - before
                    self.assertEqual(len(native), 1)
                    started = time.monotonic()
                    with browser_session._cleanup_lock:
                        self.assertIn(key, browser_session._active_sessions)
                    while True:
                        with browser_session._cleanup_lock:
                            if key not in browser_session._active_sessions:
                                break
                        self.assertLess(time.monotonic() - started, browser_session.BROWSER_SESSION_INACTIVITY_TIMEOUT + 70)
                        time.sleep(1)
                    resumed = task.call('browser_exec', code=document)['output'].strip()
                    print('IDLE_RECONNECT', round(time.monotonic() - started), original, resumed, flush=True)
                    self.assertEqual(resumed, original)
                    self.assertIn(identifier, provider.sessions)
                    self.assertEqual(window_keys() - before, native)
                    peer.call('browser_exec', code=f'goto_url({ORIGIN + "/about"!r})')
                    peer_windows = window_keys() - before - native
                    self.assertEqual(len(peer_windows), 1)
                    invoke_hook('agent_loop_stopped', session_key=task.id, platform='cli',
                                reason='user_stop', invalidation_reason='session_interrupt')
                    verify_cleanup(before | peer_windows)
                    self.assertIn('/about', peer.call('browser_exec', code=document)['output'])
                    peer.end()
                    verify_cleanup(before)
                finally:
                    task.end()
                    peer.end()
